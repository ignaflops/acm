# OTEL Collector

Docker-based [OpenTelemetry Collector](https://opentelemetry.io/docs/collector/)
sitting in front of the Command Center. Claude Code exports OTLP to
`localhost:4318`; the collector batches and forwards to the FastAPI ingest at
`host.docker.internal:8765/v1/{logs,metrics}`.

## Quickstart

```bash
cc otel up                 # docker compose up -d
cc otel logs               # tail collector output
cc otel down               # docker compose down
```

Or without the `cc` shim:

```bash
docker compose -f docker/docker-compose.yml up -d
```

Then make sure Claude Code's `OTEL_EXPORTER_OTLP_ENDPOINT` is
`http://localhost:4318` (the default after `scripts/setup_otel.py` runs).
Restart Claude Code to pick up the new endpoint.

## Bypassing the collector

The Command Center still accepts OTLP/HTTP JSON directly on `:8765`. To skip
the collector, point Claude Code back at the dashboard port:

```bash
python3 scripts/setup_otel.py --endpoint http://localhost:8765
```
