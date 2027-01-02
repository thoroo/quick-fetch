import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from quick_fetch import __main__ as cli
from quick_fetch import constants
from quick_fetch.instructions import validate_instructions


PROJECT = Path(__file__).resolve().parents[1]


class StartupTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.settings = self.root / "settings"
        self.settings.mkdir()
        self.instructions = self.settings / "instructions.json5"
        self.config = self.settings / "config.ini"
        copyfile(PROJECT / "settings/config.ini.example", self.config.with_suffix(".ini.example"))

        settings = patch.multiple(
            constants, SETTINGS_DIR=self.settings, CONFIG_FILE=self.config,
            INSTRUCTIONS_FILE=self.instructions,
        )
        settings.start()
        self.addCleanup(settings.stop)

    def test_check_and_preview_use_templates_without_creating_files(self):
        copyfile(
            PROJECT / "settings/instructions.json5.example",
            self.instructions.with_suffix(".json5.example"),
        )
        with patch.dict(os.environ, {"USERPROFILE": str(self.root)}):
            with redirect_stdout(StringIO()) as output, patch.object(cli, "_run_profile") as run:
                self.assertEqual(cli.main(["--check-config"]), 0)
                self.assertEqual(cli.main(["--dry-run", "--mode", "manual", "--profile", "unsplash"]), 0)
        run.assert_not_called()
        self.assertIn("manual/unsplash", output.getvalue())
        self.assertIn(str(self.root / "Pictures" / "Unsplash"), output.getvalue())
        self.assertFalse(self.instructions.exists())
        self.assertFalse(self.config.exists())
        self.assertFalse((self.root / "Pictures").exists())

    def test_invalid_profiles_stop_before_execution(self):
        for instructions, message in (
            ("{}", "No profiles configured"),
            ("{manual: {}}", 'Mode "manual" must contain'),
            ("{manual: {demo: {output: 'out', direct: {download: {method: 'image'}}}}}", "xpath"),
            ("{automatic: {demo: {output: 'out', input_file: 'missing.txt',"
             " save_from_url: {xpath: '//img'}}}}", "existing file"),
        ):
            with self.subTest(message=message):
                self.instructions.write_text(instructions, encoding="utf-8")
                for args in (["--check-config"], ["--mode", "automatic", "--profile", "demo"]):
                    with self.assertLogs("rich", level="ERROR") as log, patch.object(cli, "_run_profile") as run:
                        self.assertNotEqual(cli.main(args), 0)
                    self.assertIn(message, log.output[0])
                    run.assert_not_called()

    def test_incompatible_output_paths_fail_validation(self):
        (self.root / "file").touch()
        (self.root / "folder").mkdir()
        for output, action, message in (
            ("file", {"download": "image"}, "output must be a directory"),
            ("folder", {"append": ""}, "output must be a file"),
            ("file/child", {"download": "image"}, "output parent must be a directory"),
        ):
            with self.subTest(output=output):
                profile = validate_instructions({
                    "manual": {"demo": {"output": output, "direct": action}}
                })["manual"]["demo"]
                with self.assertRaisesRegex(ValueError, message):
                    profile.validate_paths()

    def test_normal_startup_creates_directory_and_propagates_execution_error(self):
        copyfile(
            PROJECT / "settings/instructions.json5.example",
            self.instructions.with_suffix(".json5.example"),
        )
        output = self.root / "Pictures" / "Unsplash"
        browser = Mock(_quickfetch_attached=False)

        def create_driver(_directory, *, headless):
            self.assertTrue(output.is_dir())
            return browser

        modules = {
            "quick_fetch.driver": SimpleNamespace(create_driver=create_driver, start_debug_chrome=Mock()),
            "quick_fetch.main": SimpleNamespace(run=Mock(side_effect=RuntimeError("test execution failure"))),
            "quick_fetch.sound": SimpleNamespace(setup_sound=Mock(return_value=False)),
        }
        with patch.dict(os.environ, {"USERPROFILE": str(self.root), "QUICK_FETCH_WINDOWS_LAUNCHER": "0"}):
            with patch.dict(sys.modules, modules), self.assertLogs("rich", level="ERROR") as log:
                self.assertEqual(cli.main(["--mode", "manual", "--profile", "unsplash"]), 1)
        browser.quit.assert_called_once()
        self.assertIn("test execution failure", log.output[0])

    def test_append_creates_a_file_without_truncating_it_on_restart(self):
        profile = validate_instructions({
            "manual": {"demo": {"output": "queue/urls", "direct": {"append": ""}}}
        })["manual"]["demo"]
        profile.validate_paths()
        profile.prepare_output()
        self.assertTrue(profile.output.is_file())
        profile.output.write_text("https://example.test", encoding="utf-8")
        profile.prepare_output()
        self.assertEqual(profile.output.read_text(encoding="utf-8"), "https://example.test")

    def test_module_resolves_settings_from_a_different_working_directory(self):
        copytree(PROJECT / "quick_fetch", self.root / "quick_fetch", ignore=lambda _path, names: {
            name for name in names if name in {"__pycache__", "login.py"}
        })
        outsider = self.root / "another folder"
        outsider.mkdir()
        copyfile(
            PROJECT / "settings/instructions.json5.example",
            self.instructions.with_suffix(".json5.example"),
        )
        python_path = os.pathsep.join([str(self.root), *[str(Path(p).resolve()) for p in sys.path if p]])
        result = subprocess.run(
            [sys.executable, "-m", "quick_fetch", "--check-config"],
            cwd=outsider, env={**os.environ, "PYTHONPATH": python_path},
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Configuration valid", result.stdout)
        self.assertEqual(list(outsider.iterdir()), [])
