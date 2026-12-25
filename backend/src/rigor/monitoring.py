from typing import TYPE_CHECKING, Any, cast

import sentry_sdk
from pydantic import SecretStr

if TYPE_CHECKING:
    from sentry_sdk._types import DataCollectionUserOptions
    from sentry_sdk.types import Event, Hint

ALLOWED_EVENT_KEYS = frozenset(
    {"event_id", "timestamp", "level", "platform", "release", "environment", "sdk", "exception"}
)
ALLOWED_FRAME_KEYS = frozenset({"filename", "function", "module", "lineno", "in_app"})

# Replaces send_default_pii=False, removed in sentry-sdk 3; omitted categories default to on.
COLLECT_NOTHING: "DataCollectionUserOptions" = {
    "user_info": False,
    "cookies": {"mode": "off"},
    "http_headers": {"request": {"mode": "off"}},
    "http_bodies": [],
    "url_query_params": {"mode": "off"},
    "graphql": {"document": False, "variables": False},
    "gen_ai": {"inputs": False, "outputs": False},
    "mcp": {"inputs": False, "outputs": False},
    "database_query_data": False,
    "queues": False,
    "stack_frame_variables": False,
    "frame_context_lines": 0,
}


def configure_monitoring(dsn: SecretStr | None) -> bool:
    if dsn is None:
        return False
    sentry_sdk.init(
        dsn=dsn.get_secret_value(),
        data_collection=COLLECT_NOTHING,
        max_request_body_size="never",
        max_breadcrumbs=0,
        auto_session_tracking=False,
        trace_propagation_targets=[],
        before_send=strip_content,
        before_send_log=_discard,
        before_send_metric=_discard,
    )
    return True


def _discard(_item: object, _hint: object) -> None:
    return None


def strip_content(event: "Event", _hint: "Hint") -> "Event":
    """Keep only where an error happened, never what was being processed."""
    fields: dict[str, Any] = dict(event)
    safe = {key: value for key, value in fields.items() if key in ALLOWED_EVENT_KEYS}
    if "exception" in safe:
        exceptions = (safe["exception"] or {}).get("values") or []
        safe["exception"] = {"values": [_strip_exception(item) for item in exceptions]}
    return cast("Event", safe)


def _strip_exception(exception: dict[str, Any]) -> dict[str, Any]:
    frames = (exception.get("stacktrace") or {}).get("frames") or []
    return {
        "type": exception.get("type"),
        "module": exception.get("module"),
        "stacktrace": {
            "frames": [
                {key: value for key, value in frame.items() if key in ALLOWED_FRAME_KEYS}
                for frame in frames
            ]
        },
    }
