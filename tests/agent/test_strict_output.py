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
    assert list((workspace/'tmp'/'test-task').iterdir())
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


def test_strict_cache_stages_file_backed_candidates_under_task_tmp(tmp_path):
    from cache.task_cache import TaskCache
    from pathlib import Path
    workspace = tmp_path/'workspace'
    workspace.mkdir()
    task = {'workspace':str(workspace),'task_id':'owner','cache_directory':'conversation','precision':'strict'}
    cache = TaskCache(tmp_path/'runtime',task=task)
    receipt = cache.put(b'pending bytes','text/plain')
    artifact = Path(receipt['file_path'])
    assert artifact.parent == workspace/'tmp'/'owner'/'cache'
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
