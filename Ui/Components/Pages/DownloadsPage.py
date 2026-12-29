from Core.Ui import *
from Ui.Components.Operators.NavigationBar import PageObject
from Ui.Components.Operators.TabManager import TabManager
from Ui.Components.Widgets.TimedMessageBox import TimedMessageBox

import enum
import uuid


class ScheduledShutdownTypes(enum.Enum):
    NONE = 0
    SHUTDOWN_APP = 1
    SHUTDOWN_SYSTEM = 2


class DownloadsPage(TabManager):
    accountPageShowRequested = QtCore.pyqtSignal()
    appShutdownRequested = QtCore.pyqtSignal()
    systemShutdownRequested = QtCore.pyqtSignal()

    def __init__(self, pageObject: PageObject, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent=parent)
        self.pageObject = pageObject
        self.downloads = Ui.Downloads(parent=self)
        self.downloads.accountPageShowRequested.connect(self.accountPageShowRequested)
        self.downloads.progressWindowRequested.connect(self.openDownloadTab)
        self.downloads.downloadHistoryRequested.connect(self.openDownloadHistory)
        self.addTab(self.downloads, icon=Icons.FOLDER, closable=False)
        App.DownloadManager.createdSignal.connect(self.downloaderCreated)
        App.DownloadManager.destroyedSignal.connect(self.downloaderDestroyed)
        App.DownloadManager.startedSignal.connect(self.downloadStarted)
        App.DownloadManager.completedSignal.connect(self.downloadCompleted)
        App.DownloadManager.runningCountChangedSignal.connect(self._changePageText)
        self._shutdownTimer = QtCore.QTimer(self)
        self._shutdownTimer.setSingleShot(True)
        self._shutdownTimer.timeout.connect(self.performScheduledShutdown)
        self._shutdownPrompt = None
        self._recordingCompleted = False
        self.downloads._ui.scheduledShutdown.currentIndexChanged.connect(self._shutdownActionChanged)
        App.DownloadManager.startedSignal.connect(self._cancelCountdown)
        App.ScheduledDownloadManager.downloaderCreatedSignal.connect(self._cancelCountdown)
        App.ScheduledDownloadManager.downloaderDestroyedSignal.connect(self._recordingFinished)
        App.ScheduledDownloadManager.enabledChangedSignal.connect(self.scheduledDownloadEnabledChanged)
        if not Utils.isSystemShutdownSupported():
            self.downloads._ui.scheduledShutdown.removeItem(ScheduledShutdownTypes.SHUTDOWN_SYSTEM.value)
        self.scheduledDownloadEnabledChanged(App.ScheduledDownloadManager.isEnabled())

    def openDownloadTab(self, downloaderId: uuid.UUID) -> None:
        tabIndex = self.getUniqueTabIndex(downloaderId)
        if tabIndex == None:
            downloadTab = Ui.Download(downloaderId, parent=self)
            downloadTab.accountPageShowRequested.connect(self.accountPageShowRequested)
            tabIndex = self.addTab(downloadTab, icon=Icons.DOWNLOAD, uniqueValue=downloaderId)
        self.setCurrentIndex(tabIndex)
        self.pageObject.show()

    def closeDownloadTab(self, downloaderId: uuid.UUID) -> None:
        tabIndex = self.getUniqueTabIndex(downloaderId)
        if tabIndex != None:
            self.closeTab(tabIndex)

    def openDownloadHistory(self) -> None:
        tabIndex = self.getUniqueTabIndex(Ui.DownloadHistories)
        if tabIndex == None:
            downloadHistoryTab = Ui.DownloadHistories(parent=self)
            downloadHistoryTab.accountPageShowRequested.connect(self.accountPageShowRequested)
            tabIndex = self.addTab(downloadHistoryTab, icon=Icons.HISTORY, uniqueValue=Ui.DownloadHistories)
        self.setCurrentIndex(tabIndex)
        self.pageObject.show()

    def downloaderCreated(self, downloaderId: uuid.UUID) -> None:
        self.downloads.downloaderCreated(downloaderId)
        if App.Preferences.general.isOpenProgressWindowEnabled():
            self.openDownloadTab(downloaderId)
        App.DownloadManager.get(downloaderId).start()

    def downloaderDestroyed(self, downloaderId: uuid.UUID) -> None:
        self.downloads.downloaderDestroyed(downloaderId)
        self.closeDownloadTab(downloaderId)

    def downloadStarted(self, downloaderId: uuid.UUID) -> None:
        self.downloads.downloadStarted(downloaderId)

    def downloadCompleted(self, downloaderId: uuid.UUID) -> None:
        self.downloads.downloadCompleted(downloaderId)
        if App.ScheduledDownloadManager.isEnabled():
            if App.DownloadManager.get(downloaderId).status.getError() is not None:
                self.setScheduledShutdown(None)
                return
            if not self._recordingCompleted:
                return
        self._queueShutdown()

    def _recordingFinished(self, scheduledDownload, downloader) -> None:
        if not App.ScheduledDownloadManager.isEnabled() or self.downloads._ui.scheduledShutdown.currentIndex() == ScheduledShutdownTypes.NONE.value:
            return
        if downloader.status.getError() is not None:
            # A stopped recording or a network retry is not a completed stream.
            self.setScheduledShutdown(None)
            return
        self._recordingCompleted = True
        self._queueShutdown()

    def _changePageText(self, downloadersCount: int) -> None:
        self.pageObject.setPageName("" if downloadersCount == 0 else str(downloadersCount))

    def setScheduledShutdown(self, action: ScheduledShutdownTypes | None = None) -> None:
        self.downloads._ui.scheduledShutdown.setCurrentIndex((action or ScheduledShutdownTypes.NONE).value)

    def _cancelCountdown(self) -> None:
        self._shutdownTimer.stop()
        if self._shutdownPrompt is not None:
            self._shutdownPrompt.reject()

    def _shutdownActionChanged(self) -> None:
        self._recordingCompleted = False
        self._cancelCountdown()

    def _canShutDown(self) -> bool:
        schedules = App.ScheduledDownloadManager
        if App.DownloadManager.isDownloaderRunning() or schedules.isDownloaderRunning():
            return False
        if schedules.isEnabled() and schedules.isBlocked():
            return False
        return not any(item.status.isGeneratingPlayback() for item in schedules.getScheduledDownloads())

    def _queueShutdown(self) -> None:
        if self.downloads._ui.scheduledShutdown.currentIndex() != ScheduledShutdownTypes.NONE.value and self._canShutDown():
            # Let the download managers finish handling the completion signal.
            self._shutdownTimer.start(0)

    def performScheduledShutdown(self) -> None:
        action = self.downloads._ui.scheduledShutdown.currentIndex()
        if self._shutdownPrompt is not None or not self._canShutDown():
            return
        if action == ScheduledShutdownTypes.SHUTDOWN_APP.value:
            message = T("#{appName} will shut down soon.", appName=Config.APP_NAME)
            timeout = Config.APP_SHUTDOWN_TIMEOUT
            request = self.appShutdownRequested
        elif action == ScheduledShutdownTypes.SHUTDOWN_SYSTEM.value:
            message = T("#System will shut down soon.")
            timeout = Config.SYSTEM_SHUTDOWN_TIMEOUT
            request = self.systemShutdownRequested
        else:
            return
        self._shutdownPrompt = TimedMessageBox(
            T("warning"), message,
            defaultButton=TimedMessageBox.StandardButton.Cancel,
            autoClickButton=TimedMessageBox.StandardButton.Ok,
            time=timeout, parent=self
        )
        result = self._shutdownPrompt.exec()
        self._shutdownPrompt.deleteLater()
        self._shutdownPrompt = None
        if self.downloads._ui.scheduledShutdown.currentIndex() != action:
            return
        if App.ScheduledDownloadManager.isEnabled():
            self.setScheduledShutdown(None)
        if result == TimedMessageBox.StandardButton.Ok and self._canShutDown():
            request.emit()

    def scheduledDownloadEnabledChanged(self, enabled: bool) -> None:
        self.setScheduledShutdown(None)
        self.downloads._ui.restrictedLabel.setText(T("#After a scheduled recording and all active downloads finish. Future streams are not included."))
        self.downloads._ui.restrictedLabel.setVisible(enabled)