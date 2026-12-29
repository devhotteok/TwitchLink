from AppData.EncoderDecoder import Serializable

from PyQt6 import QtCore

import re


class Resolution(Serializable):
    SERIALIZABLE_INIT_MODEL = False
    SERIALIZABLE_STRICT_MODE = False
    VIDEO_CODECS = {"avc1": "H.264", "avc3": "H.264", "hev1": "HEVC", "hvc1": "HEVC", "av01": "AV1"}
    codecs = ""  # Older history entries don't have CODECS.

    RESOLUTION_TEXT = re.compile("(\d+)p(\d+(?:\.\d+)?)")

    def __init__(self, name: str, groupId: str, url: QtCore.QUrl, autoSelect: bool = True, default: bool = True, codecs: str = ""):
        self.name: str = name
        self.groupId: str = groupId
        self.url: QtCore.QUrl = url
        self.autoSelect: bool = autoSelect
        self.default: bool = default
        self.codecs = codecs
        self.quality: int | None = None
        self.frameRate: int | None = None
        self._parseResolution()

    def _parseResolution(self) -> None:
        self.quality = None
        self.frameRate = None
        for string in [self.groupId, self.name]:
            tag = re.search(self.RESOLUTION_TEXT, string)
            if tag != None:
                self.quality = int(tag.group(1))
                self.frameRate = None if tag.group(2) == None else round(float(tag.group(2)))
                if self.frameRate != None:
                    return

    def isSource(self) -> bool:
        return self.groupId == "chunked"

    def isAudioOnly(self) -> bool:
        return self.groupId == "audio_only"

    @property
    def videoCodec(self) -> str | None:
        if self.isAudioOnly():
            return None
        for codec in self.codecs.split(","):
            name = self.VIDEO_CODECS.get(codec.strip().split(".", 1)[0].lower())
            if name:
                return name
        return None

    @property
    def displayName(self) -> str:
        return self.name if self.quality == None or self.frameRate == None else f"{self.quality}p{self.frameRate}"

    def __lt__(self, other):
        return (self.isSource(), self.quality or 0, self.frameRate or 0) < (other.isSource(), other.quality or 0, other.frameRate or 0)

    def __le__(self, other):
        return (self.isSource(), self.quality or 0, self.frameRate or 0) <= (other.isSource(), other.quality or 0, other.frameRate or 0)

    def __gt__(self, other):
        return (self.isSource(), self.quality or 0, self.frameRate or 0) > (other.isSource(), other.quality or 0, other.frameRate or 0)

    def __ge__(self, other):
        return (self.isSource(), self.quality or 0, self.frameRate or 0) >= (other.isSource(), other.quality or 0, other.frameRate or 0)

    def __eq__(self, other):
        if isinstance(other, Resolution):
            return (self.isSource(), self.quality or 0, self.frameRate or 0) == (other.isSource(), other.quality or 0, other.frameRate or 0)
        else:
            return NotImplemented

    def __ne__(self, other):
        if isinstance(other, Resolution):
            return (self.isSource(), self.quality or 0, self.frameRate or 0) != (other.isSource(), other.quality or 0, other.frameRate or 0)
        else:
            return NotImplemented