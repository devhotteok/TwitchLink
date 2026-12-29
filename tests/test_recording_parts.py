from pathlib import Path
import tempfile
import unittest

from Download.Downloader.Core.Engine.Playlist.RecordingParts import RecordingParts
from Services.FileNameLocker import FileNameLocker


class RecordingPartsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.original = Path(folder.name) / "tour.比赛.ts"

    def parts(self, minutes):
        parts = RecordingParts(minutes)
        self.addCleanup(parts.unlock)
        return parts

    def test_disabled_by_default(self):
        parts = self.parts(0)
        parts.duration = 100000000
        self.assertFalse(parts.shouldSplit(60000))

    def test_exact_boundary_and_oversized_segment(self):
        parts = self.parts(1)
        self.assertFalse(parts.shouldSplit(65000))
        parts.duration = 59000
        self.assertFalse(parts.shouldSplit(1000))
        self.assertTrue(parts.shouldSplit(1001))
        parts.duration = 65000
        self.assertFalse(parts.shouldSplit(0))
        self.assertTrue(parts.shouldSplit(1))

    def test_fifteen_hours_in_two_files(self):
        parts = self.parts(720)
        durations = []
        for _ in range(15 * 360):
            if parts.shouldSplit(10000):
                durations.append(parts.duration)
                parts.nextFile(str(self.original), 1024)
            parts.duration += 10000
        durations.append(parts.duration)
        self.assertEqual(durations, [12 * 3600000, 3 * 3600000])
        self.assertEqual(parts.completedBytes, 1024)

    def test_existing_files_and_locks(self):
        parts = self.parts(1)
        existing = self.original.with_name("tour.比赛.part002.ts")
        existing.write_bytes(b"keep me")
        second = parts.nextFile(str(self.original), 120)
        self.assertNotEqual(Path(second), existing)
        self.assertFalse(FileNameLocker.isAvailable(second))
        third = parts.nextFile(str(self.original), 350)
        self.assertEqual(Path(third).name, "tour.比赛.part003.ts")
        self.assertTrue(FileNameLocker.isAvailable(second))
        self.assertFalse(FileNameLocker.isAvailable(third))
        self.assertEqual(existing.read_bytes(), b"keep me")
        self.assertEqual(parts.completedBytes, 470)
        parts.unlock()
        self.assertTrue(FileNameLocker.isAvailable(third))
