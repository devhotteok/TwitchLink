from Download.DownloadInfo import DownloadInfo
from Download.ClipBatch import ClipBatch
from Download.Downloader.TwitchDownloader import TwitchDownloader
from Download.Downloader.Core.StreamDownloader import StreamDownloader
from Download.Downloader.Core.VideoDownloader import VideoDownloader
from Download.Downloader.Core.ClipDownloader import ClipDownloader

from PyQt6 import QtCore

import uuid


class DownloadManager(QtCore.QObject):
    createdSignal = QtCore.pyqtSignal(object)
    destroyedSignal = QtCore.pyqtSignal(object)
    startedSignal = QtCore.pyqtSignal(object)
    completedSignal = QtCore.pyqtSignal(object)
    runningCountChangedSignal = QtCore.pyqtSignal(int)

    def __init__(self, parent: QtCore.QObject | None = None):
        super().__init__(parent=parent)
        self.downloaders: dict[uuid.UUID, StreamDownloader | VideoDownloader | ClipDownloader] = {}
        self.runningDownloaders: list[StreamDownloader | VideoDownloader | ClipDownloader] = []
        self.clipBatch = ClipBatch(self)
        self._batchItem = None

    def onStart(self, downloader: StreamDownloader | VideoDownloader | ClipDownloader) -> None:
        self.runningDownloaders.append(downloader)
        self.runningCountChangedSignal.emit(len(self.runningDownloaders))
        self.startedSignal.emit(downloader.getId())

    def onFinish(self, downloader: StreamDownloader | VideoDownloader | ClipDownloader) -> None:
        self.runningDownloaders.remove(downloader)
        self.runningCountChangedSignal.emit(len(self.runningDownloaders))
        self.completedSignal.emit(downloader.getId())

    def create(self, downloadInfo: DownloadInfo, *, batch: bool = False) -> uuid.UUID:
        downloader = TwitchDownloader.create(downloadInfo, parent=self)
        downloader.started.connect(self.onStart)
        downloader.finished.connect(self.onFinish)
        downloaderId = downloader.getId()
        self.downloaders[downloaderId] = downloader
        if batch:
            self._batchItem = downloaderId
        self.createdSignal.emit(downloaderId)
        return downloaderId

    def isBatchItem(self, downloaderId: uuid.UUID) -> bool:
        return self._batchItem == downloaderId

    def get(self, downloaderId: uuid.UUID) -> StreamDownloader | VideoDownloader | ClipDownloader:
        return self.downloaders[downloaderId]

    def remove(self, downloaderId: uuid.UUID) -> None:
        if downloaderId in self.downloaders and not self.downloaders[downloaderId].isRunning():
            if self._batchItem == downloaderId:
                self._batchItem = None
            self.downloaders.pop(downloaderId).deleteLater()
            self.destroyedSignal.emit(downloaderId)

    def cancelAll(self) -> None:
        self.clipBatch.cancel()
        for downloader in self.downloaders.values():
            downloader.cancel()

    def getRunningDownloaders(self) -> list[StreamDownloader | VideoDownloader | ClipDownloader]:
        return self.runningDownloaders

    def isDownloaderRunning(self) -> bool:
        return self.clipBatch.isRunning() or len(self.getRunningDownloaders()) != 0