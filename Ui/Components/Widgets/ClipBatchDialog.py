from Core.Ui import *


class ClipBatchDialog(QtWidgets.QProgressDialog):
    def __init__(self, batch, parent: QtWidgets.QWidget):
        super().__init__(parent)
        self._batch = batch
        self.setWindowTitle(T("#Download all clips"))
        self.setCancelButtonText(T("cancel"))
        self.setAutoReset(False)
        self.setAutoClose(False)
        self.setRange(0, 0)
        self._showProgress(0, 0)
        self.canceled.connect(self._cancel)
        batch.progressChanged.connect(self._showProgress)
        batch.finished.connect(self._finish)

    def _showProgress(self, completed: int, skipped: int) -> None:
        self.setLabelText(T("#Downloaded {count} clips. Skipped {skipped}.", count=completed, skipped=skipped))

    def _finish(self) -> None:
        self._batch.progressChanged.disconnect(self._showProgress)
        self._batch.finished.disconnect(self._finish)
        if self._batch.failed:
            self.setLabelText(f"{T('#Batch stopped after an error.')}\n{self.labelText()}")
        self._batch = None
        self.setRange(0, 1)
        self.setValue(1)
        self.setCancelButtonText(T("close"))

    def _cancel(self) -> None:
        if self._batch is not None:
            self._batch.cancel()
        self.deleteLater()
