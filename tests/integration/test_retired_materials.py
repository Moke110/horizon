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
    from tests.support.legacy_materials import seed_pasted
    from hostrun.domain_operations import _DesktopOperations
    from library.archive.library_materials import MaterialsService
    from library.archive.retire_pasted import retire_pasted
    from library.pedia.knowledge_cards import KnowledgeCardService

    materials = MaterialsService(tmp_path, token="fixture")
    ids = {}
    for name in ("active", "archived", "unknown", "once-file", "cited"):
        record = seed_pasted(materials, dict(schema_version=1, operation_id=name, title=name,
                             source_label="legacy", text="shared snapshot"), token="fixture")
        ids[name] = record["material_id"]
    library = _DesktopOperations(KnowledgeCardService(tmp_path, token="fixture", materials=materials), token="fixture")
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

def test_retirement_preserves_direct_frontier_progress_reference(tmp_path):
    from tests.support.legacy_materials import seed_pasted
    from hostrun.domain_operations import _DesktopOperations
    from library.archive.library_materials import MaterialsService
    from library.archive.retire_pasted import retire_pasted
    from library.pedia.knowledge_cards import KnowledgeCardService

    materials = MaterialsService(tmp_path, token="s")
    pasted = seed_pasted(materials, dict(schema_version=1, operation_id="paste", title="Cited",
                          source_label="historical", text="Evidence"), token="s")
    service = _DesktopOperations(KnowledgeCardService(tmp_path, token="s", materials=materials), token="s")
    identity = service.list_sources(token="s")[0]["source_id"]
    assert identity == pasted["material_id"]
    service.request_frontier("create", {"operation_id":"new", "question":"Research?", "description":"Investigate the open research question."}, token="s", origin="gui")
    frontier = service.decide("new", "confirm", token="s", origin="gui")["results"][0]["frontier_id"]
    service.request_progress("create", {"operation_id":"record", "frontier_id":frontier,
                             "content":"Finding", "source_ids":[identity]}, token="s", origin="gui")
    service.decide("record", "confirm", token="s", origin="gui")
    assert retire_pasted(tmp_path, apply=True)["removed"] == []
    assert service.open_source(identity, token="s")["original_text"] == "Evidence"
