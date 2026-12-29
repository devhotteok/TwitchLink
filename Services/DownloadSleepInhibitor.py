import ctypes
import os
import subprocess
import sys


ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _setExecutionState(flags: int) -> int:
    change = ctypes.WinDLL("kernel32", use_last_error=True).SetThreadExecutionState
    change.argtypes = [ctypes.c_uint32]
    change.restype = ctypes.c_uint32
    previous = change(flags)
    if not previous:
        raise ctypes.WinError(ctypes.get_last_error())
    return previous


class DownloadSleepInhibitor:
    """One idle-sleep request shared by all downloads on the application thread."""

    def __init__(self, logger):
        self._logger = logger
        self._previousState: int | None = None
        self._caffeinate: subprocess.Popen | None = None

    def setActive(self, active: bool) -> None:
        if not active:
            self.release()
            return
        try:
            if sys.platform == "win32" and self._previousState is None:
                self._previousState = _setExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
            elif sys.platform == "darwin" and (self._caffeinate is None or self._caffeinate.poll() is not None):
                # Also release the assertion if the application exits unexpectedly.
                self._caffeinate = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
        except OSError as error:
            self._logger.warning(f"Could not prevent idle sleep: {error}")

    def release(self) -> None:
        try:
            if self._previousState is not None:
                _setExecutionState(ES_CONTINUOUS | self._previousState)
                self._previousState = None
            if self._caffeinate is not None:
                if self._caffeinate.poll() is None:
                    self._caffeinate.terminate()
                    try:
                        self._caffeinate.wait(timeout=0.5)
                    except subprocess.TimeoutExpired:
                        self._caffeinate.kill()
                        self._caffeinate.wait(timeout=0.5)
                self._caffeinate = None
        except (OSError, subprocess.TimeoutExpired) as error:
            self._logger.warning(f"Could not release idle sleep request: {error}")
