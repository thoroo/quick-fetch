import __main__
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from quick_fetch import url_handler


class UrlAppendTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "urls.txt"
        settings = patch.object(__main__, "OUTPUT_TARGET", self.path, create=True)
        settings.start()
        self.addCleanup(settings.stop)

    def append(self, text):
        with patch.object(url_handler.pyperclip, "paste", return_value=text):
            url_handler.append_url()

    def test_appends_in_order_and_skips_whitespace_and_duplicates(self):
        self.append("   ")
        self.assertFalse(self.path.exists())

        self.path.write_text("  https://example.test/a  ", encoding="utf-8")
        self.append("https://example.test/a")
        self.append("  https://example.test/b  ")
        self.append("https://example.test/b")
        self.append("https://example.test/c")
        self.assertEqual(
            self.path.read_text(encoding="utf-8"),
            "  https://example.test/a  \nhttps://example.test/b\nhttps://example.test/c",
        )

    def test_refreshes_after_edit_replacement_and_deletion(self):
        first = "https://example.test/a"
        second = "https://example.test/b"
        self.append(first)
        old_stat = self.path.stat()
        self.path.write_text(second, encoding="utf-8")
        os.utime(self.path, ns=(old_stat.st_atime_ns, old_stat.st_mtime_ns - 1_000_000_000))
        self.append(second)
        self.assertEqual(self.path.read_text(encoding="utf-8"), second)

        replacement = self.path.with_suffix(".tmp")
        replacement.write_text(first, encoding="utf-8")
        replacement.replace(self.path)
        self.append(first)
        self.assertEqual(self.path.read_text(encoding="utf-8"), first)

        self.path.unlink()
        self.append(first)
        self.assertEqual(self.path.read_text(encoding="utf-8"), first)

    def test_concurrent_appends_skip_duplicate_urls(self):
        url = "https://example.test/a"
        with patch.object(url_handler.pyperclip, "paste", return_value=url):
            with ThreadPoolExecutor(max_workers=4) as worker:
                tasks = [worker.submit(url_handler.append_url) for _ in range(12)]
                for task in tasks:
                    task.result()
        self.assertEqual(self.path.read_text(encoding="utf-8"), url)

    def test_keeps_separate_indexes_for_each_output_file(self):
        url = "https://example.test/a"
        self.append(url)
        other_path = self.path.with_name("other.txt")
        with patch.object(__main__, "OUTPUT_TARGET", other_path):
            self.append(url)
        self.append(url)
        self.assertEqual(self.path.read_text(encoding="utf-8"), url)
        self.assertEqual(other_path.read_text(encoding="utf-8"), url)

    def test_multiline_clipboard_entries_are_indexed_by_line(self):
        first = "https://example.test/a"
        second = "https://example.test/b"
        self.append(f"{first}\r\n{second}")
        self.append(second)
        self.assertEqual(self.path.read_text(encoding="utf-8").split(), [first, second])
