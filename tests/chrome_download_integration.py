import __main__
import os
import shutil
import unittest
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
from unittest.mock import patch

from selenium import webdriver
from selenium.common.exceptions import SessionNotCreatedException
from selenium.webdriver.chrome.service import Service

from quick_fetch import constants
from quick_fetch.config import QuickFetchConfig
from quick_fetch.download import download
from quick_fetch.driver import create_driver
from quick_fetch.exit_handler import clean_exit


FIRST_CHUNK = b"x" * (128 * 1024)
LAST_CHUNK = b"complete"
DOWNLOAD_PAGE = b"""<!doctype html>
<title>QuickFetch download test</title>
<a id="timeout" href="/never.bin" onclick="return false">No download</a>
<a id="download" href="/download.bin"
   onclick="setTimeout(() => { location.href = this.href }, 750); return false">
   Download
</a>
"""


class DownloadHandler(BaseHTTPRequestHandler):
    def __init__(self, staging, partial_file_seen, *args):
        self.staging = staging
        self.partial_file_seen = partial_file_seen
        super().__init__(*args)

    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(DOWNLOAD_PAGE)
        elif self.path == "/download.bin":
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="download.bin"')
            self.send_header("Content-Length", str(len(FIRST_CHUNK) + len(LAST_CHUNK)))
            self.end_headers()
            self.wfile.write(FIRST_CHUNK)
            self.wfile.flush()

            # Keep the response incomplete until Chrome has started writing it.
            deadline = monotonic() + 8
            while monotonic() < deadline:
                if any(self.staging.glob("download-*/*.crdownload")):
                    self.partial_file_seen.set()
                    # Keep the partial file visible across a download poll.
                    sleep(0.5)
                    break
                sleep(0.05)

            self.wfile.write(LAST_CHUNK)
        else:
            self.send_error(404)

    def log_message(self, format, *args):
        pass


class ChromeDownloadIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.staging = TemporaryDirectory()
        self.addCleanup(self.staging.cleanup)
        self.output = TemporaryDirectory()
        self.addCleanup(self.output.cleanup)
        self.partial_file_seen = Event()
        handler = partial(DownloadHandler, Path(self.staging.name), self.partial_file_seen)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        server_thread = Thread(target=server.serve_forever)
        server_thread.start()
        self.addCleanup(server_thread.join)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/"

        with patch.object(constants, "CONFIG_FILE", Path(self.staging.name) / "config.ini"):
            self.config = QuickFetchConfig(create=False)

        self.chrome = webdriver.Chrome
        self.driver_path = shutil.which("chromedriver")
        self.chrome_binary = os.environ.get("CHROME_BINARY")

    def start_chrome(self, options):
        if self.chrome_binary:
            options.binary_location = self.chrome_binary
        driver = self.chrome(options=options, service=Service(self.driver_path))
        self.addCleanup(clean_exit, driver, None)
        return driver

    def test_managed_chrome(self):
        def launch(*, options):
            if "debuggerAddress" in options.experimental_options:
                raise SessionNotCreatedException("No existing Chrome in the managed test")
            return self.start_chrome(options)

        with patch.object(webdriver, "Chrome", side_effect=launch):
            driver = create_driver(self.staging.name, headless=True)
        self.check_download(driver)

    def test_attached_chrome(self):
        options = webdriver.ChromeOptions()
        options.add_argument("--headless=new")
        existing = self.start_chrome(options)
        existing.get(self.url)
        address = existing.capabilities["goog:chromeOptions"]["debuggerAddress"]

        def attach(*, options):
            self.assertIn("debuggerAddress", options.experimental_options)
            options.debugger_address = address
            return self.start_chrome(options)

        with patch.object(webdriver, "Chrome", side_effect=attach):
            driver = create_driver(self.staging.name, headless=True)
        self.assertEqual(driver.current_url, self.url)
        self.check_download(driver)
        process = driver.service.process
        clean_exit(driver, None)
        self.assertIsNotNone(process.poll())
        self.assertEqual(existing.current_url, self.url)

    def check_download(self, driver):
        driver.get(self.url)
        stale = Path(self.staging.name, "old.bin")
        stale.write_bytes(b"old")
        output = Path(self.output.name)
        with patch.multiple(
            __main__,
            create=True,
            CONFIG=self.config,
            DRIVER=driver,
            TEMP_DIR=self.staging,
            OUTPUT_TARGET=self.output.name,
            CHECK_AGAINST_STEMS=set(),
            USE_SOUND=False,
        ):
            self.config.set(constants.SECTION_GENERAL, constants.KEY_DOWNLOAD_TIMEOUT, "1")
            with self.assertLogs("rich", level="ERROR") as log:
                download('//a[@id="timeout"]')
            self.assertIn("Browser download timed out (1 s)", log.output[0])
            self.assertEqual(list(output.iterdir()), [])

            self.config.set(constants.SECTION_GENERAL, constants.KEY_DOWNLOAD_TIMEOUT, "15")
            download('//a[@id="download"]')

        self.assertTrue(self.partial_file_seen.is_set(), "Chrome never wrote a partial file")
        self.assertEqual(list(output.iterdir()), [output / "download.bin"])
        self.assertEqual((output / "download.bin").read_bytes(), FIRST_CHUNK + LAST_CHUNK)
        self.assertEqual(stale.read_bytes(), b"old")
