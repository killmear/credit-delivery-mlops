#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update
helm repo add grafana https://grafana.github.io/helm-charts --force-update
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack --version 94.2.0 -n monitoring --create-namespace --set grafana.sidecar.datasources.uid=credit-prometheus --wait
kubectl apply -f monitoring/kubernetes.yaml
kubectl -n monitoring create configmap credit-scoring-dashboard --from-file=scoring.json=monitoring/scoring-dashboard.json --dry-run=client -o yaml |
  kubectl -n monitoring apply -f -
kubectl -n monitoring label configmap credit-scoring-dashboard grafana_dashboard=1 --overwrite
helm upgrade --install loki grafana/loki --version 7.7.0 -n monitoring -f log/values-loki.yaml --wait
kubectl apply -f log/alert-rules.yaml
helm upgrade --install alloy grafana/alloy --version 1.16.0 -n monitoring -f log/values-alloy.yaml --wait
