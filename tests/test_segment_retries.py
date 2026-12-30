import unittest
from unittest.mock import Mock

from PyQt6 import QtCore, QtNetwork

from Core.GlobalExceptions import Exceptions
from Download.Downloader.Core.Engine.Config import Config
from Download.Downloader.Core.Engine.File.FileDownloader import FileDownloader
from Download.Downloader.Core.Engine.Playlist.MutableSegmentDownloader import MutableSegmentDownloader
from Download.Downloader.Core.Engine.Playlist.SegmentDownloader import SegmentDownloader
from Services.Playlist.Segment import Segment


class SegmentRetriesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
        cls.segment = Segment(42, QtCore.QUrl("https://example.invalid/42.ts"), None, 1000, 0)

    def failure(self, downloader):
        reply = Mock()
        reply.error.return_value = QtNetwork.QNetworkReply.NetworkError.TimeoutError
        reply.readAll.return_value = QtCore.QByteArray()
        downloader._raiseException(Exceptions.NetworkError(reply))

    def test_limit_counts_additional_rounds(self):
        higher = SegmentDownloader(None, self.segment, "", priority=1)
        for kind in (SegmentDownloader, MutableSegmentDownloader):
            for limit in (0, 1, 5):
                with self.subTest(kind=kind, limit=limit):
                    downloader = kind(None, self.segment, "")
                    downloader.setRetryLimit(limit)
                    retries = []
                    downloader.retryScheduled.connect(lambda _, number: retries.append(number))
                    for attempt in range(limit + 1):
                        if kind is MutableSegmentDownloader:
                            # Existing per-round URL fallbacks are not timed retries.
                            for _ in range(2):
                                self.failure(downloader)
                                self.assertLess(downloader.getPriority(), higher.getPriority())
                            self.assertEqual(len(retries), attempt)
                        self.failure(downloader)
                        if attempt < limit:
                            self.assertFalse(downloader.isFinished())
                            self.assertTrue(downloader._retryTimer.isActive())
                            downloader._retryTimer.stop()
                            downloader._retryTimerTimeout()
                    self.assertEqual(retries, list(range(1, limit + 1)))
                    self.assertTrue(downloader.isFinished())
                    self.assertIsInstance(downloader.getError(), Exceptions.NetworkError)

    def test_unlimited_retries_stay_cancellable_and_in_priority_band(self):
        downloader = SegmentDownloader(None, self.segment, "", priority=0)
        higher = SegmentDownloader(None, self.segment, "", priority=1)
        downloader.setRetryLimit(-1)
        for attempt in range(100):
            self.failure(downloader)
            self.assertLess(downloader.getPriority(), higher.getPriority())
            self.assertTrue(downloader._retryTimer.isActive())
            self.assertLessEqual(downloader._retryTimer.interval(), 60000)
            if attempt < 99:
                downloader._retryTimer.stop()
                downloader._retryTimerTimeout()
        downloader.abort()
        self.assertFalse(downloader._retryTimer.isActive())
        self.assertIsInstance(downloader.getError(), Exceptions.AbortRequested)

    def test_regular_file_keeps_default(self):
        downloader = FileDownloader(None, self.segment.url, "")
        for attempt in range(Config.FILE_REQUEST_MAX_RETRY_COUNT):
            self.failure(downloader)
            self.assertEqual(downloader._retryTimer.interval(),
                             (attempt + 1) * Config.FILE_REQUEST_RETRY_INTERVAL)
            downloader._retryTimer.stop()
            downloader._retryTimerTimeout()
        self.failure(downloader)
        self.assertTrue(downloader.isFinished())
