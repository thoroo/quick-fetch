import __main__
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from quick_fetch import download as downloads


class ImageDownloadTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name)
        self.destination = self.output / "image.jpg"
        self.url = "https://example.test/image.jpg"
        settings = patch.multiple(
            __main__,
            create=True,
            OUTPUT_TARGET=directory.name,
            CHECK_AGAINST_STEMS=set(),
            USE_SOUND=False,
        )
        settings.start()
        self.addCleanup(settings.stop)
        request = patch.object(downloads.requests, "get")
        self.get = request.start()
        self.addCleanup(request.stop)

    def test_interrupted_transfer_can_be_retried(self):
        response = self.get.return_value.__enter__.return_value
        visible_during_transfer = []

        def disconnected():
            yield b"partial"
            visible_during_transfer.append(self.destination.exists())
            raise OSError("connection dropped")

        response.raw = Mock()
        response.raw.read.side_effect = disconnected()
        with self.assertLogs("rich", level="ERROR") as log:
            self.assertFalse(downloads.download_image(self.url))

        self.assertIn("connection dropped", log.output[0])
        self.assertEqual(visible_during_transfer, [False])
        self.assertEqual(list(self.output.iterdir()), [])

        response.raw = BytesIO(b"complete image")
        self.assertTrue(downloads.download_image(self.url))
        self.assertEqual(self.destination.read_bytes(), b"complete image")
        self.assertEqual(list(self.output.iterdir()), [self.destination])

    def test_file_created_during_transfer_is_preserved(self):
        response = self.get.return_value.__enter__.return_value

        def competing_download():
            yield b"image"
            self.destination.write_bytes(b"other download")
            yield b""

        response.raw = Mock()
        response.raw.read.side_effect = competing_download()

        self.assertFalse(downloads.download_image(self.url))
        self.assertEqual(self.destination.read_bytes(), b"other download")
        self.assertEqual(list(self.output.iterdir()), [self.destination])
