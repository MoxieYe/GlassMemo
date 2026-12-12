from __future__ import annotations

import logging
import logging.handlers
import os
import sys

from .constants import DATA_DIR

LOGGER_NAME = "glassmemo"
_FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_configured = False


def log_file():
    return DATA_DIR / "app.log"


def setup_logging(level: int = logging.INFO, console: bool | None = None) -> logging.Logger:
    """配置应用日志：默认写入 data/app.log，按 1 MB 轮转保留 3 份。

    日志写入失败（例如数据目录只读）时静默降级，不能因为记日志把程序拖垮。
    """
    global _configured
    logger = logging.getLogger(LOGGER_NAME)
    if _configured:
        return logger

    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    formatter = logging.Formatter(_FORMAT, _DATE_FORMAT)

    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            log_file(),
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        handler.setFormatter(formatter)
        handler.setLevel(level)
        logger.addHandler(handler)
    except OSError:
        pass

    if console is None:
        console = bool(os.environ.get("GLASSMEMO_LOG_CONSOLE"))
    if console:
        stream = logging.StreamHandler(sys.stderr)
        stream.setFormatter(formatter)
        stream.setLevel(level)
        logger.addHandler(stream)

    _configured = True
    return logger


def get_logger(name: str | None = None) -> logging.Logger:
    setup_logging()
    return logging.getLogger(LOGGER_NAME if not name else f"{LOGGER_NAME}.{name}")
