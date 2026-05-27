from __future__ import annotations

"""OTLP/HTTP JSON parsing helpers.

Claude Code exports logs and metrics in the OTLP/HTTP JSON wire format
(see https://opentelemetry.io/docs/specs/otlp/#otlphttp). The shape is
nested + verbose; this module flattens it into plain dicts that map onto the
`otel_events` / `otel_metrics` tables.

Critical: Claude Code does not retry on a 200 response. The caller must
always return 200 even when parts of the payload are unparseable — the
counters returned here let the API surface log dropped rows.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple


def _attr_value(v: Any) -> Any:
    """Unwrap the {stringValue|intValue|doubleValue|boolValue|arrayValue} shape."""
    if not isinstance(v, dict):
        return v
    if "stringValue" in v:
        return v["stringValue"]
    if "intValue" in v:
        try:
            return int(v["intValue"])
        except (TypeError, ValueError):
            return v["intValue"]
    if "doubleValue" in v:
        try:
            return float(v["doubleValue"])
        except (TypeError, ValueError):
            return v["doubleValue"]
    if "boolValue" in v:
        return bool(v["boolValue"])
    if "arrayValue" in v:
        return [_attr_value(x) for x in v["arrayValue"].get("values", []) if isinstance(x, dict)]
    if "kvlistValue" in v:
        return _attrs_to_dict(v["kvlistValue"].get("values", []))
    return v


def _attrs_to_dict(attrs: Optional[Iterable[Dict[str, Any]]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if not attrs:
        return out
    for entry in attrs:
        if not isinstance(entry, dict):
            continue
        k = entry.get("key")
        if k is None:
            continue
        out[k] = _attr_value(entry.get("value"))
    return out


def _ns_to_iso(time_unix_nano: Optional[Any]) -> Optional[str]:
    if time_unix_nano is None:
        return None
    try:
        ns = int(time_unix_nano)
    except (TypeError, ValueError):
        return None
    dt = datetime.fromtimestamp(ns / 1e9, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# ---------------------------------------------------------------------------
# Logs
# ---------------------------------------------------------------------------

# Schema columns the ingest cares about. Anything else from attributes is
# discarded (or stuffed into mcp_* via the parameters expansion below).
LOG_FIELDS = (
    "session_id", "prompt_id", "model", "tool_name", "tool_success",
    "tool_duration_ms", "tool_error", "cost_usd", "api_duration_ms",
    "input_tokens", "output_tokens", "cache_read_tokens", "cache_create_tokens",
    "speed", "error_message", "status_code", "attempt_count", "skill_name",
    "skill_source", "prompt_length", "decision", "decision_source", "request_id",
    "tool_result_size_bytes", "mcp_server_scope", "plugin_name", "plugin_version",
    "marketplace_name", "install_trigger", "mcp_server_name", "mcp_tool_name",
)

# Maps from OTEL attribute names → column names. Claude Code exports under
# many spellings; we accept the most common ones.
ATTR_ALIASES = {
    "session.id": "session_id",
    "prompt_id": "prompt_id",
    "prompt.id": "prompt_id",
    "model": "model",
    "tool_name": "tool_name",
    "tool.name": "tool_name",
    "success": "tool_success",
    "tool_success": "tool_success",
    "duration_ms": "tool_duration_ms",
    "tool_duration_ms": "tool_duration_ms",
    "error": "tool_error",
    "tool.error": "tool_error",
    "cost_usd": "cost_usd",
    "api.duration_ms": "api_duration_ms",
    "api_duration_ms": "api_duration_ms",
    "input_tokens": "input_tokens",
    "output_tokens": "output_tokens",
    "cache_read_tokens": "cache_read_tokens",
    "cache_creation_tokens": "cache_create_tokens",
    "cache_create_tokens": "cache_create_tokens",
    "speed": "speed",
    "error_message": "error_message",
    "error.message": "error_message",
    "status_code": "status_code",
    "http.status_code": "status_code",
    "attempt_count": "attempt_count",
    "skill_name": "skill_name",
    "skill.name": "skill_name",
    "skill_source": "skill_source",
    "prompt_length": "prompt_length",
    "decision": "decision",
    "decision_source": "decision_source",
    "request_id": "request_id",
    "request.id": "request_id",
    "tool_result_size_bytes": "tool_result_size_bytes",
    "mcp_server_scope": "mcp_server_scope",
    "plugin_name": "plugin_name",
    "plugin_version": "plugin_version",
    "marketplace_name": "marketplace_name",
    "install_trigger": "install_trigger",
    "mcp_server_name": "mcp_server_name",
    "mcp_tool_name": "mcp_tool_name",
}


def _coerce_bool(v: Any) -> Optional[int]:
    if v is None:
        return None
    if isinstance(v, bool):
        return 1 if v else 0
    if isinstance(v, (int, float)):
        return 1 if v else 0
    if isinstance(v, str):
        s = v.lower().strip()
        if s in ("true", "1", "yes"):
            return 1
        if s in ("false", "0", "no"):
            return 0
    return None


def _coerce_int(v: Any) -> Optional[int]:
    if v is None:
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return None


def _coerce_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@dataclass
class LogRow:
    event_name: Optional[str] = None
    timestamp: Optional[str] = None
    fields: Dict[str, Any] = field(default_factory=dict)


def _maybe_expand_mcp_parameters(fields: Dict[str, Any]) -> None:
    """For tool_result events with tool_name=mcp_tool, extract MCP server/tool from JSON parameters."""
    if fields.get("tool_name") != "mcp_tool":
        return
    raw = fields.get("tool_parameters")
    if raw is None:
        return
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except Exception:
            return
    elif isinstance(raw, dict):
        data = raw
    else:
        return
    server = data.get("mcp_server_name") or data.get("mcp_server_nol_name")
    if server and "mcp_server_name" not in fields:
        fields["mcp_server_name"] = server
    tool = data.get("mcp_tool_name")
    if tool and "mcp_tool_name" not in fields:
        fields["mcp_tool_name"] = tool


def parse_logs(payload: Dict[str, Any]) -> List[LogRow]:
    """Walk an OTLP logs envelope into LogRow records."""
    out: List[LogRow] = []
    for resource_log in payload.get("resourceLogs", []) or []:
        for scope_log in resource_log.get("scopeLogs", []) or []:
            for rec in scope_log.get("logRecords", []) or []:
                try:
                    attrs = _attrs_to_dict(rec.get("attributes"))
                except Exception:
                    attrs = {}
                event_name = attrs.get("event.name") or attrs.get("event_name")
                timestamp = _ns_to_iso(rec.get("timeUnixNano") or rec.get("observedTimeUnixNano"))
                fields: Dict[str, Any] = {}
                # Map known aliases
                for k, v in attrs.items():
                    col = ATTR_ALIASES.get(k)
                    if not col:
                        # keep raw key for mcp expansion / unknowns
                        fields.setdefault(k, v)
                        continue
                    fields[col] = v
                # Stash tool_parameters for MCP expansion (key not in aliases)
                if "tool_parameters" in attrs and "tool_parameters" not in fields:
                    fields["tool_parameters"] = attrs["tool_parameters"]
                _maybe_expand_mcp_parameters(fields)
                # Coerce types for known columns
                if "tool_success" in fields:
                    fields["tool_success"] = _coerce_bool(fields["tool_success"])
                for k in ("tool_duration_ms", "api_duration_ms", "input_tokens",
                          "output_tokens", "cache_read_tokens", "cache_create_tokens",
                          "status_code", "attempt_count", "prompt_length",
                          "tool_result_size_bytes"):
                    if k in fields:
                        fields[k] = _coerce_int(fields[k])
                if "cost_usd" in fields:
                    fields["cost_usd"] = _coerce_float(fields["cost_usd"])
                # body may carry a string we want to surface
                body = rec.get("body")
                if isinstance(body, dict):
                    body_str = _attr_value(body)
                    if isinstance(body_str, str) and "error_message" not in fields:
                        # Only treat the body as an error_message for api_error / similar
                        if event_name in ("api_error",):
                            fields["error_message"] = body_str
                out.append(LogRow(event_name=event_name, timestamp=timestamp, fields=fields))
    return out


def to_event_row(rec: LogRow) -> Dict[str, Any]:
    """Build the dict used by INSERT INTO otel_events."""
    row: Dict[str, Any] = {col: None for col in LOG_FIELDS}
    for col in LOG_FIELDS:
        if col in rec.fields:
            row[col] = rec.fields[col]
    row["event_name"] = rec.event_name
    row["timestamp"] = rec.timestamp
    return row


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

@dataclass
class MetricRow:
    metric_name: Optional[str]
    metric_type: Optional[str]
    value: Optional[float]
    session_id: Optional[str]
    model: Optional[str]
    timestamp: Optional[str]


def _datapoint_value(dp: Dict[str, Any]) -> Optional[float]:
    if "asInt" in dp:
        try:
            return float(int(dp["asInt"]))
        except (TypeError, ValueError):
            return None
    if "asDouble" in dp:
        try:
            return float(dp["asDouble"])
        except (TypeError, ValueError):
            return None
    return None


def parse_metrics(payload: Dict[str, Any]) -> List[MetricRow]:
    out: List[MetricRow] = []
    for resource_metric in payload.get("resourceMetrics", []) or []:
        for scope_metric in resource_metric.get("scopeMetrics", []) or []:
            for metric in scope_metric.get("metrics", []) or []:
                name = metric.get("name")
                # Type comes from which key is present
                for type_key, type_name in (("sum", "counter"), ("gauge", "gauge"),
                                            ("histogram", "histogram"),
                                            ("exponentialHistogram", "histogram"),
                                            ("summary", "summary")):
                    body = metric.get(type_key)
                    if not body:
                        continue
                    for dp in body.get("dataPoints", []) or []:
                        try:
                            attrs = _attrs_to_dict(dp.get("attributes"))
                        except Exception:
                            attrs = {}
                        value = _datapoint_value(dp)
                        if value is None and type_key == "histogram":
                            try:
                                value = float(dp.get("sum") or 0)
                            except Exception:
                                value = None
                        ts = _ns_to_iso(dp.get("timeUnixNano") or dp.get("startTimeUnixNano"))
                        out.append(MetricRow(
                            metric_name=name,
                            metric_type=type_name,
                            value=value,
                            session_id=attrs.get("session.id") or attrs.get("session_id"),
                            model=attrs.get("model"),
                            timestamp=ts,
                        ))
                        break  # one type-key per metric
    return out
