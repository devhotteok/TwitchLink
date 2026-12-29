import tempfile
import unittest
from pathlib import Path

from PyQt6 import QtCore

from Core.GlobalExceptions import Exceptions
from Download.Downloader.Core.Engine.File.FileDownloader import FileDownloader
from Download.Downloader.Core.Engine.Playlist.MutableSegmentDownloader import MutableSegmentDownloader
from Download.Downloader.Core.Engine.Playlist.SegmentDownloader import SegmentDownloader
from Services.Playlist.Segment import Segment


class SegmentIntegrityTest(unittest.TestCase):
    packet = b"\x47" + bytes(187)

    @classmethod
    def setUpClass(cls):
        cls.app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
        cls.segment = Segment(42, QtCore.QUrl("https://example.invalid/42.ts"), None, 1000, 0)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "42.ts"

    def test_partial_packet_retries_before_reporting_success(self):
        downloader = SegmentDownloader(None, self.segment, str(self.path))
        events = []
        downloader.finished.connect(lambda _: events.append("finished"))
        downloader._retryRequired.connect(lambda _: events.append("retry"))
        self.path.write_bytes(self.packet * 8 + self.packet[:73])
        downloader._onFinished()
        self.assertEqual(events, ["retry"])
        self.assertFalse(self.path.exists())
        self.assertFalse(downloader.isFinished())
        downloader._retryTimer.stop()
        downloader._retryTimerTimeout()
        self.path.write_bytes(self.packet * 9)
        downloader._onFinished()
        self.assertEqual(events, ["retry", "finished"])
        self.assertIsNone(downloader.getError())
        self.assertEqual(self.path.read_bytes(), self.packet * 9)

    def test_empty_and_truncated_segments(self):
        for kind in (SegmentDownloader, MutableSegmentDownloader):
            for data in (b"", self.packet * 6 + self.packet[:1], self.packet * 7 + self.packet[:-1]):
                with self.subTest(kind=kind, size=len(data)):
                    self.path.write_bytes(data)
                    downloader = kind(None, self.segment, str(self.path))
                    self.assertIsInstance(downloader._validateDownload(), Exceptions.NetworkError)
                    self.assertFalse(downloader.file.isOpen())

    def test_skip_other_formats_and_ambiguous_tails(self):
        for data in (self.packet * 8, b"short", b"\x00\x00\x00\x18ftyp" + bytes(1500),
                     self.packet * 8 + b"trailer", b"G" + bytes(1400)):
            with self.subTest(size=len(data)):
                self.path.write_bytes(data)
                downloader = SegmentDownloader(None, self.segment, str(self.path))
                self.assertIsNone(downloader._validateDownload())
                self.assertFalse(downloader.file.isOpen())

    def test_ordinary_files_are_unaffected(self):
        self.path.write_bytes(self.packet * 7 + self.packet[:73])
        downloader = FileDownloader(None, self.segment.url, str(self.path))
        downloader._onFinished()
        self.assertTrue(downloader.isFinished())
        self.assertIsNone(downloader.getError())
