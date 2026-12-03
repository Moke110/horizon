from pathlib import Path

from hostrun.development_sample import prepare_sample
from hostrun.agent_service import AgentService
from hostrun.librarian import Librarian
from library.locations import LibraryLocations
from library.pedia.knowledge_cards import KnowledgeCardService
from library.writer_reference.writer_reference import list_codes
from automation.agent_scheduling import list_schedules


def test_preparing_sample_twice_preserves_ids_and_daily_library(tmp_path):
    project = tmp_path / "project"
    sample = project / "tmp" / "development-sample"
    home = sample / "runtime"
    prepare_sample(sample)
    locations = LibraryLocations(sample)
    owner = Librarian(KnowledgeCardService(home, token="test", locations=locations),
                      token="test", locations=locations)
    records = owner.list_sources(token="test")
    ids = {row["horizon_id"] for row in records}
    assert len(ids) == 4
    assert {r.get("source_kind", "local") for r in records} == {"local", "web", "text"}
    assert {"missing" if r.get("file_missing") else r["judgment"] for r in records} == {
        "missing", "trusted", "questionable", "retired"}
    assert len(owner.bulletin_links(token="test")) >= 5
    frontier, = owner.list_frontiers(token="test")
    assert owner.list_progress(frontier["frontier_id"], token="test")
    assert list_codes(home, locations=locations)
    service = AgentService(home, token="test")
    assert list_schedules(service, token="test")[0]["status"] == "paused"
    assert any(task["messages"] for task in service.list_tasks(token="test"))
    prepare_sample(sample)
    assert {r["horizon_id"] for r in owner.list_sources(token="test")} == ids
    assert not (project / "horizon-library").exists()

def test_workspace_upgrade_preserves_new_data_and_user_originals_on_retry(tmp_path):
    from hostrun.desktop_services.workspace_upgrade import upgrade, prepare_workspaces
    home = tmp_path / 'profile'
    service = AgentService(home, token='test')
    service.create_task(dict(schema_version=1, operation_id='old', title='Old'),token='test')
    source = tmp_path / 'my-source.txt'
    source.write_text('user data')
    from automation.agent_scheduling import command
    command(service, dict(schema_version=1, operation_id='old-plan', title='old plan', scope='test',
                          interval_seconds=60, next_at=160), token='test')
    from cache.task_cache import TaskCache
    receipt = TaskCache(home).put(b'old cached copy', 'text/plain', file_backed=True)
    locations = LibraryLocations(tmp_path)
    for kind in ('archive', 'pedia', 'writer-reference'):
        locations.current(kind)
    owner = Librarian(KnowledgeCardService(home, token='test', locations=locations), token='test', locations=locations)
    owner.request_document_file(source, {'operation_id':'retained','title':'User original','summary':'Keep'},
                                token='test',origin='gui')
    retained = owner.decide('retained','confirm',token='test',origin='gui')['results'][0]['source_id']
    upgrade(home)
    assert service.list_schedules(token='test') == []
    assert not Path(receipt['file_path']).exists()
    assert Path(owner.view_source(retained,token='test')['file_path']).read_text() == 'user data'
    assert service.list_tasks(token='test') == []
    prepare_workspaces(tmp_path, home)
    first = service.list_tasks(token='test')
    assert {Path(row['workspace']).name for row in first} == {'甲湾东岸', '甲湾西岸'}
    assert any(row.get('archived') for row in first)
    assert any('补充术语' in str(row['messages']) for row in first)
    assert len({(Path(row['workspace'])/'观测记录.txt').read_text(encoding='utf8') for row in first}) == 2
    upgrade(home)
    prepare_workspaces(tmp_path, home)
    assert service.list_tasks(token='test') == first
    assert source.read_text() == 'user data'
