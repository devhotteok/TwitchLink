from .BaseDownloader import BaseDownloader
from .Engine.StreamEngine import StreamEngine

from PyQt6 import QtCore


class StreamDownloader(BaseDownloader):
    _finishPlaylistRequested = QtCore.pyqtSignal()
    _finishPlaylistPending = False

    def finishCurrentPlaylist(self) -> None:
        self._finishPlaylistPending = True
        self._finishPlaylistRequested.emit()

    def _createEngine(self) -> StreamEngine:
        engine = StreamEngine(
            downloadInfo=self.downloadInfo,
            status=self.status,
            progress=self.progress,
            logger=self.logger,
            parent=None
        )
        self._abortRequested.connect(engine.abort)
        self._finishPlaylistRequested.connect(engine.finishCurrentPlaylist)
        # A category change can arrive before the worker thread creates its engine.
        if self._finishPlaylistPending:
            QtCore.QTimer.singleShot(0, engine.finishCurrentPlaylist)
        return engine