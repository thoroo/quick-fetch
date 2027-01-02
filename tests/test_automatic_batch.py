import __main__
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import requests

from quick_fetch import macro


class AutomaticBatchTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.queue = self.root / "urls.txt"
        self.output = self.root / "images"
        self.output.mkdir()
        self.driver = Mock()

        settings = patch.multiple(
            __main__,
            create=True,
            INPUT_TARGET=self.queue,
            DRIVER=self.driver,
            INSTRUCTIONS={"save_from_url": {"xpath": "//img"}},
            OUTPUT_TARGET=self.output,
            CHECK_AGAINST_STEMS=set(),
            USE_SOUND=False,
        )
        settings.start()
        self.addCleanup(settings.stop)

        session_factory = patch.object(macro, "Session")
        self.session_factory = session_factory.start()
        self.addCleanup(session_factory.stop)
        self.session_context = self.session_factory.return_value
        self.session = self.session_context.__enter__.return_value
        self.get = self.session.get
        self.get.return_value.__enter__.return_value.raw = BytesIO(b"complete image")

    def queue_pages(self, *names):
        urls = [f"https://example.test/pages/{name}" for name in names]
        self.queue.write_text("".join(f"{url}\n" for url in urls), encoding="utf-8")
        return urls

    @staticmethod
    def image(name):
        element = Mock()
        element.get_attribute.return_value = f"https://example.test/images/{name}.jpg"
        return [element]

    def test_batch_keeps_only_failed_urls_in_order_and_reports_outcomes(self):
        urls = self.queue_pages("saved", "missing", "present", "offline")
        (self.output / "present.jpg").write_bytes(b"existing image")
        missing = Mock()
        missing.get_attribute.return_value = None
        self.driver.find_elements.side_effect = [
            self.image("saved"), [missing], self.image("present"), self.image("offline"),
        ]
        self.get.side_effect = [self.get.return_value, requests.ConnectionError("offline")]

        with self.assertLogs("rich", level="INFO") as log:
            self.assertEqual(macro.run_macro(), 1)

        self.assertEqual(self.queue.read_text(encoding="utf-8").splitlines(), [urls[1], urls[3]])
        self.assertEqual((self.output / "saved.jpg").read_bytes(), b"complete image")
        self.assertEqual((self.output / "present.jpg").read_bytes(), b"existing image")
        self.assertEqual(self.get.call_count, 2)
        self.session_factory.assert_called_once_with()
        self.session_context.__exit__.assert_called_once_with(None, None, None)
        self.assertEqual(self.session.cookies.clear.call_count, 2)
        self.assertEqual(self.get.call_args.kwargs, {"stream": True, "timeout": 20})
        self.assertIn("saved: 1, already present: 1, failed: 2", "\n".join(log.output))
        self.assertIn("matched element has no image URL: 1", "\n".join(log.output))
        self.assertIn("image download failed: 1", "\n".join(log.output))

    def test_interruption_preserves_previous_checkpoint(self):
        urls = self.queue_pages("first", "second")
        self.driver.find_elements.side_effect = [self.image("first"), KeyboardInterrupt]

        with self.assertRaises(KeyboardInterrupt):
            macro.run_macro()

        self.assertEqual(self.queue.read_text(encoding="utf-8").splitlines(), [urls[1]])
        self.session_context.__exit__.assert_called_once()

    def test_failed_replace_leaves_readable_queue_and_retry_finds_saved_image(self):
        urls = self.queue_pages("first", "second")
        self.driver.find_elements.side_effect = [self.image("first")]

        with patch.object(Path, "replace", side_effect=PermissionError("queue busy")):
            with self.assertLogs("rich", level="ERROR") as log:
                self.assertEqual(macro.run_macro(), 1)

        self.assertIn("queue busy", log.output[0])
        self.assertEqual(self.queue.read_text(encoding="utf-8").splitlines(), urls)
        self.assertEqual(list(self.root.glob(".quick-fetch-queue-*")), [])
        self.driver.get.assert_called_once_with(urls[0])

        self.driver.find_elements.side_effect = [self.image("first"), self.image("second")]
        self.get.return_value.__enter__.return_value.raw = BytesIO(b"second image")
        with self.assertLogs("rich", level="INFO") as log:
            self.assertEqual(macro.run_macro(), 0)

        self.assertEqual(self.queue.read_text(encoding="utf-8"), "")
        self.assertIn("saved: 1, already present: 1, failed: 0", "\n".join(log.output))
        self.assertEqual(self.get.call_count, 2)

    def test_external_queue_edit_is_preserved(self):
        self.queue_pages("first")

        def edit_queue(*_args):
            self.queue_pages("new")
            return self.image("first")

        self.driver.find_elements.side_effect = edit_queue

        with self.assertLogs("rich", level="ERROR") as log:
            macro.run_macro()

        self.assertIn("input file changed", log.output[0])
        self.assertEqual(self.queue.read_text(encoding="utf-8"), "https://example.test/pages/new\n")
        self.assertEqual(list(self.root.glob(".quick-fetch-queue-*")), [])
