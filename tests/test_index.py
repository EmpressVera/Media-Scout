import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from media_scout.index import MediaIndex


class ColorModel:
    kinds = frozenset({"image", "video"})
    video_frames = 16

    def embed_image(self, image):
        return np.array(image.getpixel((0, 0)), dtype=np.float32)

    def embed_video(self, frames):
        return self.embed_image(frames[0])


class IndexTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        workspace = Path(temporary.name)
        self.root = workspace / "media"
        self.root.mkdir()
        self.data = workspace / "data"
        self.index = MediaIndex(self.data, self.root, "test-color", "revision-1", 3)
        self.model = ColorModel()
        self.red = np.array([1, 0, 0])

    def save(self, path, color):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (60, 40), color).save(target)
        return target

    def refresh(self, cancelled=lambda: False):
        return self.index.refresh(self.model, lambda *args: None, cancelled)

    def test_refresh_ranks_and_updates_existing_files(self):
        first = self.save("subfolder/a.png", "red")
        second = self.save("b.png", "blue")
        self.assertEqual(self.refresh().indexed, 2)
        reopened = MediaIndex(self.data, self.root, "test-color", "revision-1", 3)
        self.assertEqual([match.path for match in reopened.search(self.red, "all")], [first, second])
        with patch.object(self.model, "embed_image", side_effect=AssertionError("unchanged file re-embedded")):
            self.assertEqual(self.refresh().unchanged, 2)
        first.unlink()
        self.save("b.png", "red")
        result = self.refresh()
        self.assertEqual((result.indexed, result.removed, self.index.count()), (1, 1, 1))
        self.assertAlmostEqual(self.index.search(self.red, "image")[0].score, 1.0)
        other_revision = MediaIndex(self.data, self.root, "test-color", "revision-2", 3)
        self.assertEqual(other_revision.count(), 0)

    def test_video_is_returned_once_at_best_matching_segment(self):
        self.save("a.png", "blue")
        movie = self.root / "b.mp4"
        movie.touch()
        frames = [(0, 30, [Image.new("RGB", (12, 12), "blue")]),
                  (30, 55, [Image.new("RGB", (12, 12), "red")])]
        with patch("media_scout.index.read_clips", return_value=iter(frames)):
            self.assertEqual(self.refresh().indexed, 2)
        matches = self.index.search(self.red, "video")
        self.assertEqual([(match.path, match.start, match.end) for match in matches], [(movie, 30, 55)])
        self.assertEqual(len(self.index.search(self.red, "all")), 2)

    def test_cancel_preserves_completed_files(self):
        self.save("a.png", "red")
        self.save("b.png", "blue")
        stop = False
        embed_image = self.model.embed_image

        def embed_and_stop(image):
            nonlocal stop
            stop = True
            return embed_image(image)

        self.model.embed_image = embed_and_stop
        result = self.refresh(lambda: stop)
        self.assertTrue(result.cancelled)
        self.assertEqual((result.indexed, self.index.count()), (1, 1))

    def test_corrupt_media_does_not_discard_other_results(self):
        good = self.save("valid.png", "red")
        (self.root / "broken.jpg").write_bytes(b"invalid image")
        result = self.refresh()
        self.assertEqual(result.indexed, 1)
        self.assertIn("broken.jpg", result.errors[0])
        self.assertEqual(self.index.search(self.red, "all")[0].path, good)
