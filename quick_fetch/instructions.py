import os
from dataclasses import dataclass, field
from pathlib import Path

from quick_fetch import constants as const


MANUAL_ACTION_GROUPS = ("direct", "indirect")


@dataclass
class Profile:
    actions: dict
    output: Path
    output_kind: str
    input_file: Path | None = None
    check_against_dir: Path | None = None
    pagination: dict[str, Path] = field(default_factory=dict)
    bindings: dict[str, list[str]] = field(default_factory=dict)

    def validate_paths(self):
        for key, image in self.pagination.items():
            if not image.is_file():
                raise ValueError(f"{key} must point to an existing image file: {image}")

        if self.input_file:
            if not self.input_file.is_file():
                raise ValueError(f"input_file must point to an existing file: {self.input_file}")
            try:
                with self.input_file.open(encoding="utf-8"):
                    pass
            except OSError as exc:
                raise ValueError(f"cannot read input_file {self.input_file}: {exc}") from exc

        if self.output_kind == "file or directory":
            self.output_kind = "file" if self.output.is_file() else "directory"
        if self.output.exists():
            if not (self.output.is_file() if self.output_kind == "file" else self.output.is_dir()):
                raise ValueError(f"output must be a {self.output_kind}: {self.output}")
        else:
            for parent in self.output.parents:
                if parent.exists():
                    if not parent.is_dir():
                        raise ValueError(f"output parent must be a directory: {parent}")
                    break
        if self.check_against_dir and self.check_against_dir.exists() and not self.check_against_dir.is_dir():
            raise ValueError(f"check_against_dir must be a directory: {self.check_against_dir}")

    def prepare_output(self):
        if self.output_kind == "file":
            self.output.parent.mkdir(parents=True, exist_ok=True)
            with self.output.open("a", encoding="utf-8"):
                pass
        else:
            self.output.mkdir(parents=True, exist_ok=True)


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{label} must be a non-empty string')
    return value


def _path(value, label):
    value = _text(value, label)
    if "%USERPROFILE%" in value:
        value = value.replace("%USERPROFILE%", os.environ.get("USERPROFILE") or str(Path.home()))
    path = Path(os.path.expandvars(value)).expanduser()
    return (const.PROJECT_DIR / path).absolute()


def _download_kind(value):
    if isinstance(value, str):
        if value == "image":
            return "directory"
        if value.startswith("/"):
            return "file or directory"
        raise ValueError('download must be "image", an XPath, or an object')
    if not isinstance(value, dict):
        raise ValueError('download must be "image", an XPath, or an object')

    if value.get("method") not in ("image", "unzip"):
        raise ValueError('download method must be "image" or "unzip"; use an XPath string for file downloads')
    _text(value.get("xpath"), "xpath")
    if value["method"] == "image":
        _text(value.get("attr", "src"), "attr")
        if "transform" in value:
            transform = value["transform"]
            if not isinstance(transform, dict):
                raise ValueError("transform must be an object")
            rules = transform.get("replace", [])
            if not isinstance(rules, list) or any(
                not isinstance(rule, list) or len(rule) != 2
                or not all(isinstance(item, str) for item in rule)
                for rule in rules
            ):
                raise ValueError("transform.replace must contain pairs of strings")
    if value.get("rename_file") and not isinstance(value["rename_file"], dict):
        raise ValueError("rename_file must be an object")
    return "directory"


def _validate_manual_actions(actions, group, output_kinds):
    if not isinstance(actions, dict) or not actions:
        raise ValueError(f"{group} must be a non-empty action object")
    for key, value in actions.items():
        label = f"{group}.{key}"
        if key.startswith("macro"):
            _validate_manual_actions(value, label, output_kinds)
            continue
        try:
            if key.startswith(("click", "gatekeeper")):
                _text(value, "XPath")
            elif key.startswith("url_from_mouse"):
                if value not in ("image", "link"):
                    raise ValueError('expected "image" or "link"')
            elif key.startswith("download"):
                output_kinds.add(_download_kind(value))
            elif key.startswith("append"):
                output_kinds.add("file")
            elif not key.startswith(("url_from_window", "move_to_url", "close_tab")):
                raise ValueError("unknown manual action")
        except ValueError as exc:
            raise ValueError(f"{label}: {exc}") from exc


def _manual_output_kind(config):
    groups = {name: config[name] for name in MANUAL_ACTION_GROUPS if name in config}
    output_kinds = set()
    for group, actions in groups.items():
        _validate_manual_actions(actions, group, output_kinds)
    if "file" in output_kinds and output_kinds - {"file"}:
        raise ValueError("append and download need separate profiles with separate output paths")
    if "file" in output_kinds:
        return "file"
    if "directory" in output_kinds:
        return "directory"
    return "file or directory"


def _manual_bindings(config):
    bindings = config.get("bindings", {})
    if not isinstance(bindings, dict):
        raise ValueError("bindings must be an object")

    validated = {}
    for group, shortcuts in bindings.items():
        if group not in MANUAL_ACTION_GROUPS:
            raise ValueError(f"bindings.{group}: expected direct or indirect")
        label = f"bindings.{group}"
        if not isinstance(shortcuts, list):
            raise ValueError(f"{label} must be a list of keyboard shortcuts")
        validated[group] = [_text(shortcut, label).strip() for shortcut in shortcuts]
    return validated


def find_automatic_action(instructions):
    return next(
        (value for key, value in instructions.items() if key.startswith("save_from_url")), None
    )


def _profile(mode, config, *, output_override=None):
    if not isinstance(config, dict):
        raise ValueError("profile must be an object")

    input_file = None
    pagination = {}
    bindings = {}
    if mode == "manual":
        pagination = {key: _path(config[key], key) for key in ("page_next", "page_prev") if key in config}
        if not pagination and not any(group in config for group in MANUAL_ACTION_GROUPS):
            raise ValueError('define a "direct" or "indirect" action group or a pagination image')
        output_kind = _manual_output_kind(config)
        bindings = _manual_bindings(config)
    else:
        output_kind = "directory"
        input_file = _path(config.get("input_file"), "input_file")
        action = find_automatic_action(config)
        if not isinstance(action, dict):
            raise ValueError("save_from_url must be an object with an XPath")
        _text(action.get("xpath"), "save_from_url.xpath")
        _text(action.get("attr", "src"), "save_from_url.attr")

    output = _path(config.get("output") if output_override is None else output_override, "output")
    check_dir = config.get("check_against_dir")
    check_dir = _path(check_dir, "check_against_dir") if check_dir else None
    return Profile(config, output, output_kind, input_file, check_dir, pagination, bindings)


def instruction_sections(data):
    if not isinstance(data, dict):
        raise ValueError("Top-level instructions must be an object")
    if not data:
        raise ValueError("No profiles configured. Add a profile under manual or automatic.")

    for mode, sections in data.items():
        if mode not in const.MODES:
            raise ValueError(f'Invalid mode "{mode}" (allowed: {", ".join(const.MODES)})')
        if not isinstance(sections, dict) or not sections:
            raise ValueError(f'Mode "{mode}" must contain at least one profile')
        for name, config in sections.items():
            yield mode, name, config


def validate_profile(mode, name, config, *, output_override=None):
    try:
        return _profile(mode, config, output_override=output_override)
    except (OSError, ValueError) as exc:
        raise ValueError(f"{mode}/{name}: {exc}") from exc


def validate_instructions(data):
    """Validate profile structure and resolve path strings without creating any files."""
    profiles = {}
    for mode, name, config in instruction_sections(data):
        profiles.setdefault(mode, {})[name] = validate_profile(mode, name, config)
    return profiles
