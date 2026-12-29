from .Playlist.PlaylistEngine import PlaylistEngine

from PyQt6 import QtCore


class StreamEngine(PlaylistEngine):
    _stoppedBeforeInput = False

    def finishCurrentPlaylist(self) -> None:
        """Stop refreshing, drain queued segments and close the output normally."""
        if self.status.isDone() or not self.status.terminateState.isFalse() or self._playlistManager.playlist.isEndList():
            return
        self._refreshTimer.stop()
        if self._playlistManager.isRunning():
            # Cancelling the refresh must not abort the segment queue or FFmpeg.
            with QtCore.QSignalBlocker(self._playlistManager):
                self._playlistManager.abort()
        self._stoppedBeforeInput = not self._segmentDownloaders and self.progress.files == 0
        self._playlistManager.playlist.setEndList(True)
        self._checkDone()

    def _FFmpegProcessFinished(self) -> None:
        error = self._FFmpeg.getError()
        failedToStart = error is not None and error.value == QtCore.QProcess.ProcessError.FailedToStart.value
        if self._stoppedBeforeInput and self.status.terminateState.isFalse() and not failedToStart:
            # Closing an empty pipe before the first segment produces no media
            # for FFmpeg to probe. Normal cleanup removes the empty output.
            self._FFmpeg.deleteLater()
            self._FFmpeg = None
            self._checkDone()
        else:
            super()._FFmpegProcessFinished()

    def _updatePlaylist(self) -> None:
        if not self._playlistManager.playlist.isEndList():
            super()._updatePlaylist()