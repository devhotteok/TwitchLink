from Search.Config import Config as SearchConfig

import json
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .ScheduledDownloadPreset import ScheduledDownloadPreset


class ScheduledDownloadBackup:
    """A data-only file containing the individual schedules, independent of app settings."""
    FIELDS = {
        "channel": str,
        "directory": str,
        "filenameTemplate": str,
        "preferredQualityIndex": int,
        "preferredFrameRateIndex": int,
        "fileFormat": str,
        "preferredResolutionOnly": bool,
        "skipAds": bool,
        "remux": bool,
        "enabled": bool,
    }

    @classmethod
    def dumps(cls, presets: list["ScheduledDownloadPreset"]) -> str:
        rows = []
        for preset in presets:
            row = {key: getattr(preset, key) for key in cls.FIELDS}
            if getattr(preset, "categoryFilter", ""):
                row["categoryFilter"] = preset.categoryFilter
            rows.append(row)
        return json.dumps({"version": 1, "schedules": rows}, ensure_ascii=False, indent=2)

    @classmethod
    def loads(cls, data: str, existing: list["ScheduledDownloadPreset"],
              presetType: type["ScheduledDownloadPreset"]) -> list["ScheduledDownloadPreset"]:
        backup = json.loads(data)
        if not isinstance(backup, dict) or type(backup.get("version")) is not int or backup["version"] != 1:
            raise ValueError("Unsupported schedule backup")
        if not isinstance(backup.get("schedules"), list):
            raise ValueError("Expected a list of schedules")

        # Validate the complete file before the caller adds anything to the manager.
        channels = {preset.channel.casefold() for preset in existing}
        seen = set()
        pending = []
        for row in backup["schedules"]:
            if not isinstance(row, dict):
                raise ValueError("Invalid schedule")
            preset = presetType()
            fields = cls.FIELDS
            # A filtered schedule must never silently become an unrestricted one.
            if "categoryFilter" in row and hasattr(preset, "categoryFilter"):
                fields = {**fields, "categoryFilter": str}
            if row.keys() != fields.keys():
                raise ValueError("Invalid schedule fields")
            for key, fieldType in fields.items():
                if type(row[key]) is not fieldType:
                    raise ValueError(f"Invalid type for {key}")
                if fieldType is str:
                    if not row[key].strip() or "\0" in row[key]:
                        raise ValueError(f"Invalid value for {key}")
                    row[key].encode("utf-8")  # Reject unpaired surrogates before passing text to Qt.
            if not re.fullmatch(SearchConfig.CHANNEL_ID_REGEX, row["channel"]):
                raise ValueError("Invalid channel")
            if not 0 <= row["preferredQualityIndex"] < len(preset.getQualityList()):
                raise ValueError("Invalid quality")
            if not 0 <= row["preferredFrameRateIndex"] < len(preset.getFrameRateList()):
                raise ValueError("Invalid frame rate")
            for key in fields:
                setattr(preset, key, row[key])
            if preset.fileFormat not in preset.getAvailableFormats():
                raise ValueError("Unsupported file format for this quality")

            # Preserve distinct presets for a new channel, but never overwrite an
            # existing channel or import the exact same schedule twice.
            signature = tuple(row[key] for key in fields)
            if preset.channel.casefold() not in channels and signature not in seen:
                pending.append(preset)
                seen.add(signature)
        return pending
