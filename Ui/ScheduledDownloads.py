from Core.Ui import *
from Download.ScheduledDownloadBackup import ScheduledDownloadBackup
from Download.ScheduledDownloadPreset import ScheduledDownloadPreset
from Services.Messages import Messages
from Services.PartnerContent.PartnerContentInFeedWidgetListViewer import PartnerContentInFeedWidgetListViewer

import uuid


class ScheduledDownloads(QtWidgets.QWidget):
    def __init__(self, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent=parent)
        self.previewWidgets = {}
        self._ui = UiLoader.load("scheduledDownloads", self)
        App.ThemeManager.themeUpdated.connect(self._setupThemeStyle)
        self._setupThemeStyle()
        self._ui.infoIcon = Utils.setSvgIcon(self._ui.infoIcon, Icons.SCHEDULED)
        self._ui.enableButton.clicked.connect(self.enableButtonClicked)
        self._enableButtonIconViewer = Utils.setIconViewer(self._ui.enableButton, Icons.TOGGLE_OFF)
        self.showEnableState()
        self._widgetListViewer = PartnerContentInFeedWidgetListViewer(self._ui.previewWidgetView, partnerContentSize=QtCore.QSize(320, 100), parent=self)
        self.showStats()
        self._ui.addScheduledDownloadButton.clicked.connect(self.addScheduledDownload)
        self._setupBackupMenu()
        Utils.setIconViewer(self._ui.addScheduledDownloadButton, Icons.PLUS)
        App.ScheduledDownloadManager.enabledChangedSignal.connect(self.showEnableState)
        App.ScheduledDownloadManager.createdSignal.connect(self.scheduledDownloadCreated)
        App.ScheduledDownloadManager.destroyedSignal.connect(self.scheduledDownloadDestroyed)
        App.ScheduledDownloadManager.downloaderCountChangedSignal.connect(self.downloaderCountChanged)
        self._widgetListViewer.setAutoReloadEnabled(False)
        for scheduledDownloadId in App.ScheduledDownloadManager.getScheduledDownloadKeys():
            self.scheduledDownloadCreated(scheduledDownloadId)
        self._widgetListViewer.setAutoReloadEnabled(True)

    def _setupThemeStyle(self) -> None:
        self._ui.stackedWidget.setStyleSheet(f"#stackedWidget {{background-color: {App.Instance.palette().color(QtGui.QPalette.ColorGroup.Normal, QtGui.QPalette.ColorRole.Base).name()};}}")

    def showEnableState(self) -> None:
        enabled = App.ScheduledDownloadManager.isEnabled()
        self._enableButtonIconViewer.setIcon(Icons.TOGGLE_ON if App.ScheduledDownloadManager.isEnabled() else Icons.TOGGLE_OFF)
        if not enabled:
            self._ui.enableButton.setEnabled(not App.ScheduledDownloadManager.isDownloaderRunning())

    def downloaderCountChanged(self) -> None:
        self.showEnableState()
        self.showStats()

    def enableButtonClicked(self) -> None:
        if App.ScheduledDownloadManager.isEnabled():
            if len(App.ScheduledDownloadManager.getScheduledDownloads()) != 0:
                if not Utils.ask("warning", "#This disables all scheduled downloads and disconnects from the channel.\nProceed?", parent=self):
                    return
                if App.ScheduledDownloadManager.isDownloaderRunning():
                    if not Utils.ask(*Messages.ASK.STOP_CANCEL_ALL_DOWNLOADS, parent=self):
                        return
        App.ScheduledDownloadManager.setEnabled(not App.ScheduledDownloadManager.isEnabled())

    def _setupBackupMenu(self) -> None:
        button = QtWidgets.QPushButton(T("#Schedule backup"), self._ui.controlArea)
        menu = QtWidgets.QMenu(button)
        menu.addAction(T("#Export schedules")).triggered.connect(self.exportSchedules)
        menu.addAction(T("#Import schedules")).triggered.connect(self.importSchedules)
        button.setMenu(menu)
        self._ui.controlAreaLayout.insertWidget(self._ui.controlAreaLayout.indexOf(self._ui.enableButton), button)

    def exportSchedules(self) -> None:
        path = Utils.askSaveAs("TwitchLink-schedules.json", ["json"], parent=self)
        if not path:
            return
        data = ScheduledDownloadBackup.dumps(App.ScheduledDownloadManager.getPresets()).encode("utf-8")
        file = QtCore.QSaveFile(path)
        if not file.open(QtCore.QIODevice.OpenModeFlag.WriteOnly) or file.write(data) != len(data) or not file.commit():
            Utils.info("error", "#Unable to save schedule backup", parent=self)

    def importSchedules(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, T("#Import schedules"), "", T("#{fileFormat} file (*.{fileFormat})", fileFormat="json")
        )
        if not path:
            return
        manager = App.ScheduledDownloadManager
        try:
            with open(path, encoding="utf-8-sig") as file:
                pending = ScheduledDownloadBackup.loads(file.read(), manager.getPresets(), ScheduledDownloadPreset)
        except (OSError, ValueError, RecursionError):
            Utils.info("error", "#Unable to load schedule backup", parent=self)
            return
        if not pending:
            Utils.info("information", "#No new schedules", parent=self)
            return
        prompt = T("#Import schedule backup", count=len(pending))
        if manager.isEnabled():
            prompt += "\n\n" + T("#Imported downloads may start immediately")
        if Utils.ask("warning", prompt, contentTranslate=False, parent=self):
            for preset in pending:
                manager.create(preset)

    def addScheduledDownload(self) -> None:
        scheduledDownloadSettings = Ui.ScheduledDownloadSettings(parent=self)
        scheduledDownloadSettings.scheduledDownloadUpdated.connect(App.ScheduledDownloadManager.create, QtCore.Qt.ConnectionType.QueuedConnection)
        scheduledDownloadSettings.exec()

    def scheduledDownloadCreated(self, scheduledDownloadId: uuid.UUID) -> None:
        previewWidget = Ui.ScheduledDownloadPreview(scheduledDownloadId, parent=None)
        self.previewWidgets[scheduledDownloadId] = previewWidget
        self._widgetListViewer.addWidget(previewWidget, resizeSignal=previewWidget.resizedSignal)
        self.showStats()

    def scheduledDownloadDestroyed(self, scheduledDownloadId: uuid.UUID) -> None:
        self._widgetListViewer.removeWidget(self.previewWidgets.pop(scheduledDownloadId))
        self.showStats()

    def showStats(self) -> None:
        scheduledDownloadsCount = len(App.ScheduledDownloadManager.getScheduledDownloads())
        self._ui.totalCount.setText(scheduledDownloadsCount)
        self._ui.downloadingCount.setText(len(App.ScheduledDownloadManager.getRunningScheduledDownloads()))
        self._ui.stackedWidget.setCurrentIndex(0 if scheduledDownloadsCount == 0 else 1)