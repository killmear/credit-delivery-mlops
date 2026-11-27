FROM python:3.11-slim AS dependencies
WORKDIR /app
COPY requirements-api.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements-api.txt

FROM python:3.11-slim AS backend
RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade libzstd1 \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip setuptools wheel
COPY --from=dependencies /install /usr/local
WORKDIR /app
COPY scoring scoring
COPY artifacts/v1.onnx artifacts/v2.onnx artifacts/
ENV PYTHONUNBUFFERED=1 MODEL_DIR=/app/artifacts
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "scoring.api:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.11-slim AS training
WORKDIR /app
COPY requirements.txt requirements-api.txt ./
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir -r requirements.txt
COPY scoring scoring
COPY dvc.yaml .
RUN git --version || (apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*)
RUN dvc init --no-scm
CMD ["dvc", "repro"]
