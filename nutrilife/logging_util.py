"""Structured logging dengan redaksi otomatis data kesehatan dan kredensial sensitif."""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

SENSITIVE_KEYS = {
    "password", "password_hash", "salt", "token", "secret", "api_key", "totp_secret",
    "recovery_code", "systolic", "diastolic", "glucose", "cholesterol", "hdl", "ldl",
    "triglycerides", "weight_kg", "height_cm", "allergies", "conditions", "health_data",
    "email", "phone", "waist_cm", "heart_rate",
}


def redact_payload(data: Any) -> Any:
    """Hapus atau samarkan nilai sensitif sebelum ditulis ke log."""
    if isinstance(data, dict):
        sanitized: dict[str, Any] = {}
        for k, v in data.items():
            key_lower = str(k).lower()
            if any(s in key_lower for s in SENSITIVE_KEYS):
                sanitized[k] = "[REDACTED]"
            else:
                sanitized[k] = redact_payload(v)
        return sanitized
    if isinstance(data, list):
        return [redact_payload(x) for x in data[:20]]
    if isinstance(data, str) and len(data) > 500:
        return data[:500] + "...[TRUNCATED]"
    return data


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "extra_data", None)
        if extra is not None:
            payload["data"] = redact_payload(extra)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def get_logger(name: str = "nutrilife") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        level_name = os.getenv("NUTRILIFE_LOG_LEVEL", "INFO").upper()
        logger.setLevel(getattr(logging, level_name, logging.INFO))
        handler = logging.StreamHandler()
        handler.setFormatter(_JsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    return logger


def log_event(logger: logging.Logger, level: int, message: str, **fields: Any) -> None:
    logger.log(level, message, extra={"extra_data": fields})
