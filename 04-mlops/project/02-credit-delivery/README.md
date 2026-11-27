# Промышленное развёртывание кредитного скоринга

Учебная система доставки версий модели, мониторинга и переобучения. Используется набор UCI из предыдущего проекта. Нейросеть принимает 19 финансовых признаков. Идентификатор, возраст, пол, образование и семейное положение в модель не подаются.

```mermaid
flowchart LR
    UCI --> DVC --> Torch[PyTorch] --> ONNX[ONNX FP32 / INT8]
    ONNX --> API[FastAPI / A/B]
    Browser --> Frontend[NGINX] --> API
    API --> Prom[Prometheus / Grafana]
    API --> Logs[Alloy / Loki]
    Batches[Новые размеченные партии] --> Drift[Evidently и контроль качества]
    Drift --> DAG[Airflow] --> Candidate[Проверенная версия-кандидат]
```

## Запуск проекта

Из этого каталога, в Python 3.11.

```text
python -m pip install -r requirements.txt
dvc repro
python -m scoring.benchmark
python -m pytest -q
docker compose up --build -d scoring-backend frontend prometheus grafana
python -m scoring.load
```

Демонстрация — [localhost:8089](http://localhost:8089), API — [localhost:8019/docs](http://localhost:8019/docs), Grafana — [localhost:3019](http://localhost:3019). Локальный Compose направляет 50% тестовых идентификаторов на INT8. Идентификатор присваивается случайным образом вне сервиса и сохраняется между запросами одной тестовой единицы. В API он используется для стабильного распределения по версиям и в логи не записывается.

## Модель и проверка экспорта

Используется MLP с двумя скрытыми слоями, стандартизацией внутри графа и независимыми train, validation и test. Тестовая часть содержит 6 000 записей. Скрипт проверяет графы ONNX и сравнивает предсказания с PyTorch. Пакет INT8 — кандидат A/B, качество и отдельные отклонения вероятностей показаны в [отчёте](./BENCHMARK.md). [Документация ONNX Runtime по квантизации](https://onnxruntime.ai/docs/how-to/quantization.html)

## Облачная инфраструктура и релиз

В `infra` находятся модули VPC, Managed Kubernetes, Object Storage и мониторинга. CPU-группа создаётся из двух узлов. GPU-группа управляется переменной `gpu_nodes` и требует доступной в выбранной зоне платформы. Для удалённого состояния предварительно создаются закрытый бакет и сервисные учётные записи. Конфигурация `backend.hcl.example` задаёт S3 endpoint. [Yandex Cloud о хранении состояния Terraform](https://yandex.cloud/en/docs/terraform/tutorials/terraform-state-storage)

```text
terraform -chdir=infra init -backend-config=backend.local.hcl
terraform -chdir=infra plan
```

Для релиза нужны пространства имён `credit-staging`, `credit-production` и доступ к образам GHCR. Развёртывание из ветки `main` включается переменной `CREDIT_DEPLOY_ENABLED`. Self-hosted runner с меткой `credit-deploy` должен иметь доступ к API кластера. Внутри Kubernetes для этого можно использовать ServiceAccount с правами в двух пространствах имён. Для внешнего раннера задаётся секрет `KUBE_CONFIG_B64`. Без переменной `SCORING_HOST` HTTP-проверки идут через внутренний Service. Для внешнего HTTPS укажите `SCORING_HOST`, установите контроллер Ingress класса `nginx` и подготовьте TLS Secret `scoring-tls` для каждого домена.

Для установки облачного мониторинга используется `bash monitoring/install.sh`. Скрипт устанавливает метрики приложения и инфраструктуры, Grafana, сбор журналов и алерты. Если API Yandex Cloud Logging недоступен, задайте `create_cloud_log_group = false` в Terraform. Сбор журналов через Alloy и Loki работает внутри Kubernetes. Получатель уведомлений настраивается в Alertmanager для используемого окружения. Процедуры проверки и реагирования описаны в [runbook](./RUNBOOK.md).

## Дрифт и переобучение

Evidently сверяет распределения признаков. С поступлением меток дополнительно считаются падение ROC-AUC и сдвиг наблюдаемой частоты событий по диапазонам прогнозируемого риска. Последний показатель — диагностический признак concept drift. При отсутствии меток эти два показателя остаются неопределёнными.

```text
python -m scoring.drift --current data/test.csv
docker compose --profile retraining up --build -d airflow
docker compose exec airflow airflow dags trigger credit_retraining
```

DAG проверяет новые CSV в `incoming/` ежедневно и при явном запуске после доставки данных. Партии должны иметь уникальные ID и не пересекаться с исходными выборками. При дрифте и наличии меток создаётся кандидат. Он проходит экспорт и проверку по прежней отложенной выборке. Повторный запуск для той же партии переиспользует кандидата. Перевод кандидата в релизный набор артефактов остаётся решением ревьюера.

Локально проверены экспорт модели, CPU/GPU-бенчмарк, API, DVC и конфигурация Terraform. В Kubernetes (kind) Prometheus собирает метрики обеих реплик API, а Loki получает структурированные логи запросов. Тестовый запуск DAG в контейнере Airflow обработал синтетическую партию со сдвигом данных и сохранил версию-кандидат.

В Yandex Managed Kubernetes проверен staging на двух CPU-узлах. По две реплики frontend и backend прошли readiness-проверки. Через frontend выполнено 960 запросов без ошибок по маршруту с `kubectl port-forward`. Prometheus собрал метрики обеих реплик API, Grafana загрузила дашборд, а в Loki подтверждён лог тестового предсказания. [Отчёт о производительности](./BENCHMARK.md).

GitHub Actions прошёл сборку образов, тесты, проверку дрифта и сканирование Trivy, затем выполнил rolling update в staging и production. Пайплайн проверил загрузку страницы и предсказание через внутренние сервисы обоих окружений. Тестовый алерт Prometheus доставлен через Alertmanager на webhook внутри кластера. Публичный HTTPS и подключение внешнего получателя требуют настроек окружения. [Прогон CI/CD](https://github.com/killmear/credit-delivery-mlops/actions/runs/46071430715).
