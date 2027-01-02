from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from urllib.parse import quote

import json5

from quick_fetch import constants as const
from quick_fetch.instructions import Profile, instruction_sections, validate_profile


@dataclass(frozen=True)
class CatalogEntry:
    source: Path
    mode: str
    name: str
    label: str
    group: str | None
    bundled: bool
    enabled: bool
    data: dict
    profile: Profile
    output_override: str | None

    @property
    def display_name(self):
        return f"{self.label} (default)" if self.bundled else self.label

    @property
    def setting_key(self):
        return _setting_key(self.source, self.mode, self.name)


def _setting_key(source, mode, name):
    parts = (*source.relative_to(const.CATALOG_DIR).parts, mode, name)
    return "/".join(quote(part, safe="") for part in parts)


def load_catalog(settings):
    entries = []
    for directory, bundled in ((const.CATALOG_DIR / "default", True), (const.CATALOG_DIR, False)):
        for source in sorted(directory.glob("*.json5")):
            if not source.is_file():
                continue
            try:
                with source.open(encoding="utf-8") as file:
                    data = json5.load(file)
                group = None
                if isinstance(data, dict) and "group" in data:
                    group = data.pop("group")
                    if not isinstance(group, str) or not group.strip():
                        raise ValueError("group must be a non-empty string")
                    group = group.strip()
                for mode, name, instruction in instruction_sections(data):
                    key = _setting_key(source, mode, name)
                    enabled = settings.getboolean(const.SECTION_ENABLED, key, fallback=True)
                    override = settings.get(const.SECTION_OUTPUTS, key, fallback=None) if bundled else None
                    profile = validate_profile(mode, name, instruction, output_override=override)
                    label = instruction.get("label", name)
                    if not isinstance(label, str) or not label.strip():
                        raise ValueError(f"{mode}/{name}: label must be a non-empty string")
                    entries.append(CatalogEntry(source, mode, name, label, group, bundled, enabled, instruction,
                                                profile, override))
            except (OSError, ValueError) as exc:
                raise ValueError(f"{source}: {exc}") from exc
    return entries


def copy_to_custom(entry, filename):
    filename = filename.strip()
    if filename.lower().endswith(".json5"):
        filename = filename[:-6]
    if (not filename or filename.endswith((".", " ")) or PureWindowsPath(filename).is_reserved()
            or any(char in '<>:"/\\|?*' or ord(char) < 32 for char in filename)):
        raise ValueError("Enter a valid filename without a directory path.")

    target = const.CATALOG_DIR / f"{filename}.json5"
    instruction = dict(entry.data)
    if entry.output_override is not None:
        instruction["output"] = entry.output_override
    data = {"group": entry.group} if entry.group else {}
    data[entry.mode] = {entry.name: instruction}
    contents = json5.dumps(data, indent=4) + "\n"
    file = target.open("x", encoding="utf-8")
    try:
        with file:
            file.write(contents)
    except OSError:
        target.unlink(missing_ok=True)
        raise
    return target
