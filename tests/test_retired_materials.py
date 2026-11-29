def test_retired_material_actions_are_unavailable(tmp_path):
    import pytest
    from hostrun.agent_service import CommandError
    from hostrun.desktop_bridge import material_command
    from library.archive.library_materials import MaterialsService
    service = MaterialsService(tmp_path, token="fixture")
    for method in ("register_text", "archive_material", "delete_material", "deletion_impact", "collect_orphan_snapshots"):
        assert not hasattr(service, method)
    for action in ("materials_register", "materials_archive", "materials_archive_list",
                   "materials_delete", "materials_delete_impact", "materials_collect_orphans"):
        with pytest.raises(CommandError, match="Unknown materials action"):
            material_command(service, {"action": action}, token="fixture")

def test_retire_only_proven_pastes_and_their_generated_aliases(tmp_path):
    from legacy_materials import seed_pasted
    from hostrun.librarian import Librarian
    from library.archive.library_materials import MaterialsService
    from library.archive.retire_pasted import retire_pasted
    from library.pedia.knowledge_cards import KnowledgeCardService

    materials = MaterialsService(tmp_path, token="fixture")
    ids = {}
    for name in ("active", "archived", "unknown", "once-file", "cited"):
        record = seed_pasted(materials, dict(schema_version=1, operation_id=name, title=name,
                             source_label="legacy", text="shared snapshot"), token="fixture")
        ids[name] = record["material_id"]
    library = Librarian(KnowledgeCardService(tmp_path, token="fixture", materials=materials), token="fixture")
    assert len(library.list_sources(token="fixture")) == 5
    with materials._connect() as db:
        db.execute("UPDATE library_materials SET result=json_set(result,'$.archived',json('true')) WHERE material_id=?",
                   (ids["archived"],))
        db.execute("DELETE FROM library_material_operations WHERE operation_id='unknown'")
        db.execute("UPDATE library_material_references SET original_hash=? WHERE material_id=?", ("a"*64, ids["once-file"]))
    materials.register_reference(ids["cited"], "report:citation", record["snapshot"]["content_hash"], token="fixture")
    candidates = sorted([ids["active"], ids["archived"]])
    assert retire_pasted(tmp_path) == {"candidates": candidates, "removed": []}
    assert len(library.list_sources(token="fixture")) == 5
    assert retire_pasted(tmp_path, apply=True)["removed"] == candidates
    assert retire_pasted(tmp_path, apply=True) == {"candidates": [], "removed": []}
    assert {s["source_id"] for s in library.list_sources(token="fixture")} == {ids[k] for k in ("unknown","once-file","cited")}
    assert materials.resolve_reference(ids["cited"], "report:citation", token="fixture")["original_text"] == "shared snapshot"
