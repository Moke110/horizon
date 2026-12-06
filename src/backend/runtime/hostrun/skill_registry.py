"""Application-level registry shared by composer completion and Pi invocation."""
import re
from pathlib import Path

import yaml

from common import file_lock, read_json, write_json


NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
INVOCATION = re.compile(r"(?<!\S)/([a-z0-9]+(?:-[a-z0-9]+)*)(?!\S)")
HOST_COMMANDS = {"compact"}
MAX_SKILL_BYTES = 256 * 1024


class SkillRegistry:
    def __init__(self, home, code):
        self.record = Path(home) / "skills-registry.json"
        self.lock = self.record.with_suffix(".lock")
        self.bundled = Path(code) / "src" / "agent" / "skills"

        with file_lock(self.lock):
            record = read_json(self.record, {})
            if not record.get("root"):
                write_json(self.record, {**record, "root": str((Path.home() / ".agents").resolve())})

    def _configuration(self):
        record = read_json(self.record, {})
        return Path(record["root"]).resolve(), record.get("registered", [])

    def _load(self, folder):
        name = folder.name
        entry = folder / "SKILL.md"
        try:
            if not NAME.fullmatch(name) or entry.resolve() != entry or not entry.is_file():
                raise ValueError("invalid entry")
            with entry.open("rb") as source:
                data = source.read(MAX_SKILL_BYTES + 1)
            if len(data) > MAX_SKILL_BYTES:
                raise ValueError("entry too large")
            header, body = data.decode("utf-8-sig").split("\n", 1)
            metadata, instructions = re.split(r"^---\s*$", body, maxsplit=1, flags=re.M)
            declared = yaml.safe_load(metadata)
            if header.strip() != "---" or not instructions.strip() or not isinstance(declared, dict):
                raise ValueError("invalid front matter")
            description = declared.get("description")
            if declared.get("name") != name or not isinstance(description, str) or not description.strip():
                raise ValueError("invalid name or description")
        except (OSError, RuntimeError, ValueError, yaml.YAMLError) as error:
            raise ValueError(f"无法加载技能 /{name}，请检查 SKILL.md。") from error
        return {"name": name, "description": description.strip()}

    def _bundled(self):
        valid, invalid = {}, []
        for folder in sorted(self.bundled.iterdir()) if self.bundled.is_dir() else []:
            if not (folder / "SKILL.md").exists():
                continue
            try:
                valid[folder.name] = self._load(folder)
            except ValueError:
                invalid.append(folder.name)
        maintained = self._maintained_names()
        expected = {"horizon-run", *maintained}
        expected.update(f"write-horizon-{kind}" for kinds in maintained.values() for kind in kinds)
        invalid.extend(expected.difference(valid, invalid))
        for command, kinds in maintained.items():
            if command in valid and any(f"write-horizon-{kind}" not in valid for kind in kinds):
                valid.pop(command)
                invalid.append(command)
        return valid, sorted(invalid)

    @staticmethod
    def _maintained_names():
        from hostrun.desktop_services.knowledge_maintenance import MAINTENANCE_KINDS

        return MAINTENANCE_KINDS

    def _scan(self, root, *, bundled, invalid_bundled):
        found, conflicts, invalid = {}, [], []
        directory = root / "skills"
        if not directory.is_dir():
            return found, conflicts, invalid
        if directory.resolve() != directory:
            raise ValueError("技能目录中的 skills 必须是实际目录。")
        reserved = set(bundled) | set(invalid_bundled) | HOST_COMMANDS | self._maintained_names().keys()
        for folder in sorted(directory.iterdir()):
            if not (folder / "SKILL.md").is_file():
                continue
            if folder.name.casefold() in reserved:
                conflicts.append(folder.name)
                continue
            try:
                found[folder.name] = self._load(folder)
            except ValueError:
                invalid.append(folder.name)
        return found, conflicts, invalid

    def snapshot(self):
        root, registered = self._configuration()
        bundled, invalid_bundled = self._bundled()
        try:
            external, conflicts, invalid = self._scan(root, bundled=bundled, invalid_bundled=invalid_bundled)
            error = ""
        except (OSError, ValueError) as failure:
            external, conflicts, invalid = {}, [], []
            error = str(failure)
        return {"root": str(root),
                "registered": [*bundled.values(), *(external[name] for name in registered if name in external)],
                "available": [entry for name, entry in external.items() if name not in registered],
                "conflicts": conflicts,
                "unavailable": sorted(set(invalid_bundled + invalid) | (set(registered) - external.keys())),
                "error": error}

    def register(self, name):
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise ValueError("请选择有效的外部技能。")
        with file_lock(self.lock):
            root, registered = self._configuration()
            bundled, invalid_bundled = self._bundled()
            external, _, _ = self._scan(root, bundled=bundled, invalid_bundled=invalid_bundled)
            if name not in external:
                raise ValueError(f"无法登记技能 /{name}，请检查入口或名称冲突。")
            write_json(self.record, {"root": str(root), "registered": sorted({*registered, name})})

    def switch(self, directory):
        if not isinstance(directory, (str, Path)) or not Path(directory).is_absolute():
            raise ValueError("请选择技能根目录。")
        root = Path(directory).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("请选择技能根目录。")
        with file_lock(self.lock):
            previous, registered = self._configuration()
            bundled, invalid = self._bundled()
            if invalid:
                raise ValueError(f"内置技能无法加载：{', '.join(invalid)}。")
            self._scan(root, bundled=bundled, invalid_bundled=invalid)
            write_json(self.record, {"root": str(root), "registered": registered if root == previous else []})

    def invocations(self, text):
        names = list(dict.fromkeys(INVOCATION.findall(text)))
        if not names:
            return []
        root, external = self._configuration()
        bundled, invalid = self._bundled()
        entries = []
        for name in names:
            if name in invalid:
                raise ValueError(f"无法加载内置技能 /{name}，请检查其入口和所需写作技能。")
            if name in bundled:
                folder = self.bundled / name
            elif name in external and name not in self._maintained_names() and name not in HOST_COMMANDS:
                folder = root / "skills" / name
            else:
                continue
            self._load(folder)
            entries.append(folder / "SKILL.md")
        return entries


    def maintenance_paths(self, command):
        if command is None:
            return []
        kinds = self._maintained_names()[command]
        folders = [self.bundled / name for name in (command, *(f"write-horizon-{kind}" for kind in kinds))]
        for folder in folders:
            self._load(folder)
        return [folder / "SKILL.md" for folder in folders]
