# Monitoring Placeholder

This directory contains minimal observability placeholders for MVP rollout.

## Files

- `prometheus.yml`: basic scrape targets (api-gateway, ws-gateway, otel-collector).
- `alert.rules.yml`: starter alerts for high error ratio and missing scrape targets.
- `otel-collector-config.yaml`: OTLP receiver + Prometheus export pipeline.

## Usage

1. Mount these files into local/docker monitoring stack.
2. Replace placeholder target hostnames with service names used in deployment.
3. Extend alert routing and notification channels in production.
