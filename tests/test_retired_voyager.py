from pathlib import Path
import sqlite3

from hostrun.agent_service import AgentService
from library.pedia.knowledge_cards import KnowledgeCardService
from hostrun.librarian import Librarian
from automation.schedule_runtime import ScheduleRuntime


def test_library_and_scheduler_ignore_retired_private_storage(tmp_path):
    original = tmp_path / 'old-original.pdf'
    original.write_bytes(b'unchanged')
    with sqlite3.connect(tmp_path / 'horizon.sqlite3') as db:
        db.execute('CREATE TABLE voyager_requests(private_marker TEXT)')
        db.execute('INSERT INTO voyager_requests VALUES (?)', ('keep',))
    token = 'test'
    librarian = Librarian(KnowledgeCardService(tmp_path, token=token), token=token)
    assert librarian.list_sources(token=token) == []
    service = AgentService(tmp_path, token=token)
    ScheduleRuntime(service, token, {}, lambda: {}).step(now=100)
    with sqlite3.connect(tmp_path / 'horizon.sqlite3') as db:
        retired = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'voyager_%'").fetchall()
        assert retired == [('voyager_requests',)]
        assert db.execute('SELECT private_marker FROM voyager_requests').fetchone() == ('keep',)
    assert original.read_bytes() == b'unchanged'

def test_retirement_preserves_registered_document_term_and_links(tmp_path):
    token = 'test'
    owner = Librarian(KnowledgeCardService(tmp_path, token=token), token=token)
    html = b'<h1>Original</h1>'
    cached = owner.cache_source(html, 'text/html', token=token)
    owner.request_source('register', {'operation_id':'source','title':'Original','summary':'Summary',
                         'source_files':[cached['file_id']]}, token=token, origin='agent:test')
    source = owner.decide('source','confirm',token=token,origin='agent:test')['results'][0]
    term = KnowledgeCardService(tmp_path,token=token).create({'schema_version':1,'operation_id':'term','title':'Terminology',
                                 'content':'Stable definition'},token=token)
    draft = owner.stage_report('<p>Report</p>', token=token, origin='agent:test')
    existing = {'report_id':'r-' + 'a' * 32,'title':'Report','summary':'Summary',
                'sha256':draft['sha256'],'covered_docs':[source['source_id']]}
    owner.request_report('import', {'operation_id':'report','report':existing,'draft_id':draft['draft_id']},
                         token=token,origin='agent:test')
    report = owner.decide('report','confirm',token=token,origin='agent:test')['results'][0]
    with sqlite3.connect(tmp_path / 'horizon.sqlite3') as db:
        db.execute('CREATE TABLE voyager_materials(material_id TEXT, result TEXT)')
        db.execute("INSERT INTO voyager_materials VALUES ('private-only','invalid private payload')")
    reopened = Librarian(KnowledgeCardService(tmp_path,token=token),token=token)
    assert reopened.view(term['card_id'],token=token)['content'] == 'Stable definition'
    assert reopened.open_report(report['report_id'],token=token)['report']['covered_docs'] == [source['source_id']]
    assert Path(reopened.view_source(source['source_id'],token=token)['file_path']).read_bytes() == html
    assert [row['source_id'] for row in reopened.list_sources(token=token)] == [source['source_id']]
