import __main__
import os
import unittest
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from selenium.common.exceptions import NoSuchElementException

from quick_fetch import __main__ as cli
from quick_fetch import constants, driver, fetch, hotkeys, page_navigator
from quick_fetch.config import DEFAULT_CONFIG
from quick_fetch.instructions import validate_instructions


def manual_profile(**config):
    return validate_instructions({"manual": {"demo": {"output": "out", **config}}})["manual"]["demo"]


class ManualTests(unittest.TestCase):
    def test_gate_polls_for_presence_and_skips_missing_elements(self):
        for available_at, elapsed in ((0, 0), (0.25, 0.3), (1, 0.5)):
            with self.subTest(available_at=available_at):
                clock = 0

                def find(*_args):
                    if clock < available_at:
                        raise NoSuchElementException()
                    return Mock()

                def sleep(seconds):
                    nonlocal clock
                    clock += seconds

                browser = Mock()
                browser.find_element.side_effect = find
                with patch.object(__main__, "DRIVER", browser, create=True), patch.object(
                    driver, "time", SimpleNamespace(monotonic=lambda: clock, sleep=sleep)
                ), patch.object(fetch, "click_on_page") as click:
                    self.assertTrue(fetch.run_actions({"gatekeeper": "//button"}))

                self.assertAlmostEqual(clock, elapsed)
                if available_at <= 0.5:
                    click.assert_called_once_with("//button")
                else:
                    click.assert_not_called()

    def test_pagination_images_resolve_from_project_and_must_exist(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(constants, "PROJECT_DIR", root):
                profile = manual_profile(page_next="next.png", page_prev="previous.png")
            self.assertEqual(profile.pagination, {
                "page_next": root / "next.png",
                "page_prev": root / "previous.png",
            })
            with self.assertRaisesRegex(ValueError, "page_next.*existing image"):
                profile.validate_paths()
            for image in profile.pagination.values():
                image.touch()
            profile.validate_paths()

    def test_pagination_compares_hostnames_and_uses_a_fresh_clipboard(self):
        for url, click in (
            ("https://EXAMPLE.test/results/2?sort=new", True),
            ("https://other.test/results/2", False),
            (None, False),
        ):
            with self.subTest(url=url), ExitStack() as stack:
                gui = stack.enter_context(patch.object(page_navigator, "pyautogui"))
                clipboard = stack.enter_context(patch.object(page_navigator, "pyperclip"))
                stack.enter_context(patch.object(page_navigator, "get_url_from_window",
                                                 return_value="https://example.test/results/1"))
                get_link = stack.enter_context(patch.object(page_navigator, "get_url_from_mouse",
                                                            return_value=url))
                stack.enter_context(patch.object(__main__, "USE_SOUND", False, create=True))
                button = gui.locateCenterOnScreen.return_value

                page_navigator.click_navigator(Path("next.png"))

                gui.locateCenterOnScreen.assert_called_once_with("next.png")
                gui.moveTo.assert_called_once_with(button)
                get_link.assert_called_once_with("link")
                self.assertEqual(clipboard.copy.call_args_list, [call(""), call("")])
                if click:
                    gui.click.assert_called_once_with(button)
                else:
                    gui.click.assert_not_called()

    def test_macro_dispatches_in_order_and_aborts_outer_group_on_navigation_failure(self):
        profile = manual_profile(direct={
            "macro": {"click": "//button", "move_to_url": "", "download": "image"},
            "close_tab": "",
        })
        action = Mock()
        action.move.return_value = True
        driver = Mock(_quickfetch_original_tab=None)
        with patch.object(__main__, "DRIVER", driver, create=True), patch.multiple(
            fetch, click_on_page=action.click, move_to_url=action.move,
            download=action.download, close_tab=action.close,
        ):
            self.assertTrue(fetch.run_actions(profile.actions["direct"]))
            self.assertEqual(action.mock_calls, [
                call.click("//button"), call.move(), call.download("image"), call.close(),
            ])
            action.reset_mock()
            action.move.return_value = False
            with self.assertLogs("rich", level="ERROR"):
                self.assertFalse(fetch.run_actions(profile.actions["direct"]))
            self.assertEqual(action.mock_calls, [call.click("//button"), call.move()])

    def test_macro_validation_checks_nested_actions_and_output_type(self):
        profile = manual_profile(indirect={"macro": {"append": ""}})
        self.assertEqual(profile.output_kind, "file")
        with self.assertRaisesRegex(ValueError, r"direct\.macro\.click"):
            manual_profile(direct={"macro": {"click": ""}})

    def test_only_supported_shortcuts_dispatch_after_driver_initialization(self):
        on_error_target = RuntimeError("callback failed")
        with TemporaryDirectory() as directory, ExitStack() as stack:
            profile = manual_profile(direct={"click": "//button"}, page_prev="previous.png")
            profile.output = Path(directory) / "out"
            driver = Mock(_quickfetch_attached=False)
            stack.enter_context(patch.object(cli, "CONFIG", Mock(get_section=Mock(return_value={
                constants.KEY_EXIT: "f4",
                constants.KEY_DOWNLOAD_DIRECT: "home",
                constants.KEY_DOWNLOAD_INDIRECT: "home",
                constants.KEY_NEXT_PAGE: "left",
                constants.KEY_PREVIOUS_PAGE: "left",
            })), create=True))
            stack.enter_context(patch("quick_fetch.driver.create_driver", return_value=driver))
            stack.enter_context(patch("quick_fetch.sound.setup_sound", return_value=False))
            stack.enter_context(patch.dict(os.environ, {"QUICK_FETCH_WINDOWS_LAUNCHER": "0"}))
            stack.enter_context(patch.object(hotkeys, "parse_hotkey_combinations", side_effect={
                "esc": (((1,),),), "f4": (((2,),),), "home": (((3,),),), "left": (((4,),),),
            }.__getitem__))
            escape = stack.enter_context(patch.object(hotkeys, "on_press_key"))
            unhook = stack.enter_context(patch.object(hotkeys, "unhook"))
            remove = stack.enter_context(patch.object(hotkeys, "remove_hotkey"))
            dispatch = stack.enter_context(patch.object(hotkeys, "run_actions"))
            navigate = stack.enter_context(patch.object(hotkeys, "click_navigator", side_effect=on_error_target))
            registered = {}
            dispatch.side_effect = lambda _actions: self.assertTrue(registered["home"]())

            def add_shortcut(shortcut, callback, **options):
                self.assertIs(cli.DRIVER, driver)
                self.assertTrue(profile.output.is_dir())
                self.assertEqual(options, {"suppress": True, "trigger_on_release": True})
                registered[shortcut] = callback
                if shortcut == "left":
                    registered["home"]()
                    callback()
                    dispatch.assert_not_called()
                    navigate.assert_not_called()
                return shortcut

            stack.enter_context(patch.object(hotkeys, "add_hotkey", side_effect=add_shortcut))
            with self.assertRaisesRegex(RuntimeError, "callback failed"):
                cli._run_profile("manual", profile, "INFO")

            self.assertEqual(list(registered), ["f4", "home", "left"])
            dispatch.assert_called_once_with(profile.actions["direct"])
            navigate.assert_called_once_with(profile.pagination["page_prev"])
            self.assertEqual(remove.call_args_list, [call("left"), call("home"), call("f4")])
            unhook.assert_called_once_with(escape.return_value)
            driver.quit.assert_called_once()

    def test_instruction_bindings_override_defaults_and_dispatch_the_same_action(self):
        direct = {"click": "//a"}
        indirect = {"click": "//b"}
        defaults = DEFAULT_CONFIG[constants.SECTION_HOTKEY]
        for instruction, expected, actions in (
            ({"indirect": indirect}, ["f4", "end"], [indirect]),
            (
                {"direct": direct, "indirect": indirect, "bindings": {"indirect": []}},
                ["f4", "home"], [direct],
            ),
            ({"direct": direct, "indirect": indirect}, ["f4", "home", "end"], [direct, indirect]),
            (
                {"direct": direct, "indirect": indirect, "bindings": {"direct": ["f6", " f7 "]}},
                ["f4", "f6", "f7", "end"], [direct, direct, indirect],
            ),
        ):
            with self.subTest(instruction=instruction), ExitStack() as stack:
                profile = manual_profile(**instruction)
                enqueue = Mock()
                keycodes = {
                    key: (((code,),),)
                    for code, key in enumerate(("esc", "f4", "home", "end", "f6", "f7"))
                }
                stack.enter_context(patch.object(hotkeys, "parse_hotkey_combinations",
                                                 side_effect=keycodes.__getitem__))
                stack.enter_context(patch.object(hotkeys, "on_press_key"))
                stack.enter_context(patch.object(hotkeys, "unhook"))
                remove = stack.enter_context(patch.object(hotkeys, "remove_hotkey"))
                add = stack.enter_context(patch.object(hotkeys, "add_hotkey",
                                                       side_effect=lambda key, *_args, **_kwargs: key))
                dispatch = stack.enter_context(patch.object(hotkeys, "run_actions"))
                with hotkeys.register_hotkeys(defaults, profile, enqueue):
                    self.assertEqual([entry.args[0] for entry in add.call_args_list], expected)
                    for entry in add.call_args_list[1:]:
                        entry.args[1]()
                    dispatch.assert_not_called()
                    for entry in enqueue.call_args_list:
                        entry.args[0]()
                    self.assertEqual(dispatch.call_args_list, [call(group) for group in actions])
                self.assertEqual(remove.call_args_list, [call(key) for key in reversed(expected)])
                if "indirect" in instruction:
                    self.assertEqual(profile.actions["indirect"], indirect)

    def test_instruction_bindings_require_shortcut_lists_for_action_groups(self):
        for bindings, message in (
            (None, "bindings must be an object"),
            ({"page_next": ["f6"]}, r"bindings\.page_next"),
            ({"direct": "f6"}, r"bindings\.direct.*list"),
            ({"direct": [42]}, r"bindings\.direct.*non-empty string"),
            ({"direct": [" "]}, r"bindings\.direct.*non-empty string"),
        ):
            with self.subTest(bindings=bindings), self.assertRaisesRegex(ValueError, message):
                manual_profile(direct={"click": "//a"}, bindings=bindings)

    def test_conflicting_shortcuts_fail_before_registering_hooks(self):
        profile = manual_profile(direct={"click": "//a"}, indirect={"click": "//b"})
        aliases = {
            "esc": (((1,),),), "escape": (((1,),),),
            "ctrl+a": (((29, 30), (30, 157)),), "right ctrl+a": (((30, 157),),),
        }
        for bindings, conflict in (
            ({constants.KEY_DOWNLOAD_DIRECT: "escape"}, "Esc"),
            ({
                constants.KEY_DOWNLOAD_DIRECT: "ctrl+a",
                constants.KEY_DOWNLOAD_INDIRECT: "right ctrl+a",
            }, constants.KEY_DOWNLOAD_DIRECT),
        ):
            with self.subTest(conflict=conflict), ExitStack() as stack:
                stack.enter_context(patch.object(hotkeys, "parse_hotkey_combinations",
                                                 side_effect=aliases.__getitem__))
                add = stack.enter_context(patch.object(hotkeys, "add_hotkey"))
                escape = stack.enter_context(patch.object(hotkeys, "on_press_key"))
                with self.assertRaisesRegex(ValueError, f"conflicts with {conflict}"):
                    with hotkeys.register_hotkeys(bindings, profile, Mock()):
                        self.fail("Conflicting shortcuts were registered")
                add.assert_not_called()
                escape.assert_not_called()

    def test_overlapping_instruction_shortcuts_fail_before_registering_hooks(self):
        profile = manual_profile(
            direct={"click": "//a"}, bindings={"direct": ["ctrl+a", "right ctrl+a, b"]},
        )
        keycodes = {
            "esc": (((1,),),),
            "ctrl+a": (((29, 30), (30, 157)),),
            "right ctrl+a, b": (((30, 157),), ((48,),)),
        }
        with ExitStack() as stack:
            stack.enter_context(patch.object(hotkeys, "parse_hotkey_combinations",
                                             side_effect=keycodes.__getitem__))
            add = stack.enter_context(patch.object(hotkeys, "add_hotkey"))
            escape = stack.enter_context(patch.object(hotkeys, "on_press_key"))
            with self.assertRaisesRegex(ValueError, r"bindings\.direct.*conflicts with bindings\.direct"):
                with hotkeys.register_hotkeys({}, profile, Mock()):
                    self.fail("Overlapping instruction shortcuts were registered")
            add.assert_not_called()
            escape.assert_not_called()

    def test_exit_bound_to_escape_uses_the_single_escape_hook(self):
        profile = manual_profile(direct={"click": "//a"})
        enqueue = Mock()
        with ExitStack() as stack:
            stack.enter_context(patch.object(hotkeys, "parse_hotkey_combinations", return_value=(((1,),),)))
            add = stack.enter_context(patch.object(hotkeys, "add_hotkey"))
            escape = stack.enter_context(patch.object(hotkeys, "on_press_key"))
            unhook = stack.enter_context(patch.object(hotkeys, "unhook"))
            with hotkeys.register_hotkeys({constants.KEY_EXIT: "escape"}, profile, enqueue):
                key, callback = escape.call_args.args
                self.assertEqual(key, "esc")
                callback(None)
            add.assert_not_called()
            enqueue.assert_called_once_with(None)
            unhook.assert_called_once_with(escape.return_value)

    def test_exit_skips_actions_waiting_in_the_queue(self):
        from quick_fetch.main import run

        queued_action = Mock()

        @contextmanager
        def register(_hotkeys, _profile, enqueue):
            enqueue(lambda: enqueue(None))
            enqueue(queued_action)
            yield

        profile = manual_profile(direct={"click": "//a"})
        with patch.object(hotkeys, "register_hotkeys", register):
            self.assertEqual(run("manual", profile, Mock()), 0)
        queued_action.assert_not_called()
