import os

from Services.FileNameLocker import FileNameLocker
from Services.Utils.OSUtils import OSUtils


class RecordingParts:
    """Track media time and completed bytes independently of wall-clock speed."""

    def __init__(self, minutes: int):
        self.limit = minutes * 60000
        self.duration = 0
        self.number = 1
        self.completedBytes = 0
        self.initializationFile: str | None = None
        self._lock: FileNameLocker | None = None

    def shouldSplit(self, nextMilliseconds: int) -> bool:
        # Do not split a segment or create empty files for oversized segments.
        return (self.limit > 0 and self.duration > 0 and nextMilliseconds > 0
                and self.duration + nextMilliseconds > self.limit)

    def nextFile(self, original: str, completedSize: int) -> str:
        directory, filename = os.path.split(original)
        stem, extension = filename.rsplit(".", 1)
        path = OSUtils.createUniqueFile(directory, f"{stem}.part{self.number + 1:03d}", extension,
                                        exclude=FileNameLocker.getLockedFiles())
        self.unlock()
        self._lock = FileNameLocker(path)
        self._lock.lock()
        self.completedBytes += completedSize
        self.duration = 0
        self.number += 1
        return path

    def unlock(self) -> None:
        if self._lock is not None:
            self._lock.unlock()
            self._lock = None
