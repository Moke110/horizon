import pytest

from hostrun.desktop_services.term_review import review_article, ReviewRequired


def test_conflict_in_later_section_withholds_article():
    seen = []
    def check(request):
        seen.append(request)
        conflict = '潮位就是水深' in request['passage']
        return {'unknown': [], 'conflicts': ['潮位就是水深'] if conflict else [], 'uses': []}
    with pytest.raises(ReviewRequired, match='潮位就是水深'):
        review_article('正常段落\n\n潮位就是水深', [{'title':'潮位','content':'相对基准面的水位','aliases':[]}], check, lambda *args: None)
    assert seen

def test_every_passage_sees_every_term_block_and_unknown_is_checked_globally():
    terms = [{'title': name, 'content': 'x' * 3000} for name in ('潮位', '水平面')]
    paragraphs = ['a' * 2400 + '潮位。', 'b' * 2400 + '水平面。']
    checked = []
    def check(request):
        checked.append(request)
        unknown = [{'term':'水平面','quote':'水平面。'}] if '水平面。' in request['passage'] else []
        return {'unknown':unknown,'conflicts':[],'uses':[]}
    review_article('\n'.join(paragraphs), terms, check, lambda *args: None)
    passages = {r['passage'] for r in checked}
    assert len(passages) >= 2
    assert all({r['terms'][0]['title'] for r in checked if r['passage'] == passage} == {'潮位','水平面'} for passage in passages)


def test_missing_report_or_cross_section_conflict_holds_delivery():
    with pytest.raises(ReviewRequired, match='不完整'):
        review_article('文本', [], lambda request: {}, lambda *args: None)
    def check(request):
        if 'compare' in request:
            return {'consistent':False}
        return {'conflicts':[], 'unknown':[], 'uses':[{'term':'潮位','quote':q} for q in ('潮位上升','潮位下降')]}
    with pytest.raises(ReviewRequired, match='跨章节'):
        review_article('潮位上升。潮位下降。', [], check, lambda *args: None)


def test_local_definition_is_inserted_before_body_and_entire_article_is_reviewed_again():
    from hostrun.desktop_services.term_review import supplement_article
    calls = []
    def check(request):
        calls.append(request)
        unknown = [] if any(t['title']=='甲湾振荡' for t in request['terms']) else [
            {'term':'甲湾振荡','quote':'甲湾振荡再现。'}]
        return {'unknown':unknown,'conflicts':[],'uses':[]}
    original = '<html><body><p>甲湾振荡再现。</p></body></html>'
    terms = []
    updated = supplement_article(original, True, terms, check, lambda *args:None,
                                 lambda item:{'title':item['term'],'content':'一种往复变化。','source':'https://example.org/1'})
    assert updated.index('<body>') < updated.index('补充术语') < updated.index('<p>甲湾振荡再现。')
    assert '一种往复变化。' in calls[-1]['passage'] and '甲湾振荡再现。' in calls[-1]['passage']
    assert terms == []


def test_insufficient_evidence_returns_sentence_to_writer_then_reviews_new_text():
    from hostrun.desktop_services.term_review import supplement_article
    checked=[]
    def check(request):
        checked.append(request['passage'])
        return {'uses':[], 'conflicts':[], 'unknown':[{'term':'测试词','quote':'观测存在测试词。'}] if '测试词' in request['passage'] else []}
    rewrites=[]
    def rewrite(item):
        rewrites.append(item)
        return '观测资料已记录。'
    result=supplement_article('观测存在测试词。',False,[],check,lambda *args:None,lambda item:None,rewrite)
    assert rewrites == [{'term':'测试词','quote':'观测存在测试词。'}]
    assert checked[-1] == result == '观测资料已记录。'


def test_new_term_in_supplement_is_researched_before_release():
    from hostrun.desktop_services.term_review import supplement_article
    def check(request):
        names = {term['title'] for term in request['terms']}
        for term,quote in [('甲词','使用甲词。'), ('乙词','甲词：依赖乙词。')]:
            if term not in names and quote in request['passage']:
                return {'unknown':[{'term':term,'quote':quote}], 'conflicts':[], 'uses':[]}
        return {'unknown':[], 'conflicts':[], 'uses':[]}
    def research(item):
        return {'title':item['term'], 'content':'依赖乙词。' if item['term']=='甲词' else '一种变化。', 'source':'https://example.org'}
    article=supplement_article('使用甲词。',False,[],check,lambda *args:None,research)
    assert article.count('补充术语') == 1
    assert article.index('乙词：一种变化。') < article.index('使用甲词。')


def test_retry_keeps_review_identity_and_leaves_other_articles_pending():
    from hostrun.desktop_services.term_review import review_identity
    import json
    def draft(topic):
        return {'prompt':'write '+topic,'instances':[{'type':'article-selection','value':{'topic':topic}}],'requiredTypes':[]}
    children=[{'child_id':topic,'role':'char-executor','status':'failed','input_version':2,'input_text':json.dumps(draft(topic))} for topic in ('tides','winds')]
    todos=[{'review_id':row['child_id'],'status':'pending'} for row in children]
    revised={**draft('tides'),'prompt':'Rewrite the tides draft'}
    child={'child_id':'new','input_version':2}
    assert review_identity(child,revised,todos,children)=='tides'
    assert review_identity(child,draft('other'),todos,children)=='new'
    assert review_identity({**child,'input_version':3},revised,todos,children)=='new'

def test_strict_writer_receipt_withholds_draft_until_independent_review():
    from hostrun.desktop_services.term_review import writer_receipt
    child = {'role':'char-executor','status':'succeeded','child_id':'w1','input_text':'{"prompt":"write","finalWork":true}','result':'secret draft','instances':[]}
    receipt = writer_receipt(child, strict=True)
    assert receipt == {'child_id':'w1','status':'succeeded','term_review_required':True}
    assert child['result'] == 'secret draft'
    assert writer_receipt(child, strict=False) == child

def test_review_dispatch_returns_only_checked_version_of_current_writer(monkeypatch):
    from types import SimpleNamespace
    from hostrun.desktop_services import term_review
    child = {'child_id':'w1','role':'char-executor','status':'succeeded','input_version':3,
             'input_text':'{"prompt":"write","finalWork":true}','result':'unreviewed'}
    service = SimpleNamespace(list_turns=lambda task_id, token: [{'input_version':3}], list_children=lambda task_id, token: [child] if task_id == 'session' else [])
    worker = SimpleNamespace(service=service, task_id='session', service_token='test', input_version=3)
    monkeypatch.setattr(term_review, 'audit_submission', lambda worker, child, envelope, output, instances, draft_turn: ('reviewed revision', [{'reviewer_checks':2,'revised':True,'released_draft_ref':'cache:approved'}]))
    assert term_review.review_writer_receipt(worker, 'w1')['result'] == 'reviewed revision'
    approval = term_review.review_writer_receipt(worker, 'w1')
    assert approval['instances'] == [{'type':'article-review','value':{'draft_ref':'cache:approved',
                                    'issues':[], 'explained_terms':[], 'definition_conflicts':[]}}]
    assert approval['writer_child_id'] == 'w1'
    assert approval['term_review'] == {'decision':'approved','reviewer':'char-reviewer',
                                      'evidence':[{'reviewer_checks':2,'revised':True,'released_draft_ref':'cache:approved'}]}
    worker.input_version = 4
    assert term_review.review_writer_receipt(worker, 'w1')['result'] == 'reviewed revision'
    worker.task_id = 'other'
    with pytest.raises(ReviewRequired):
        term_review.review_writer_receipt(worker, 'w1')

def test_reviewer_runs_with_desktop_home_and_returns_quoted_finding(tmp_path, monkeypatch):
    import sys
    import threading
    from types import SimpleNamespace
    from hostrun import embedded_agent
    from hostrun.desktop_services.strict_delivery import review_batches
    from hostrun.desktop_services.term_review import _check

    script = """import json, os, sys
assert os.environ['HORIZON_HOME'] == sys.argv[1]
assert os.environ['HORIZON_RUNTIME'] == sys.argv[1]
assert os.environ['HORIZON_PYTHON'] == sys.executable
assert 'EXA_API_KEY' not in os.environ
finding = {'item_id': None, 'term': 'Alpha', 'quote': 'Alpha', 'reason': 'Defined here'}
print(json.dumps({'type':'final','text':json.dumps([False, {'findings':[finding]}])}))
"""
    monkeypatch.setenv('EXA_API_KEY', 'fixture')
    monkeypatch.setattr(embedded_agent, 'argv', lambda home, *a, **kw: [sys.executable, '-c', script, str(home)])
    worker = SimpleNamespace(home=tmp_path, resolved={'code': str(tmp_path)}, _child_lock=threading.Lock(),
                             _children=set(), cancelled=threading.Event(), _children_cancelled=threading.Event())
    finding, = review_batches(b'Alpha is a term.', [], [], lambda request: _check(worker, request), kinds=('term',))
    assert finding['quote'] == 'Alpha'
