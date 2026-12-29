"""One readable line per event in the terminal, one JSON line per event in the log file."""

import json
import logging
from pathlib import Path

_STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}


class _Json(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = {
            "time": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        } | {key: value for key, value in vars(record).items() if key not in _STANDARD}
        if record.exc_info:
            event["exception"] = self.formatException(record.exc_info)
        return json.dumps(event, default=str)


class _Terminal(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # A hosted server only keeps this stream, so the reason for a failure has to be in it.
        line = super().format(record)
        error = getattr(record, "error", None)
        return f"{line}: {error}" if error else line


def configure_logging(path: Path) -> None:
    logger = logging.getLogger("rebate_rag")
    if logger.handlers:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    terminal = logging.StreamHandler()
    terminal.setLevel(logging.WARNING)
    terminal.setFormatter(_Terminal("%(levelname)s %(name)s: %(message)s"))
    file = logging.FileHandler(path, encoding="utf-8")
    file.setFormatter(_Json())
    logger.setLevel(logging.INFO)
    logger.addHandler(terminal)
    logger.addHandler(file)
