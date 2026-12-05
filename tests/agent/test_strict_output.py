import pytest

from hostrun.desktop_services.strict_output import StrictOutput
from hostrun.desktop_services.term_review import ReviewRequired


def test_group_is_reviewed_before_any_release_and_versions_are_independent(tmp_path, monkeypatch):
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    (workspace / 'main.txt').write_text('original', encoding='utf8')
    requests = []

    def reviewer(kind, pieces):
        assert (workspace / 'main.txt').read_text(encoding='utf8') == 'original'
        assert not (workspace / 'settings.txt').exists()
        requests.append((kind, pieces))
        if any('conflicting' in piece['text'] for piece in pieces):
            raise ReviewRequired('Term 12 · conflicting')
        return {'digest':'approved'}

    turn = {'task_id':'test-task','workspace':str(workspace),'text':'Write main.txt and settings.txt'}
    output = StrictOutput(None, turn)
    monkeypatch.setattr(output, 'review', reviewer)
    with pytest.raises(ReviewRequired, match='Term 12'):
        output.release([{'target':'main.txt','text':'new contents'},
                        {'target':'settings.txt','text':'conflicting'}])
    assert not (workspace / 'settings.txt').exists()
    assert (workspace / 'main.txt').read_text(encoding='utf8') == 'original'
    assert list((workspace / '.horizon' / 'strict' / 'test-task').iterdir())
    result = output.release([{'target':'main.txt','text':'new contents'},
                             {'target':'settings.txt','text':'revised'}])
    assert result['status'] == 'released'
    assert len(requests) == 2 and requests[0] != requests[1]
    assert (workspace / 'main.txt').read_text(encoding='utf8') == 'new contents'
    assert (workspace / 'settings.txt').read_text(encoding='utf8') == 'revised'


def test_unexpected_file_change_after_review_blocks_the_whole_group(tmp_path, monkeypatch):
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    first, second = workspace/'alpha.txt', workspace/'beta.txt'
    first.write_text('alpha original',encoding='utf8')
    second.write_text('beta original',encoding='utf8')
    output = StrictOutput(None, {'task_id':'artifact','workspace':str(workspace),'text':'Write alpha.txt and beta.txt'})

    def changed_after_review(kind,pieces):
        second.write_text('external edit',encoding='utf8')
        return {'digest':'approved'}

    monkeypatch.setattr(output,'review',changed_after_review)
    with pytest.raises(ReviewRequired, match='文件已变更'):
        output.release([{'target':'alpha.txt','text':'approved alpha'},
                        {'target':'beta.txt','text':'approved beta'}])
    assert first.read_text(encoding='utf8') == 'alpha original'
    assert second.read_text(encoding='utf8') == 'external edit'


def test_strict_trace_leaves_progress_without_model_content():
    from hostrun.desktop_services.strict_output import public_trace
    assert public_trace({'type':'model_end','name':'provider','output':'unreviewed',
                         'input':'raw candidate','at':1}) == {
        'type':'model_end','name':'provider','at':1,
    }


def test_proposal_requires_reference_change_and_impact_review():
    context = [{'id':'known-entry'}]
    pieces = [{'name':'change','text':'updated statement'}]
    with pytest.raises(ReviewRequired, match='引用、变更和影响'):
        StrictOutput._validate_review('proposal',context,pieces,{'approved':True,'findings':[]})
    StrictOutput._validate_review('proposal',context,pieces,{'approved':True,'findings':[],
        'revision':{'references':'references checked','changes':'display reconfirmed','impact':'impact checked'}})
    with pytest.raises(ReviewRequired, match='known-entry.*updated statement'):
        StrictOutput._validate_review('proposal',context,pieces,{'approved':False,'findings':[
            {'item_id':'known-entry','quote':'updated statement','reason':'conflict'},
        ]})


def test_strict_cache_stages_file_backed_candidates_under_workspace_state(tmp_path):
    from cache.task_cache import TaskCache
    from pathlib import Path
    workspace = tmp_path/'workspace'
    workspace.mkdir()
    task = {'workspace':str(workspace),'task_id':'owner','cache_directory':'conversation','precision':'strict'}
    cache = TaskCache(tmp_path/'runtime',task=task)
    receipt = cache.put(b'pending bytes','text/plain')
    artifact = Path(receipt['file_path'])
    assert artifact.parent == workspace / '.horizon' / 'strict' / 'owner' / 'cache'
    assert artifact.read_bytes() == b'pending bytes'
    assert not (workspace/'.horizon-agent').exists()
    assert cache.read(receipt['cache_ref']) == (b'pending bytes','text/plain')
    assert cache.original_for_handoff(str(artifact))[0] == artifact


def test_safe_workspace_path_does_not_require_user_to_name_target(tmp_path, monkeypatch):
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    output = StrictOutput(None, {'task_id':'test','workspace':str(workspace),'text':'Write a report'})
    monkeypatch.setattr(output, 'review', lambda kind,pieces:{'digest':'approved'})
    assert output.release([{'target':'report.txt','text':'Approved'}])['status'] == 'released'
    with pytest.raises(ReviewRequired, match='工作区内'):
        output.release([{'target':'../unsafe.txt','text':'Never write outside'}])


def test_text_pdf_is_reviewable_but_opaque_binary_fails_closed():
    import pymupdf
    with pymupdf.open() as document:
        document.new_page().insert_text((25,25),'Verified PDF text')
        data = document.tobytes()
    assert StrictOutput._readable(data).strip() == 'Verified PDF text'
    with pytest.raises(ReviewRequired, match='二进制'):
        StrictOutput._readable(b'\x00\xffopaque')


def test_cancelled_durable_turn_cannot_publish_approved_files(tmp_path, monkeypatch):
    from threading import Event
    from types import SimpleNamespace
    from hostrun.agent_service import AgentService

    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    service = AgentService(tmp_path/'runtime',token='test')
    turn = service.begin_turn(dict(schema_version=1,operation_id='begin',draft=True,expected_version=1,
                                   workspace=str(workspace),precision='strict',text='Write a file'),token='test')
    worker = SimpleNamespace(service=service,service_token='test',cancelled=Event())
    output = StrictOutput(worker,turn)

    def cancel_during_review(kind,pieces):
        service.transition_turn(dict(schema_version=1,operation_id='cancel',turn_id=turn['turn_id'],
                                     expected_version=turn['version'],action='cancel'),token='test')
        return {'digest':'approved'}

    monkeypatch.setattr(output,'review',cancel_during_review)
    with pytest.raises(ReviewRequired,match='停止'):
        output.release([{'target':'protected.txt','text':'reviewed content'}])
    assert not (workspace/'protected.txt').exists()


def test_group_publish_serializes_durable_cancel_with_no_partial_commit(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from types import SimpleNamespace
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services import strict_output

    workspace = tmp_path/'workspace'
    workspace.mkdir()
    service = AgentService(tmp_path/'runtime',token='test')
    turn = service.begin_turn(dict(schema_version=1,operation_id='begin',draft=True,expected_version=1,
                                   workspace=str(workspace),precision='strict',text='Write two files'),token='test')
    output = StrictOutput(SimpleNamespace(service=service,service_token='test',cancelled=Event()),turn)
    monkeypatch.setattr(output,'review',lambda kind,pieces:{'digest':'approved'})
    first_written, cancel_started, allow_second = Event(), Event(), Event()
    write = strict_output.write_reviewed

    def wait_after_first(path,snapshot,data):
        write(path,snapshot,data)
        if path == workspace/'one.txt':
            first_written.set()
            assert allow_second.wait(3)

    def cancel():
        cancel_started.set()
        return service.transition_turn(dict(schema_version=1,operation_id='cancel',turn_id=turn['turn_id'],
            expected_version=turn['version'],action='cancel'),token='test')

    monkeypatch.setattr(strict_output,'write_reviewed',wait_after_first)
    files=[{'target':'one.txt','text':'first'},{'target':'two.txt','text':'second'}]
    with ThreadPoolExecutor(max_workers=2) as pool:
        release_future = pool.submit(output.release,files)
        assert first_written.wait(3)
        cancel_future = pool.submit(cancel)
        try:
            assert cancel_started.wait(3)
            assert service.read_turn(turn['turn_id'],token='test')['status']=='running'
        finally:
            allow_second.set()
        assert release_future.result(timeout=4)['status']=='released'
        assert cancel_future.result(timeout=4)['status']=='cancelled'
    assert (workspace/'two.txt').read_text(encoding='utf8') == 'second'


def test_cancellation_signal_during_group_publish_rolls_back_first_member(tmp_path, monkeypatch):
    from threading import Event
    from types import SimpleNamespace
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services import strict_output

    workspace = tmp_path/'workspace'
    workspace.mkdir()
    service = AgentService(tmp_path/'runtime',token='test')
    turn = service.begin_turn(dict(schema_version=1,operation_id='begin',draft=True,expected_version=1,
                                   workspace=str(workspace),precision='strict',text='Write two files'),token='test')
    cancelled = Event()
    output = StrictOutput(SimpleNamespace(service=service,service_token='test',cancelled=cancelled),turn)
    monkeypatch.setattr(output,'review',lambda kind,pieces:{'digest':'approved'})
    write = strict_output.write_reviewed

    def cancel_after_first(path,snapshot,data):
        write(path,snapshot,data)
        if path == workspace/'one.txt':
            cancelled.set()

    monkeypatch.setattr(strict_output,'write_reviewed',cancel_after_first)
    with pytest.raises(ReviewRequired,match='停止'):
        output.release([{'target':'one.txt','text':'first'},{'target':'two.txt','text':'second'}])
    assert not (workspace/'one.txt').exists()
    assert not (workspace/'two.txt').exists()
