import unittest
from types import SimpleNamespace

from PyQt6 import QtCore

from Services.BookmarkNotifier import BookmarkNotifier


class Response(QtCore.QObject):
    finished = QtCore.pyqtSignal(object)

    def __init__(self, login):
        super().__init__()
        self.login = login

    def answer(self, streamId=None, live=True, error=None):
        stream = None if streamId is None else SimpleNamespace(id=streamId, isLive=lambda: live)
        self.channel = SimpleNamespace(login=self.login, stream=stream)
        self.error = error
        self.finished.emit(self)

    def getError(self):
        return self.error

    def getData(self):
        return self.channel


class FakeAPI:
    def __init__(self):
        self.requests = []

    def getChannel(self, login):
        request = Response(login)
        self.requests.append(request)
        return request


class BookmarkNotifierTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])

    def setUp(self):
        self.api = FakeAPI()
        self.notifier = BookmarkNotifier(self.api)
        self.alerts = []
        self.notifier.wentLive.connect(lambda channel: self.alerts.append(channel.login))
        self.addCleanup(self.notifier.setBookmarks, [])

    def nextRequest(self):
        timer = self.notifier._timer
        self.assertTrue(timer.isActive())
        count = len(self.api.requests)
        timer.stop()
        timer.timeout.emit()
        self.assertEqual(len(self.api.requests), count + 1)
        self.assertFalse(timer.isActive())
        return self.api.requests[-1]

    def test_bookmark_formats_and_round_robin(self):
        self.notifier.setBookmarks([
            " Example ", "https://www.twitch.tv/example", "TWITCH.TV/Other/",
            "https://www.twitch.tv/videos/123", "https://clips.twitch.tv/abc",
            "https://example.com/not_twitch", "", "123",
        ])
        for name in ["example", "other", "123", "example"]:
            response = self.nextRequest()
            self.assertEqual(response.login, name)
            response.answer()
            self.assertEqual(self.notifier._timer.interval(), 100000)
        self.assertEqual(self.alerts, [])

    def test_live_once_per_stream_even_after_network_failure(self):
        self.notifier.setBookmarks(["example"])
        self.nextRequest().answer()
        self.nextRequest().answer("1", live=False)
        self.assertEqual(self.alerts, [])
        self.nextRequest().answer("1")
        self.nextRequest().answer(error=RuntimeError())
        self.nextRequest().answer("1")
        self.assertEqual(self.alerts, ["example"])
        self.nextRequest().answer("2")
        self.assertEqual(self.alerts, ["example", "example"])
        self.nextRequest().answer()
        self.nextRequest().answer("3")
        self.assertEqual(self.alerts, ["example"] * 3)

    def test_disabled_or_removed_during_request(self):
        self.notifier.setBookmarks(["first", "second"])
        response = self.nextRequest()
        self.notifier.setBookmarks(["second"])
        self.assertFalse(self.notifier._timer.isActive())
        response.answer("1")
        response = self.nextRequest()
        self.assertEqual(response.login, "second")
        self.notifier.setBookmarks([])
        response.answer("2")
        self.assertFalse(self.notifier._timer.isActive())
        self.assertEqual(self.alerts, [])

    def test_reorder_does_not_repeat_a_live_alert(self):
        self.notifier.setBookmarks(["a", "b"])
        self.nextRequest().answer("1")
        self.notifier.setBookmarks(["b", "a"])
        self.nextRequest().answer("2")
        self.nextRequest().answer("1")
        self.assertEqual(self.alerts, ["a", "b"])

    def test_edits_do_not_starve_other_bookmarks(self):
        self.notifier.setBookmarks(["first", "second"])
        request = self.nextRequest()
        self.notifier.setBookmarks(["first", "second", "third"])
        request.answer("1")
        request = self.nextRequest()
        self.assertEqual(request.login, "second")
        self.notifier.setBookmarks([])
        self.notifier.setBookmarks(["second"])
        request.answer("late")
        self.assertEqual(self.alerts, ["first"])
        self.nextRequest().answer("2")
        self.assertEqual(self.alerts, ["first", "second"])

    def test_no_burst_for_large_or_empty_lists(self):
        self.notifier.setBookmarks(["", "invalid login"])
        self.assertFalse(self.notifier._timer.isActive())
        self.notifier.setBookmarks([f"example{i}" for i in range(200)])
        self.nextRequest().answer()
        self.assertEqual(self.notifier._timer.interval(), 15000)
        self.assertEqual(len(self.api.requests), 1)
        self.notifier.setBookmarks([])
        self.assertFalse(self.notifier._timer.isActive())
