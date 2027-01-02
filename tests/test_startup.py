import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import json5

from quick_fetch import __main__ as cli
from quick_fetch import constants
from quick_fetch.config import QuickFetchConfig
from quick_fetch.instructions import validate_instructions


PROJECT = Path(__file__).resolve().parents[1]


class StartupTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.catalog = self.root / "catalog"
        self.catalog.mkdir()
        self.instructions = self.catalog / "custom.json5"
        self.config = self.root / "config.ini"

        settings = patch.multiple(
            constants, PROJECT_DIR=self.root, CONFIG_FILE=self.config, CATALOG_DIR=self.catalog,
        )
        settings.start()
        self.addCleanup(settings.stop)

    def install_defaults(self):
        copytree(PROJECT / "catalog/default", self.catalog / "default")

    def test_check_and_preview_use_builtin_defaults_without_creating_files(self):
        self.install_defaults()
        with patch.dict(os.environ, {"USERPROFILE": str(self.root)}):
            with redirect_stdout(StringIO()) as output, patch.object(cli, "_run_profile") as run:
                self.assertEqual(cli.main(["--check-config"]), 0)
                self.assertEqual(cli.main(["--dry-run", "--mode", "manual", "--profile", "Unsplash (default)"]), 0)
        run.assert_not_called()
        self.assertIn("Checked 3 profile(s)", output.getvalue())
        self.assertIn("manual/Unsplash (default)", output.getvalue())
        self.assertIn(str(self.root / "Pictures" / "Unsplash"), output.getvalue())
        self.assertFalse(self.instructions.exists())
        self.assertFalse(self.config.exists())
        self.assertFalse((self.root / "Pictures").exists())

    def test_invalid_profiles_stop_before_execution(self):
        for instructions, message in (
            ("{}", "No profiles configured"),
            ("{manual: {}}", 'Mode "manual" must contain'),
            ("{group: '', manual: {}}", "group must be a non-empty string"),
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

    def test_grouped_instructions_are_selectable_without_submenus(self):
        self.instructions.write_text("""{
            group: 'First',
            manual: {
                first: {output: 'first', direct: {download: 'image'}},
                second: {label: 'First collection', output: 'second', direct: {download: 'image'}},
            },
            automatic: {
                batch: {output: 'batch', input_file: 'urls.txt', save_from_url: {xpath: '//img'}},
            },
        }""", encoding="utf-8")
        (self.root / "urls.txt").touch()

        with patch("builtins.input", side_effect=["2"]), redirect_stdout(StringIO()) as output:
            self.assertEqual(cli.main(["--dry-run", "--mode", "manual"]), 0)
        self.assertIn("1. first\n", output.getvalue())
        self.assertIn("2. First collection\n", output.getvalue())
        self.assertIn("Profile: manual/First collection", output.getvalue())
        self.assertNotIn("batch", output.getvalue())

        with patch("builtins.input", side_effect=["1", "3", "2", "1"]), redirect_stdout(StringIO()) as output:
            self.assertEqual(cli.main(["--dry-run"]), 0)
        self.assertIn("1. First / batch", output.getvalue())
        self.assertIn("Profile: automatic/batch", output.getvalue())

        with patch("builtins.input", side_effect=["3", "2", "2", "4", "4"]):
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(cli.main([]), 0)
        self.assertIn("3. First / batch [Automatic, enabled]\n", output.getvalue())

        with patch("builtins.input", side_effect=["1"]), redirect_stdout(StringIO()) as output:
            self.assertEqual(cli.main(["--dry-run", "--mode", "manual"]), 0)
        self.assertIn("Profile: manual/first", output.getvalue())
        self.assertNotIn("batch", output.getvalue())

        for name in ("batch", "First / batch"):
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(cli.main(["--dry-run", "--mode", "automatic", "--profile", name]), 0)
            self.assertIn("Profile: automatic/batch", output.getvalue())

    def test_manage_disables_bundled_instruction_across_restarts(self):
        self.install_defaults()
        with patch("builtins.input", side_effect=["2", "3", "1", "4", "3"]):
            with redirect_stdout(StringIO()) as output, patch.object(cli, "_run_profile") as run:
                self.assertEqual(cli.main([]), 0)
        run.assert_not_called()
        self.assertIn("3. Unsplash (default) [Manual, enabled]\n", output.getvalue())
        self.assertIn("3. Unsplash (default) [Manual, disabled]\n", output.getvalue())
        self.assertNotIn("Set destination", output.getvalue())

        with patch("builtins.input", side_effect=["1", "1"]), redirect_stdout(StringIO()) as output:
            self.assertEqual(cli.main(["--dry-run"]), 0)
        self.assertIn("Civitai (default)", output.getvalue())
        self.assertIn("Scrolller (default)", output.getvalue())
        self.assertNotIn("Unsplash", output.getvalue())

        source = self.catalog / "default/unsplash.json5"
        source.write_text(source.read_text(encoding="utf-8").replace("'Unsplash'", "'Renamed'"), encoding="utf-8")
        with self.assertLogs("rich", level="ERROR") as log:
            self.assertEqual(cli.main(["--dry-run", "--mode", "manual", "--profile", "Renamed (default)"]), 1)
        self.assertIn("No enabled profile", log.output[0])

    def test_manage_shows_only_mode_and_enabled_status_at_each_log_level(self):
        self.install_defaults()
        self.instructions.write_text(
            "{group: 'Example', manual: {demo: {output: 'out', direct: {download: 'image'}}}}",
            encoding="utf-8",
        )
        for level in ("INFO", "DEBUG"):
            with self.subTest(level=level):
                config = QuickFetchConfig(create=False)
                config.set(constants.SECTION_GENERAL, constants.KEY_LOG_LEVEL, level)
                with self.config.open("w", encoding="utf-8") as file:
                    config.write(file)
                with patch("builtins.input", side_effect=["2", "4", "2", "5", "3"]):
                    with redirect_stdout(StringIO()) as output:
                        self.assertEqual(cli.main([]), 0)
                self.assertIn("1. Civitai (default) [Manual, enabled]\n", output.getvalue())
                self.assertIn("4. Example / demo [Manual, enabled]\n", output.getvalue())

    def test_manage_copies_current_destination_and_preserves_bundled_instruction(self):
        self.install_defaults()
        bundled = self.catalog / "default/civitai.json5"
        original = bundled.read_bytes()
        self.instructions.write_text(
            "{manual: {existing: {output: 'existing', direct: {download: 'image'}}}}", encoding="utf-8"
        )
        existing = self.instructions.read_bytes()
        settings = QuickFetchConfig()
        settings.save_instruction_setting(
            constants.SECTION_OUTPUTS, "default/civitai.json5/manual/civitai", "%USERPROFILE%/bundled",
        )

        with patch("builtins.input", side_effect=[
            "2", "1", "2", "custom.json5", "civitai.json5", "6", "3",
        ]), redirect_stdout(StringIO()) as output:
            self.assertEqual(cli.main([]), 0)
        self.assertIn("filename is already in use", output.getvalue())

        custom = self.catalog / "civitai.json5"
        instruction = json5.loads(custom.read_text(encoding="utf-8"))
        self.assertEqual(instruction["manual"]["civitai"]["output"], "%USERPROFILE%/bundled")
        instruction["manual"]["civitai"]["output"] = "custom-destination"
        custom.write_text(json5.dumps(instruction), encoding="utf-8")
        self.assertEqual(bundled.read_bytes(), original)
        self.assertEqual(self.instructions.read_bytes(), existing)

        with patch.dict(os.environ, {"USERPROFILE": str(self.root)}):
            for name, folder in (("Civitai (default)", "bundled"), ("Civitai", "custom-destination")):
                with self.subTest(name=name), patch.object(cli, "_run_profile", return_value=0) as run:
                    self.assertEqual(cli.main(["--mode", "manual", "--profile", name]), 0)
                self.assertEqual(run.call_args.args[1].output, self.root / folder)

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
        self.install_defaults()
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
        self.assertTrue(self.config.is_file())
        config = QuickFetchConfig(create=False)
        self.assertEqual(config.read_download_timeout(), 120)
        self.assertEqual(config.read_hotkey(constants.KEY_DOWNLOAD_DIRECT), "home")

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
        self.install_defaults()
        python_path = os.pathsep.join([str(self.root), *[str(Path(p).resolve()) for p in sys.path if p]])
        result = subprocess.run(
            [sys.executable, "-m", "quick_fetch", "--check-config"],
            cwd=outsider, env={**os.environ, "PYTHONPATH": python_path},
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Configuration valid", result.stdout)
        self.assertEqual(list(outsider.iterdir()), [])
