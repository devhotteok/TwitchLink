import json
import unittest

from Download.ScheduledDownloadBackup import ScheduledDownloadBackup


class Preset:
    def __init__(self):
        self.channel = "example_1"
        self.directory = "/videos/直播"
        self.filenameTemplate = "[{date}] {channel_name} {title}"
        self.preferredQualityIndex = 1
        self.preferredFrameRateIndex = 0
        self.fileFormat = "ts"
        self.preferredResolutionOnly = False
        self.skipAds = True
        self.remux = False
        self.enabled = True

    def getQualityList(self):
        return ("best", "1080", "audio")

    def getFrameRateList(self):
        return ("high", "low")

    def getAvailableFormats(self):
        return ["aac", "mp3"] if self.preferredQualityIndex == 2 else ["ts", "mp4"]


class ScheduleBackupTest(unittest.TestCase):
    def test_round_trip_preserves_order_and_settings(self):
        video, audio = Preset(), Preset()
        audio.channel = "other"
        audio.preferredQualityIndex = 2
        audio.preferredFrameRateIndex = 1
        audio.fileFormat = "aac"
        audio.enabled = False
        audio.remux = True
        data = ScheduledDownloadBackup.dumps([video, audio])
        restored = ScheduledDownloadBackup.loads(data, [], Preset)
        self.assertEqual([vars(p) for p in restored], [vars(video), vars(audio)])

    def test_only_schedule_fields_are_exported(self):
        preset = Preset()
        preset.unrelated = "private"
        data = ScheduledDownloadBackup.dumps([preset])
        self.assertNotIn("private", data)
        self.assertEqual(set(json.loads(data)["schedules"][0]), set(vars(Preset())))

    def test_skip_duplicates_without_replacing_existing_presets(self):
        existing, other = Preset(), Preset()
        existing.channel = existing.channel.upper()
        existing.enabled = False
        other.channel = "new_channel"
        data = ScheduledDownloadBackup.dumps([Preset(), other, other])
        pending = ScheduledDownloadBackup.loads(data, [existing], Preset)
        self.assertEqual([p.channel for p in pending], ["new_channel"])
        self.assertFalse(existing.enabled)
        self.assertEqual(ScheduledDownloadBackup.loads(data, [existing] + pending, Preset), [])

    def test_independent_settings_for_new_channel_survive(self):
        first, second = Preset(), Preset()
        second.directory = "/another/folder"
        data = ScheduledDownloadBackup.dumps([first, second])
        self.assertEqual([p.directory for p in ScheduledDownloadBackup.loads(data, [], Preset)],
                         [first.directory, second.directory])

    def test_optional_category_filter_must_not_be_silently_dropped(self):
        class FilteredPreset(Preset):
            categoryFilter = ""

        preset = FilteredPreset()
        preset.categoryFilter = "Music"
        data = ScheduledDownloadBackup.dumps([preset])
        self.assertEqual(ScheduledDownloadBackup.loads(data, [], FilteredPreset)[0].categoryFilter, "Music")
        with self.assertRaises(ValueError):
            ScheduledDownloadBackup.loads(data, [], Preset)
        legacy = ScheduledDownloadBackup.dumps([Preset()])
        self.assertEqual(ScheduledDownloadBackup.loads(legacy, [], FilteredPreset)[0].categoryFilter, "")

    def test_validate_all_rows_even_if_channel_already_exists(self):
        for key, value in [("channel", "not a channel"), ("directory", ""), ("filenameTemplate", None),
                           ("preferredQualityIndex", -1), ("preferredQualityIndex", True),
                           ("preferredFrameRateIndex", 2), ("fileFormat", "mp3"), ("enabled", 1),
                           ("unknownField", False), ("directory", "bad\0directory"), ("directory", "\ud800")]:
            with self.subTest(key=key, value=value):
                data = json.loads(ScheduledDownloadBackup.dumps([Preset(), Preset()]))
                data["schedules"][1][key] = value
                with self.assertRaises(ValueError):
                    ScheduledDownloadBackup.loads(json.dumps(data), [Preset()], Preset)

    def test_reject_malformed_or_unsupported_files(self):
        for data in ['{', '[]', '{}', '{"version":2,"schedules":[]}',
                     '{"version":true,"schedules":[]}', '{"version":1,"schedules":[{}]}']:
            with self.subTest(data=data), self.assertRaises(ValueError):
                ScheduledDownloadBackup.loads(data, [], Preset)
