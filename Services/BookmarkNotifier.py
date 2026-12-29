from Search.Config import Config
from Search.QueryParser import TwitchQueryParser

from PyQt6 import QtCore

import re


class BookmarkNotifier(QtCore.QObject):
    wentLive = QtCore.pyqtSignal(object)
    CHECK_INTERVAL_MS = 5 * 60 * 1000
    MIN_REQUEST_INTERVAL_MS = 15000

    def __init__(self, api, parent: QtCore.QObject | None = None):
        super().__init__(parent=parent)
        self._api = api
        self._logins = []
        self._live = {}
        self._pending = None
        self._pendingLogin = None
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._checkNext)

    def setBookmarks(self, bookmarks: list[str]) -> None:
        logins = {}
        for bookmark in bookmarks:
            mode, login = TwitchQueryParser.parseUrl(bookmark.strip().lower())
            if (mode.isUnknown() or mode.isChannel()) and re.fullmatch(Config.CHANNEL_ID_REGEX, login):
                logins[login] = None
        # Keep our place when settings change while a request is in flight.
        previous = set(self._logins)
        self._logins = [login for login in self._logins if login in logins]
        self._logins.extend(login for login in logins if login not in previous)
        self._live = {key: value for key, value in self._live.items() if key in logins}
        if self._pendingLogin not in logins:
            # Ignore a late reply even if the bookmark is added back in the meantime.
            self._pendingLogin = None
        if not self._logins:
            self._timer.stop()
        elif self._pending is None:
            if not self._timer.isActive():
                self._timer.start(0)
            elif self._timer.remainingTime() > self._interval():
                self._timer.start(self._interval())

    def _interval(self) -> int:
        return max(self.MIN_REQUEST_INTERVAL_MS, self.CHECK_INTERVAL_MS // len(self._logins))

    def _checkNext(self) -> None:
        login = self._logins.pop(0)
        self._logins.append(login)
        self._pendingLogin = login
        self._pending = self._api.getChannel(login=login)
        self._pending.finished.connect(self._finished)

    def _finished(self, response) -> None:
        login = self._pendingLogin
        self._pending = None
        self._pendingLogin = None
        if self._logins:
            self._timer.start(self._interval())
        if login is None or response.getError() is not None:
            return
        channel = response.getData()
        stream = channel.stream
        if stream is None or not stream.isLive():
            self._live.pop(login, None)
        elif login not in self._live or self._live[login] != stream.id:
            self._live[login] = stream.id
            self.wentLive.emit(channel)
