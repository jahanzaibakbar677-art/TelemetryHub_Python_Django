import json
import logging
from datetime import datetime, timezone

_RESERVED = set(logging.LogRecord(None, None, "", 0, "", (), None).__dict__.keys())


class StructuredJSONFormatter(logging.Formatter):
    """Renders each log record as one JSON object per line.

    Any `extra={...}` keys passed to the logger call are merged into the
    output, which is how request IDs, device IDs, durations, etc. end up in
    the structured logs without string-formatting them into the message.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _RESERVED and key not in payload:
                payload[key] = value
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)
