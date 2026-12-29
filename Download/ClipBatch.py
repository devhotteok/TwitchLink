from Core import App
from Download.DownloadInfo import DownloadInfo
from Download.Downloader.TwitchDownloader import TwitchDownloader
from Services import ContentManager
from Services.FileNameLocker import FileNameLocker
from Services.Twitch.Playback import TwitchPlaybackGenerator
from Services.Utils.Utils import Utils

from PyQt6 import QtCore


class ClipBatch(QtCore.QObject):
    REQUEST_INTERVAL_MS = 250
    progressChanged = QtCore.pyqtSignal(int, int)
    finished = QtCore.pyqtSignal()

    def __init__(self, manager):
        super().__init__(manager)
        self._manager = manager
        self._manager.completedSignal.connect(self._downloadFinished)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._advance)
        self._running = False
        self._request = None
        self._downloadId = None
        self._clips = []
        self._slugs = set()
        self._cursors = set()

    def isRunning(self) -> bool:
        return self._running

    def start(self, channel: str, clipFilter: str, directory: str) -> None:
        if self._running:
            return
        self._channel = channel
        self._filter = clipFilter
        self._directory = directory
        self._cursor = ""
        self.completed = 0
        self.skipped = 0
        self.failed = False
        self._running = True
        self._timer.start(0)

    def cancel(self) -> None:
        if self._running:
            if self._downloadId is not None:
                self._manager.get(self._downloadId).cancel()
            self._finish()

    def _finish(self, failed: bool = False) -> None:
        self._timer.stop()
        self._running = False
        self.failed = failed
        self._request = None
        self._downloadId = None
        self._clips.clear()
        self._slugs.clear()
        self._cursors.clear()
        self.finished.emit()

    def _advance(self) -> None:
        if not TwitchDownloader.isCreationEnabled():
            self._finish(failed=True)
            return
        if not self._clips:
            if self._cursor is None:
                self._finish()
                return
            self._cursors.add(self._cursor)
            self._request = App.TwitchGQL.getChannelClips(channel=self._channel, filter=self._filter, cursor=self._cursor)
            self._request.finished.connect(self._pageReady)
            return

        clip = self._clips[0]
        try:
            App.ContentManager.checkRestriction(clip)
        except ContentManager.Exceptions.RestrictedContent:
            self._skip()
            return
        self._request = TwitchPlaybackGenerator.TwitchClipPlaybackGenerator(clip.slug, parent=self)
        self._request.finished.connect(self._playbackReady)

    def _pageReady(self, response) -> None:
        if response is not self._request:
            return
        self._request = None
        if response.getError() is not None:
            self._finish(failed=True)
            return
        page = response.getData()
        for clip in page.data:
            if clip.slug and clip.slug not in self._slugs:
                self._slugs.add(clip.slug)
                self._clips.append(clip)
        if page.hasNextPage and (not page.cursor or page.cursor in self._cursors):
            self._finish(failed=True)
            return
        self._cursor = page.cursor if page.hasNextPage else None
        self._timer.start(self.REQUEST_INTERVAL_MS)

    def _playbackReady(self, generator) -> None:
        if generator is not self._request:
            return
        self._request = None
        error = generator.getError()
        if isinstance(error, (TwitchPlaybackGenerator.Exceptions.ClipNotFound, TwitchPlaybackGenerator.Exceptions.NoAvailableResolutions)):
            self._skip()
            return
        if error is not None or not TwitchDownloader.isCreationEnabled():
            self._finish(failed=True)
            return
        try:
            info = DownloadInfo(self._clips[0], generator.getData())
            path = Utils.createUniqueFile(self._directory, info.fileName, info.fileFormat, exclude=FileNameLocker.getLockedFiles())
            info.setAbsoluteFileName(path)
            self._downloadId = self._manager.create(info, batch=True)
        except Exception as error:
            App.Instance.logger.exception(error)
            self._finish(failed=True)

    def _skip(self) -> None:
        self._clips.pop(0)
        self.skipped += 1
        self._next()

    def _downloadFinished(self, downloaderId) -> None:
        if downloaderId != self._downloadId:
            return
        self._downloadId = None
        if self._manager.get(downloaderId).status.getError() is not None:
            self._finish(failed=True)
            return
        self.completed += 1
        self._clips.pop(0)
        # Let the history and preview finish processing the completion signal
        # before dropping this batch item's progress widget.
        QtCore.QTimer.singleShot(0, lambda: self._manager.remove(downloaderId))
        self._next()

    def _next(self) -> None:
        self.progressChanged.emit(self.completed, self.skipped)
        if not self._running:
            return
        if self._clips or self._cursor is not None:
            self._timer.start(self.REQUEST_INTERVAL_MS)
        else:
            self._finish()
