import unittest

from AppData.EncoderDecoder import Decoder, Encoder
from Services.Playlist.MultivariantPlaylistReader import MultivariantPlaylistReader
from Services.Playlist.Resolution import Resolution


def readVariant(codecs, group="720p60"):
    playlist = (
        "#EXTM3U\n"
        f'#EXT-X-MEDIA:TYPE=VIDEO,GROUP-ID="{group}",NAME="720p60"\n'
        f'#EXT-X-STREAM-INF:BANDWIDTH=3000000,CODECS="{codecs}",VIDEO="{group}"\n'
        "stream.m3u8\n"
    )
    return MultivariantPlaylistReader.loads(playlist).resolutions[group]


class PlaylistCodecTests(unittest.TestCase):
    def test_video_component_in_mixed_codec_lists(self):
        for codecs, expected in [
            ("mp4a.40.2,avc1.4d401e", "H.264"),
            ("avc3.64002a,mp4a.40.2", "H.264"),
            ("hvc1.1.6.L186.B0,mp4a.40.2", "HEVC"),
            ("mp4a.40.2, hev1.1.6.L186.B0", "HEVC"),
            ("av01.0.08M.08,opus", "AV1"),
            ("AVC1.640028", "H.264"),
            ("mp4a.40.2", None),
            ("unknown", None),
            ("", None),
        ]:
            with self.subTest(codecs=codecs):
                resolution = readVariant(codecs)
                self.assertEqual(resolution.videoCodec, expected)
                self.assertEqual(resolution.displayName, "720p60")
                self.assertEqual(resolution.url.toString(), "stream.m3u8")

    def test_audio_only_does_not_show_a_video_codec(self):
        self.assertIsNone(readVariant("avc1.4d401e,mp4a.40.2", "audio_only").videoCodec)

    def test_saved_and_legacy_resolutions(self):
        resolution = readVariant("av01.0.08M.08")
        self.assertEqual(Decoder.decode(Encoder.encode(resolution)).videoCodec, "AV1")
        legacy = Resolution.__load__({"groupId": "chunked", "name": "Source"})
        self.assertIsNone(legacy.videoCodec)
