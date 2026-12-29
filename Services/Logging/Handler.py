from .Filter import RangeFilter

import logging
import logging.handlers
import os


class StreamHandler(logging.StreamHandler):
    def __init__(self, minLevel: int = logging.DEBUG, maxLevel: int = logging.CRITICAL, formatString: str | None = None):
        super().__init__()
        self.setLevel(minLevel)
        self.setFormatter(logging.Formatter(formatString))
        self.addFilter(RangeFilter(minLevel, maxLevel))


class FileHandler(logging.handlers.RotatingFileHandler):
    def __init__(self, filePath: str, formats: list[dict], maxBytes: int, backupCount: int):
        super().__init__(filePath, maxBytes=maxBytes, backupCount=backupCount, encoding="utf-8")
        # All levels must share the same file handle so renames work on Windows.
        self._formatters = {}
        for spec in formats:
            formatter = logging.Formatter(spec["formatString"])
            for level in range(spec["minLevel"], spec["maxLevel"] + 1):
                self._formatters[level] = formatter

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno in self._formatters and super().filter(record)

    def format(self, record: logging.LogRecord) -> str:
        return self._formatters[record.levelno].format(record)

    def shouldRollover(self, record: logging.LogRecord) -> bool:
        if self.stream is None:
            self.stream = self._open()
        position = self.stream.tell()
        if not position or self.maxBytes <= 0:
            return False
        # Count actual bytes, including translated newlines. Keep a single
        # oversized message intact instead of rolling an empty file.
        text = (self.format(record) + self.terminator).replace("\n", os.linesep)
        return position + len(text.encode("utf-8")) > self.maxBytes