import pytest

from hostrun.skill_registry import SkillRegistry


def write_skill(root, directory, name=None):
    folder = root / "skills" / directory
    folder.mkdir(parents=True)
    file = folder / "SKILL.md"
    file.write_text(
        f"---\nname: {name or directory}\ndescription: A discovered workflow\n---\nExact skill content",
        encoding="utf-8",
    )
    return file


def test_registered_skill_is_shared_by_discovery_and_invocation(tmp_path, monkeypatch):
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path / "user")
    home, code = tmp_path / "app", tmp_path / "code"
    write_skill(code / "src" / "agent", "horizon-run")
    root = tmp_path / "user" / ".agents"
    external = write_skill(root, "field-note")
    write_skill(root, "horizon-run")
    registry = SkillRegistry(home, code)

    assert registry.snapshot()["root"] == str(root)
    assert registry.snapshot()["available"] == [{"name": "field-note", "description": "A discovered workflow"}]
    assert registry.snapshot()["conflicts"] == ["horizon-run"]
    assert registry.invocations("/field-note 参数") == []
    registry.register("field-note")
    reopened = SkillRegistry(home, code)
    assert reopened.invocations("/field-note 参数") == [external]
    assert any(row["name"] == "field-note" for row in reopened.snapshot()["registered"])
    external.unlink()
    with pytest.raises(ValueError, match="field-note"):
        reopened.invocations("/field-note 参数")


def test_switching_root_revalidates_bundled_and_requires_new_registration(tmp_path):
    home, code = tmp_path / "app", tmp_path / "code"
    builtin = write_skill(code / "src" / "agent", "horizon-run")
    for name in (*EXPECTED_MAINTENANCE, "write-horizon-term", "write-horizon-qna", "write-horizon-frontier"):
        write_skill(code / "src" / "agent", name)
    first, second = tmp_path / "first", tmp_path / "second"
    write_skill(first,"field-note")
    write_skill(second,"field-note")
    registry = SkillRegistry(home, code)
    registry.switch(first)
    registry.register("field-note")
    builtin.unlink()
    with pytest.raises(ValueError, match="horizon-run"):
        registry.switch(second)
    assert registry.snapshot()["root"] == str(first)
    builtin.write_text("---\nname: horizon-run\ndescription: Built-in\n---\nBundled",encoding="utf-8")
    registry.switch(second)
    assert registry.invocations("/field-note args") == []
    assert registry.snapshot()["available"][0]["name"] == "field-note"
    (code / "src" / "agent" / "skills" / "write-horizon-frontier" / "SKILL.md").unlink()
    with pytest.raises(ValueError, match="write-horizon-frontier"):
        registry.switch(first)
    assert registry.snapshot()["root"] == str(second)
    assert "update-frontier" in registry.snapshot()["unavailable"]
    with pytest.raises(ValueError, match="update-frontier"):
        registry.invocations("/update-frontier")

EXPECTED_MAINTENANCE = {
    "update-terms": ["term"],
    "init-terms": ["term"],
    "update-term": ["term"],
    "update-qna": ["qna"],
    "update-frontier": ["frontier"],
    "update-knowledge": ["term", "qna", "frontier"],
    "init-term": ["term"],
    "init-qna": ["qna"],
    "init-frontier": ["frontier"],
}


def test_bundled_maintenance_registration_loads_the_exact_writing_skills(tmp_path):
    from common import checkout_root

    home = tmp_path / "app"
    external = tmp_path / "chosen root"
    write_skill(external, "update-term")
    registry = SkillRegistry(home, checkout_root())
    registry.switch(external)
    reopened = SkillRegistry(home, checkout_root())
    records = reopened.snapshot()
    assert records["root"] == str(external)
    assert records["conflicts"] == ["update-term"]
    registered = {item["name"]: item["description"] for item in records["registered"]}
    for command, kinds in EXPECTED_MAINTENANCE.items():
        expected = [command, *("write-horizon-" + kind for kind in kinds)]
        assert command in registered
        assert "知识库维护" != registered[command]
        paths = reopened.maintenance_paths(command)
        assert [file.parent.name for file in paths] == expected
        assert all(file.name == "SKILL.md" and file.is_file() for file in paths)
        assert reopened.invocations(f"/{command} args") == [paths[0]]
    assert reopened.maintenance_paths(None) == []

def test_skill_root_is_persisted_at_first_open(tmp_path, monkeypatch):
    user = tmp_path / "first-user"
    monkeypatch.setattr("pathlib.Path.home", lambda: user)
    home, code = tmp_path / "app", tmp_path / "code"
    SkillRegistry(home, code)
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path / "other-user")
    assert SkillRegistry(home, code).snapshot()["root"] == str(user / ".agents")

def test_frontier_update_is_discovered_and_invoked_from_chat(tmp_path):
    from common import checkout_root

    registry = SkillRegistry(tmp_path, checkout_root())
    command = "get-frontier-update"
    assert command in {row["name"] for row in registry.snapshot()["registered"]}
    assert registry.invocations("/get-frontier-update Target") == [
        checkout_root() / "src" / "agent" / "skills" / command / "SKILL.md"
    ]
