from pathlib import Path
import tempfile
import unittest

from AppData.EncoderDecoder import Decoder, Encoder
from Download.History.DownloadOptionHistory import ClipHistory, StreamHistory, VideoHistory
from Services.Twitch.GQL.TwitchGQLModels import Video


class DefaultFolderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_last_directory_does_not_replace_explicit_default(self):
        history = ClipHistory()
        history.setDefaultDirectory(str(self.root / "클립"))
        history.setDirectory(str(self.root / "once"))
        self.assertEqual(history.getUpdatedDirectory(), str(self.root / "클립"))
        history.setDefaultDirectory("")
        self.assertEqual(history.getUpdatedDirectory(), str(self.root / "once"))

    def test_highlight_falls_back_to_video_then_last_choice(self):
        history = VideoHistory()
        history.setDirectory(str(self.root / "last"))
        history.setDefaultDirectory(str(self.root / "videos"))
        history.setDefaultDirectory(str(self.root / "highlights"), "HIGHLIGHT")
        history = Decoder.decode(Encoder.encode(history))
        self.assertEqual(history.getUpdatedDirectory("HIGHLIGHT"), str(self.root / "highlights"))
        self.assertEqual(history.getUpdatedDirectory("ARCHIVE"), str(self.root / "videos"))
        history.setDefaultDirectory("", "HIGHLIGHT")
        self.assertEqual(history.getUpdatedDirectory("HIGHLIGHT"), str(self.root / "videos"))
        history.setDefaultDirectory("")
        self.assertEqual(history.getUpdatedDirectory("HIGHLIGHT"), str(self.root / "last"))

    def test_invalid_folder_falls_back(self):
        occupied = self.root / "not a folder"
        occupied.write_text("unchanged", encoding="utf-8")
        history = StreamHistory()
        history.setDirectory(str(self.root))
        history.setDefaultDirectory(str(occupied))
        self.assertEqual(history.getUpdatedDirectory(), str(self.root))
        self.assertEqual(occupied.read_text(encoding="utf-8"), "unchanged")

    def test_old_preferences_and_old_video_data(self):
        for cls in (StreamHistory, VideoHistory, ClipHistory):
            history = cls.__load__({"_directory": str(self.root)})
            self.assertEqual(history.getDefaultDirectory(), "")
            self.assertEqual(history.getUpdatedDirectory(), str(self.root))
        self.assertEqual(Video.__load__({"id": "1"}).broadcastType, "")
        self.assertEqual(Video({"broadcastType": "HIGHLIGHT"}).broadcastType, "HIGHLIGHT")
