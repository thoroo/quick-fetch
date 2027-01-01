import __main__
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
from zipfile import ZipFile

from selenium.common.exceptions import ElementClickInterceptedException

from quick_fetch import constants
from quick_fetch import download as downloads
from quick_fetch.config import QuickFetchConfig


class BrowserDownloadTests(unittest.TestCase):
    def setUp(self):
        self.staging = TemporaryDirectory()
        self.addCleanup(self.staging.cleanup)
        self.output = TemporaryDirectory()
        self.addCleanup(self.output.cleanup)
        self.driver = Mock()
        self.driver.execute_cdp_cmd.side_effect = self.configure_download
        self.element = Mock()
        self.element.is_displayed.return_value = True
        self.element.is_enabled.return_value = True
        self.element.get_attribute.return_value = "https://example.test/expected.bin"
        self.driver.find_element.return_value = self.element
        example = Path("settings/config.ini.example")
        with patch.object(constants, "CONFIG_FILE", example):
            self.config = QuickFetchConfig()
        self.config.set(constants.SECTION_GENERAL, constants.KEY_DOWNLOAD_TIMEOUT, "1")
        patches = ExitStack()
        self.addCleanup(patches.close)
        patches.enter_context(patch.multiple(
            __main__,
            create=True,
            CONFIG=self.config,
            DRIVER=self.driver,
            TEMP_DIR=self.staging,
            OUTPUT_TARGET=self.output.name,
            CHECK_AGAINST_STEMS=set(),
            USE_SOUND=False,
        ))
        self.clock = 0
        self.on_poll = lambda: None
        patches.enter_context(patch.object(
            downloads, "time", SimpleNamespace(monotonic=lambda: self.clock, sleep=self.advance)
        ))

    def configure_download(self, command, options):
        self.assertEqual(command, "Browser.setDownloadBehavior")
        if options["behavior"] == "allow":
            self.action_directory = Path(options["downloadPath"])
            self.assertTrue(self.action_directory.is_absolute())

    def advance(self, seconds):
        self.clock += seconds
        self.on_poll()

    def test_timeout_must_be_a_positive_whole_number(self):
        for invalid in ("0", "-1", "abc", "1.5", "True", ""):
            with self.subTest(value=invalid):
                self.config.set(constants.SECTION_GENERAL, constants.KEY_DOWNLOAD_TIMEOUT, invalid)
                with self.assertRaisesRegex(ValueError, "Timeout must be a positive whole number"):
                    self.config.read_download_timeout()
        self.config.remove_option(constants.SECTION_GENERAL, constants.KEY_DOWNLOAD_TIMEOUT)
        with self.assertRaisesRegex(ValueError, "Timeout must be a positive whole number"):
            self.config.read_download_timeout()

    def test_invalid_timeout_is_reported_before_clicking(self):
        self.config.set(constants.SECTION_GENERAL, constants.KEY_DOWNLOAD_TIMEOUT, "0")
        with self.assertLogs("rich", level="ERROR") as log:
            downloads.download("//a")
        self.assertIn("Timeout must be a positive whole number", log.output[0])
        self.element.click.assert_not_called()
        self.driver.execute_cdp_cmd.assert_not_called()

    def test_direct_download_waits_for_delayed_start_and_partial_rename(self):
        old = Path(self.staging.name, "old.bin")
        old.write_bytes(b"old")
        final = Path(self.output.name, "actual.bin")

        def progress():
            self.assertFalse(final.exists())
            partial = self.action_directory / "actual.bin.crdownload"
            if self.clock == 0.5:
                partial.write_bytes(b"download")
            elif self.clock == 0.75:
                partial.rename(self.action_directory / "actual.bin")

        self.on_poll = progress
        downloads.download("//a")
        self.assertEqual(final.read_bytes(), b"download")
        self.assertEqual(old.read_bytes(), b"old")
        self.element.click.assert_called_once_with()
        self.driver.find_element.assert_called_once()
        self.driver.execute_cdp_cmd.assert_called_with(
            "Browser.setDownloadBehavior", {"behavior": "default"}
        )

    def test_no_download_times_out_and_next_action_ignores_old_file(self):
        with self.assertLogs("rich", level="ERROR") as log:
            downloads.download("//a")
        self.assertIn("Browser download timed out (1 s)", log.output[0])
        self.assertEqual(self.clock, 1)
        previous = self.action_directory
        (previous / "late.bin").write_bytes(b"late")
        self.element.click.side_effect = lambda: (
            self.action_directory / "next.bin"
        ).write_bytes(b"next")

        downloads.download("//a")

        self.assertNotEqual(self.action_directory, previous)
        self.assertEqual([path.name for path in Path(self.output.name).iterdir()], ["next.bin"])

    def test_click_failure_does_not_wait(self):
        self.element.click.side_effect = ElementClickInterceptedException("click blocked")
        with self.assertLogs("rich", level="ERROR") as log:
            downloads.download("//a")
        self.assertIn("click blocked", log.output[0])
        self.assertEqual(self.clock, 0)
        self.driver.execute_cdp_cmd.assert_called_with(
            "Browser.setDownloadBehavior", {"behavior": "default"}
        )

    def test_unzip_receives_the_tracked_archive(self):
        old = Path(self.staging.name, "old.zip")
        old.write_bytes(b"unrelated")

        def save_zip():
            with ZipFile(self.action_directory / "archive.zip", "w") as archive:
                archive.writestr("payload.txt", "download")

        self.element.click.side_effect = save_zip
        downloads.download({"method": "unzip", "xpath": "//button"})

        extracted = Path(self.output.name, "archive", "payload.txt")
        self.assertEqual(extracted.read_text(), "download")
        self.assertEqual(old.read_bytes(), b"unrelated")


if __name__ == "__main__":
    unittest.main()
