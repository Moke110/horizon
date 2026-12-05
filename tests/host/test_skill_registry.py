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
