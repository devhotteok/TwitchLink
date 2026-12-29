import logging
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from Services.Logging.Config import Config
from Services.Logging.Logger import Logger


class LogRotationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "recording.log"
        for key, value in (("STREAM_HANDLERS", []), ("LOG_FILE_MAX_BYTES", 256), ("LOG_FILE_BACKUPS", 2)):
            override = patch.object(Config, key, value, create=True)
            override.start()
            self.addCleanup(override.stop)

    def openLog(self, name=None):
        log = Logger(str(uuid.uuid4()) if name is None else name, str(self.path.parent), self.path.name)
        for handler in log.logger.handlers:
            self.addCleanup(handler.close)
        return log

    def test_mixed_levels_share_one_file_and_keep_their_formats(self):
        log = self.openLog()
        self.assertEqual(len(log.logger.handlers), 1)
        log.debug("raw output")
        log.info("start")
        log.warning("retrying")
        log.error("failed")
        lines = self.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 4)
        self.assertEqual(lines[0], "raw output")
        self.assertTrue(lines[1].endswith("][INFO] start"))
        self.assertTrue(lines[2].endswith("][WARNING] retrying"))
        self.assertRegex(lines[3], r"\[ERROR\]\[test_log_rotation\.py:\d+\] failed$")

    def test_root_still_omits_debug(self):
        with patch.object(logging, "root", logging.RootLogger(logging.DEBUG)):
            log = self.openLog("")
            log.debug("hidden")
            log.info("visible")
            lines = self.path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertTrue(lines[0].endswith("][INFO] visible"))

    def test_rotates_and_bounds_the_number_of_backups(self):
        log = self.openLog()
        for i in range(100):
            log.warning("pipe failed %d", i)
        self.assertEqual(Path(log.getPath()), self.path)
        files = sorted(self.path.parent.iterdir())
        self.assertEqual([f.name for f in files], ["recording.log", "recording.log.1", "recording.log.2"])
        self.assertTrue(all(0 < f.stat().st_size <= Config.LOG_FILE_MAX_BYTES for f in files))
        self.assertIn("pipe failed 99", self.path.read_text(encoding="utf-8"))
        messages = [line for f in reversed(files) for line in f.read_text(encoding="utf-8").splitlines()]
        indices = [int(line.split()[-1]) for line in messages]
        self.assertEqual(indices, list(range(indices[0], 100)))

    def test_counts_encoded_bytes_and_platform_line_endings(self):
        log = self.openLog()
        first = "기록" * 30
        second = "新" * 30
        log.debug(first)
        log.debug(second)
        self.assertEqual(self.path.read_bytes(), (second + os.linesep).encode("utf-8"))
        self.assertEqual(Path(str(self.path) + ".1").read_bytes(), (first + os.linesep).encode("utf-8"))

    def test_single_large_record_is_not_split_or_dropped(self):
        log = self.openLog()
        message = "x" * 300
        log.debug(message)
        self.assertEqual(len(list(self.path.parent.iterdir())), 1)
        log.debug("next")
        self.assertEqual(Path(str(self.path) + ".1").read_text(encoding="utf-8"), message + "\n")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "next\n")
