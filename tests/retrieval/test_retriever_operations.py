import json
import hashlib
from pathlib import Path
import pytest

from hostrun.agent_service import CommandError
from information_sources.registry import configure_source, discover_sources


def test_only_executor_changes_source_selection(tmp_path):
    from information_sources.operations import role_request
    from information_sources.registry import toggle_source
    discover_sources(tmp_path)
    configure_source(tmp_path, 'brave', 'synthetic-secret-299')
    with pytest.raises(CommandError):
        role_request(tmp_path, 'char-executor', {'action':'test','source':'brave'})
    toggle_source(tmp_path, 'brave', True)
    for role in ('char-main','char-executor','char-reviewer'):
        with pytest.raises(CommandError):
            role_request(tmp_path, role, {'action':'trust','source':'brave','trusted':True})
    with pytest.raises(CommandError):
        role_request(tmp_path, 'char-main', {'action':'set_enabled','source':'brave','enabled':True})
    role_request(tmp_path, 'char-executor', {'action':'set_enabled','source':'brave','enabled':True})
    rows = role_request(tmp_path, 'char-main', {'action':'list'})['sources']
    assert next(row for row in rows if row['id']=='brave')['enabled']
    assert 'synthetic-secret-299' not in json.dumps(rows)
    assert role_request(tmp_path, 'char-executor', {'action':'list'})['sources'] == rows

def test_search_returns_mixed_cache_references_and_redacts_provider_failure(tmp_path, monkeypatch):
    from information_sources import source_http
    from information_sources.operations import role_request
    from information_sources.registry import toggle_source

    key = 'synthetic-secret-299'
    configure_source(tmp_path, 'brave', key)
    toggle_source(tmp_path, 'brave', True)

    def response(request, **kwargs):
        assert request.get_header('X-subscription-token') == key
        if 'absent' in request.full_url:
            return {'web': {'results': []}}
        if 'error' in request.full_url:
            raise RuntimeError(key)
        return {'web': {'results': [
            {'title': 'One ' + key, 'url':'https://example.com/one'},
            {'title': 'Two', 'url':'https://example.com/two'},
        ]}}
    monkeypatch.setattr(source_http, 'fetch_json', response)
    def download(url):
        if url.endswith('/two'):
            raise OSError(key)
        return b'%PDF-1.4 sample original', 'application/pdf'
    monkeypatch.setattr('information_sources.operations.fetch_original', download)
    result = role_request(tmp_path, 'char-executor', {'action':'search','source':'brave','queries':['found','absent','error']})
    rows = result['outcomes']
    assert [row['status'] for row in rows] == ['downloaded','download_failed','not_found','search_failed']
    from cache.task_cache import TaskCache
    assert TaskCache(tmp_path).read(rows[0]['cache_ref']) == (b'%PDF-1.4 sample original', 'application/pdf')
    assert Path(rows[0]['file_path']).read_bytes() == b'%PDF-1.4 sample original'
    assert rows[0]['sha256'] == hashlib.sha256(b'%PDF-1.4 sample original').hexdigest()
    assert rows[0]['title'] == 'One [redacted]'
    assert key not in json.dumps(result) and 'sample original' not in json.dumps(result)
    assert sum(key.encode() in p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()) == 1

def test_retriever_probe_leaves_source_selection_with_main_and_explorer(tmp_path, monkeypatch):
    from information_sources import source_http
    from information_sources.operations import role_request
    from information_sources.registry import list_sources, toggle_source

    configure_source(tmp_path, 'brave', 'synthetic-secret-299')
    toggle_source(tmp_path, 'brave', True)
    monkeypatch.setattr(source_http, 'fetch_json', lambda request, **kwargs: {'web': {'results': []}})
    assert role_request(tmp_path, 'char-executor', {'action':'test','source':'brave'}) == {'connected':True}
    assert next(row for row in list_sources(tmp_path) if row['id'] == 'brave')['enabled']

@pytest.mark.parametrize("encoded", [False, True])
def test_original_echoing_source_credential_is_never_cached(tmp_path, monkeypatch, encoded):
    from urllib.parse import quote
    from information_sources import source_http
    from information_sources.operations import role_request
    from information_sources.registry import toggle_source

    key = 'only/in+source-config'
    original = (quote(key, safe='') if encoded else key).encode()
    configure_source(tmp_path, 'brave', key)
    toggle_source(tmp_path, 'brave', True)
    monkeypatch.setattr(source_http, 'fetch_json', lambda request, **kwargs: {
        'web': {'results': [{'title':'Public record','url':'https://example.com/record'}]}})
    monkeypatch.setattr('information_sources.operations.fetch_original', lambda url: (original, 'text/html'))
    result = role_request(tmp_path, 'char-executor', {'action':'search','source':'brave','queries':['test']})
    assert result['outcomes'][0]['status'] == 'download_failed'
    assert sum(key.encode() in p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()) == 1


def test_reopened_legacy_selection_alone_controls_retriever_calls(tmp_path, monkeypatch):
    from information_sources import operations
    from information_sources.registry import toggle_source

    settings = tmp_path / 'retriever-settings.json'
    settings.write_text(json.dumps({'brave': {'enabled': True, 'trusted': False}}), encoding='utf-8')
    monkeypatch.setattr(operations, 'search_source', lambda *_: {'results': []})
    request = {'action': 'search', 'source': 'brave', 'queries': ['graph']}
    assert operations.role_request(tmp_path, 'char-executor', request)['outcomes'][0]['status'] == 'not_found'
    toggle_source(tmp_path, 'brave', False)
    with pytest.raises(CommandError) as error:
        operations.role_request(tmp_path, 'char-executor', request)
    assert error.value.code == 'disabled_source'

def test_workspace_cache_is_stable_and_isolated_between_same_title_sessions(tmp_path):
    from cache.task_cache import TaskCache
    workspace = tmp_path / 'bay'
    workspace.mkdir()
    profile = tmp_path / 'profile'
    first = TaskCache(profile, task={'workspace': str(workspace), 'cache_directory':'high-tide-01234567'})
    second = TaskCache(profile, task={'workspace': str(workspace), 'cache_directory':'high-tide-76543210'})
    ref = first.put(b'original', 'text/plain', file_backed=True)
    other = second.put(b'other', 'text/plain', file_backed=True)
    path = Path(ref['file_path'])
    assert path.is_relative_to(workspace / '.horizon-agent' / 'high-tide-01234567')
    assert first.original_for_handoff(str(path))[0] == path
    with pytest.raises(CommandError):
        second.read(ref['cache_ref'])
    first.clear()
    assert not path.exists()
    assert Path(other['file_path']).read_bytes() == b'other'
