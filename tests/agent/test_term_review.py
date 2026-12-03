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
