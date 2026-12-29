from ..File import FileDownloadManager

from Core.GlobalExceptions import Exceptions
from Services.Playlist.Segment import Segment

from PyQt6 import QtCore, QtNetwork


class IncompleteSegmentError(Exceptions.NetworkError):
    def __init__(self, reason: str):
        self.reasonCode = QtNetwork.QNetworkReply.NetworkError.ProtocolFailure
        self.reasonText = reason
        self.responseText = ""


class SegmentFileDownloader(FileDownloadManager.FileDownloader):
    def _validateDownload(self) -> Exceptions.NetworkError | Exceptions.FileSystemError | None:
        size = self.file.size()
        if size == 0:
            return IncompleteSegmentError("Empty media segment")

        # HLS can also carry fMP4, packed audio and other formats. Even the
        # temporary .ts extension is not evidence of an MPEG transport stream.
        packetSize = 188
        sampleSize = packetSize * 5
        remainder = size % packetSize
        if remainder == 0 or size < sampleSize:
            return None
        if not self.file.open(QtCore.QIODevice.OpenModeFlag.ReadOnly):
            return Exceptions.FileSystemError(self.file)
        try:
            prefix = self.file.read(sampleSize)
            if self.file.error() != QtCore.QFileDevice.FileError.NoError:
                return Exceptions.FileSystemError(self.file)
            if prefix[::packetSize] != b"\x47" * 5:
                return None
            # Only retry when the trailing bytes also start a TS packet.
            if not self.file.seek(size - remainder):
                return Exceptions.FileSystemError(self.file)
            if self.file.read(1) == b"\x47":
                return IncompleteSegmentError(f"Incomplete MPEG-TS packet at end of segment ({size} bytes)")
        finally:
            self.file.close()
        return None


class SegmentDownloader(SegmentFileDownloader):
    def __init__(self, networkAccessManager: QtNetwork.QNetworkAccessManager, segment: Segment, filePath: str, priority: int = 0, parent: QtCore.QObject | None = None):
        super().__init__(networkAccessManager, segment.url, filePath, priority=priority, parent=parent)
        self.segment = segment