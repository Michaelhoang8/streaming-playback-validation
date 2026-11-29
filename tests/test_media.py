import tempfile
import unittest
from pathlib import Path

from playbacklab.media import (
    MediaError,
    attributes,
    local_path,
    master,
    peak_bandwidth,
    playlist,
)


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.path = self.root / "index.m3u8"

    def tearDown(self):
        self.directory.cleanup()

    def write_playlist(self, duration="2", target="2", end=True):
        self.path.write_text(
            f"#EXTM3U\n#EXT-X-TARGETDURATION:{target}\n#EXT-X-PLAYLIST-TYPE:VOD\n"
            f"#EXTINF:{duration},\nsegment_000.ts\n" + ("#EXT-X-ENDLIST\n" if end else ""),
            encoding="utf-8",
        )

    def test_valid_local_reference(self):
        self.assertEqual(
            local_path(self.root, "240p/index.m3u8"), self.root / "240p" / "index.m3u8"
        )

    def test_unsafe_references_rejected(self):
        for uri in [
            "../secret",
            "/absolute.ts",
            "https://evil.invalid/video.ts",
            "a\\b.ts",
            "%2e%2e/file",
            "a.ts?key=1",
            "a.ts#anchor",
            "a//b.ts",
            "./a.ts",
            "a\x00.ts",
        ]:
            with self.subTest(uri=uri), self.assertRaises(MediaError):
                local_path(self.root, uri)

    def test_quoted_codec_attribute(self):
        self.assertEqual(
            attributes('CODECS="avc1.64001f,mp4a.40.2",BANDWIDTH=1000')["CODECS"],
            "avc1.64001f,mp4a.40.2",
        )

    def test_duplicate_attributes_rejected(self):
        with self.assertRaises(MediaError):
            attributes("BANDWIDTH=100,BANDWIDTH=200")

    def test_garbage_attributes_rejected(self):
        with self.assertRaises(MediaError):
            attributes("garbage,BANDWIDTH=100")

    def test_finalized_playlist(self):
        self.write_playlist()
        self.assertEqual(
            playlist(self.path)["segments"], [{"uri": "segment_000.ts", "duration": 2}]
        )

    def test_nonfinite_or_nonpositive_duration(self):
        for duration in ["nan", "inf", "-1", "0"]:
            with self.subTest(duration=duration):
                self.write_playlist(duration=duration)
                with self.assertRaises(MediaError):
                    playlist(self.path)

    def test_target_duration_rounding_boundary(self):
        self.write_playlist(duration="2.499")
        playlist(self.path)
        self.write_playlist(duration="2.5")
        with self.assertRaises(MediaError):
            playlist(self.path)

    def test_unfinished_vod_rejected(self):
        self.write_playlist(end=False)
        with self.assertRaises(MediaError):
            playlist(self.path)

    def test_missing_segment_uri_rejected(self):
        self.write_playlist()
        self.path.write_text(self.path.read_text().replace("segment_000.ts\n", ""))
        with self.assertRaises(MediaError):
            playlist(self.path)

    def test_repeated_master_uri_rejected(self):
        self.path.write_text(
            "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=100\nindex.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=200\nindex.m3u8\n"
        )
        with self.assertRaises(MediaError):
            master(self.path)

    def test_peak_uses_eligible_contiguous_windows(self):
        items = [
            {"duration": 0.5, "bytes": 1000},
            {"duration": 0.5, "bytes": 2000},
            {"duration": 2, "bytes": 1000},
        ]
        # A .5-second segment alone is below .5 * TARGETDURATION (2s).
        self.assertEqual(peak_bandwidth(items, 2), 24000)


if __name__ == "__main__":
    unittest.main()
