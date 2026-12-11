"""Compare every passage of an immutable Writer submission to every full term block."""
import json
import re
import subprocess
import uuid
from contextvars import ContextVar

from hostrun.base import HostRunError


review_usage = ContextVar('review_usage', default=None)


class ReviewRequired(ValueError):
    def __init__(self, message, *, unknown=()):
        super().__init__(message)
        self.unknown = tuple(unknown)


class ReviewerFailure(ReviewRequired):
    def __init__(self, stage, reason, retryable):
        super().__init__(reason)
        self.details = {'call_id': str(uuid.uuid4()), 'stage': stage, 'reason': reason,
                        'retryable': retryable}


def _provider_receipt(raw):
    raw = raw if isinstance(raw, dict) else {}
    status, code = raw.get('status'), raw.get('code')
    result = {'scope': 'unknown'}
    if type(status) is int and 400 <= status <= 599:
        result['status'] = status
        if code in ('content_filter', 'content_policy_violation', 'invalid_api_key', 'insufficient_quota', 'insufficient_balance_error'):
            result['code'] = code
        if status in (401, 402, 403, 429) or code in ('invalid_api_key', 'insufficient_quota', 'insufficient_balance_error'):
            result['scope'] = 'global'
        elif status in (400, 422) and code in ('content_filter', 'content_policy_violation'):
            result['scope'] = 'request'
    return result


def _blocks(values, budget):
    block, size = [], 0
    for value in values:
        weight = len(json.dumps(value, ensure_ascii=False).encode())
        if weight > budget:
            raise ReviewRequired('单个术语或段落超过审核上下文预算，需要调整后重试')
        if block and size + weight > budget:
            yield block
            block, size = [], 0
        block.append(value)
        size += weight
    if block:
        yield block


def review_article(text, terms, check, progress):
    # Prefer paragraph and sentence boundaries. Limit long unbroken text too.
    sections = [s for s in re.split(r'(?<=[。！？.!?\n])', text) if s.strip()]
    passages = [''.join(group) for group in _blocks(
        (section[i:i+700] for section in sections for i in range(0, len(section), 700)), 3600)]
    if not passages:
        raise ReviewRequired('稿件无可读正文')
    blocks = list(_blocks(terms, 4200)) or [[]]
    names = {name.casefold() for term in terms for name in [term['title'], *term.get('aliases', [])]}
    unknown, usages = {}, {}
    completed, total = 0, len(passages) * len(blocks)
    for passage in passages:
        for block in blocks:
            result = check({'passage': passage, 'terms': block})
            if not isinstance(result, dict) or any(not isinstance(result.get(key), list)
                                                   for key in ('unknown', 'conflicts', 'uses')):
                raise ReviewRequired('审核结果不完整，请重试')
            for quote in result['conflicts']:
                if not isinstance(quote, str) or not quote.strip() or quote not in passage:
                    raise ReviewRequired('审核冲突缺少原句')
                raise ReviewRequired('术语释义冲突：' + quote)
            for key in ('unknown', 'uses'):
                for item in result[key]:
                    if not isinstance(item, dict):
                        raise ReviewRequired('术语审核结果缺少依据')
                    name, quote = item.get('term'), item.get('quote')
                    if not isinstance(name, str) or not name.strip() or not isinstance(quote, str) or not quote.strip() or quote not in passage:
                        raise ReviewRequired('术语审核结果缺少对应原句')
                    if key == 'unknown' and name.casefold() not in names:
                        unknown[name, quote] = item
                    if key == 'uses':
                        usages.setdefault(name.casefold(), set()).add(quote)
            completed += 1
            progress(completed, total)
    for term, quotes in usages.items():
        quotes = sorted(quotes)
        for i, first in enumerate(quotes):
            for second in quotes[i+1:]:
                result = check({'compare': term, 'quotes': [first, second]})
                if result != {'consistent': True}:
                    raise ReviewRequired('跨章节用法需要复核：' + first + ' / ' + second)
    if unknown:
        raise ReviewRequired('待核对未收录术语：' + '；'.join(q for _, q in unknown), unknown=unknown.values())


def _check(worker, request):
    for attempt in range(2):
        meter = review_usage.get()
        if meter is not None:
            meter['launches'] += 1
        try:
            return _review_response(worker, request)
        except (OSError, HostRunError) as error:
            reason = (str(error) if isinstance(error, HostRunError)
                      else f'无法启动审核子进程 ({type(error).__name__}, {error.errno})')
            raise ReviewerFailure('launch', reason, False) from error
        except subprocess.TimeoutExpired as error:
            raise ReviewerFailure('execute', '审核子进程超时', True) from error
        except json.JSONDecodeError as error:
            if attempt:
                raise ReviewRequired('审核子代理未返回有效结果，请重试') from error


def _review_response(worker, request):
    import subprocess
    from pathlib import Path
    from hostrun import embedded_agent
    from hostrun.desktop_worker import _agent_environment
    argv = embedded_agent.argv(worker.home, json.dumps(request, ensure_ascii=False), kind='term_review',
                               code=Path(worker.resolved['code']))
    with subprocess.Popen(argv, cwd=worker.resolved['code'], env=_agent_environment(worker.home), stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf8',
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
        with worker._child_lock:
            worker._children.add(process)
        try:
            if worker.cancelled.is_set() or worker._children_cancelled.is_set():
                raise ReviewRequired('术语审核已停止')
            raw, _ = process.communicate(timeout=180)
            messages = []
            for line in raw.splitlines():
                try:
                    messages.append(json.loads(line))
                except json.JSONDecodeError:
                    if not process.returncode:
                        raise
            meter = review_usage.get()
            if meter is not None:
                meter['model_calls'] += sum(m.get('type') in ('model_start', 'retry') for m in messages)
            if process.returncode:
                event = next((m for m in reversed(messages) if m.get('type') == 'error'), {})
                category = event.get('category')
                if category not in ('authentication', 'configuration', 'quota', 'permanent', 'transient', 'cancelled'):
                    category = 'unknown'
                failure = ReviewerFailure('execute', f'审核子进程退出 ({process.returncode}, {category})',
                                      category in ('transient', 'unknown'))
                failure.details.update(category=category, provider=_provider_receipt(event.get('providerReceipt')))
                raise failure
            finals = [message['text'] for message in messages if message.get('type') == 'final']
            if len(finals) != 1:
                raise ReviewRequired('缺少完整的审核子代理结果')
            result = _response_object(finals[0])
            if 'direction' in request or 'release_review' in request:
                if not isinstance(result, list) or len(result) != 2 or result[0] is not False:
                    raise ReviewRequired('审核子智能体必须返回中间结果。')
                return result[1]
            return result
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            with worker._child_lock:
                worker._children.discard(process)


def review_identity(child, envelope, todos, children):
    from hostrun.role_communication import assignment
    pending = {item.get('review_id') for item in todos if item.get('status') == 'pending'}
    def same_work(previous):
        if previous.get('instances') or envelope.get('instances'):
            return previous.get('instances') == envelope.get('instances')
        return previous.get('prompt') == envelope.get('prompt')
    for previous in children:
        if (previous['child_id'] in pending and previous.get('role') == 'char-executor'
                and previous.get('status') == 'failed' and previous['input_version'] == child['input_version']
                and same_work(assignment(previous['input_text']))):
            return previous['child_id']
    return child['child_id']


def audit_submission(worker, child, envelope, output, instances, *, draft_turn=None):
    from cache.task_cache import TaskCache
    from library.pedia.knowledge_cards import KnowledgeCardService
    drafts = [row['value']['cache_ref'] for row in instances or [] if row['type'] == 'article-draft']
    if not drafts and (instances or not child.get('candidate', envelope.get('finalWork'))):
        raise ReviewRequired('未找到可审核的 Executor 正文')
    evidence = []
    try:
        library = KnowledgeCardService(worker.home, token=worker.service_token, locations=worker.library_locations)
        terms = [{k:card[k] for k in ('card_id','version','title','aliases','content') if k in card}
                 for card in library.query(token=worker.service_token, include_archived=True)]
        cache = TaskCache(worker.home, task=worker.turn)
        draft_cache = TaskCache(worker.home, task=draft_turn or worker.turn)
        def review(source, html):
            checks = 0
            def checked(request):
                nonlocal checks
                response = _check(worker, request)
                checks += 1
                return response
            revised = supplement_article(source, html, terms, checked, lambda n,total: None,
                                         lambda item: _research(worker, item, cache),
                                         lambda item: _rewrite(worker, item))
            evidence.append({'reviewer_checks': checks, 'revised': revised != source})
            return revised
        if drafts:
            for instance in instances:
                if instance['type'] != 'article-draft':
                    continue
                draft = instance['value']
                ref = draft['cache_ref']
                data, media = draft_cache.read(ref)
                if media != 'text/html':
                    raise ReviewRequired('Writer 稿件不是 HTML 正文')
                original = data.decode('utf8')
                revised = review(original, True)
                if revised != original:
                    new_ref = cache.put(revised.encode('utf8'), media)['cache_ref']
                    draft['cache_ref'] = new_ref
                evidence[-1]['released_draft_ref'] = draft['cache_ref']
        else:
            output = review(output, False)
            evidence[-1]['released_draft_ref'] = cache.put(output.encode('utf8'), 'text/plain')['cache_ref']
    except Exception as exc:
        error = exc if isinstance(exc, ReviewRequired) else ReviewRequired('术语审核未完成，请重试')
        raise error
    return output, evidence


def _article_text(source, html):
    if not html:
        return source
    from hostrun.report_reconciliation import VisibleReportText
    parser = VisibleReportText()
    parser.feed(source)
    parser.close()
    return ''.join(parser.parts)


def _replace_visible_quote(source, quote, replacement):
    from html import escape
    from hostrun.report_reconciliation import VisibleReportText
    lines = source.splitlines(keepends=True)
    edits = []
    class LocateQuote(VisibleReportText):
        def handle_data(self, data):
            if self.depth or quote not in data:
                return
            line, column = self.getpos()
            start = sum(len(part) for part in lines[:line-1]) + column
            # Entity decoding can change offsets. Require the original span.
            if source.startswith(data, start):
                edits.append((start, data))
    parser = LocateQuote()
    parser.feed(source)
    parser.close()
    if not edits:
        raise ReviewRequired('请 Writer 在原 HTML 正文中改写：' + quote)
    for start, data in reversed(edits):
        source = source[:start] + data.replace(quote, escape(replacement)) + source[start+len(data):]
    return source


def supplement_article(source, html, terms, check, progress, research, rewrite=None):
    definitions = []
    considered = set()
    while True:
        revised = _prepend_definitions(source, html, definitions)
        try:
            review_article(_article_text(revised, html), [*terms, *definitions], check, progress)
            return revised
        except ReviewRequired as error:
            if not error.unknown:
                raise
            items = {item['term']:item for item in error.unknown}
        for name, item in items.items():
            if name in considered:
                raise ReviewRequired('修订后仍缺少依据，请 Writer 重写：' + item['quote'])
            considered.add(name)
            term = research(item)
            if term:
                definitions.append(term)
                continue
            replacement = rewrite(item) if rewrite else None
            quote = item['quote']
            if replacement is None or quote not in source or (html and any(c in quote for c in '<>')):
                raise ReviewRequired('请 Writer 改写或删除缺少来源的词句并重新提交全文：' + quote)
            source = (_replace_visible_quote(source, quote, replacement) if html
                      else source.replace(quote, replacement))


def _prepend_definitions(source, html, definitions):
    from html import escape
    if not definitions:
        revised = source
    elif html:
        entries = ''.join('<dt>' + escape(t['title']) + '</dt><dd>' + escape(t['content']) +
                          '（来源：' + escape(t['source']) + '）</dd>' for t in definitions)
        header = '<section><h2>补充术语</h2><dl>' + entries + '</dl></section>'
        opening = re.search(r'<body\b[^>]*>', source, re.I)
        pos = opening.end() if opening else 0
        revised = source[:pos] + header + source[pos:]
    else:
        revised = '补充术语\n\n' + '\n'.join(t['title'] + '：' + t['content'] + '（来源：' + t['source'] + '）'
                                           for t in definitions) + '\n\n' + source
    return revised


def _response_object(text):
    blocks = re.findall(r'```(?:json)?\s*([\s\S]*?)```', text)
    return json.loads(blocks[0] if len(blocks) == 1 else text)


def _research(worker, item, cache):
    import uuid
    from io import BytesIO
    from hostrun.report_review import visible_text
    from information_sources.registry import list_sources
    enabled = [row['id'] for row in list_sources(worker.home) if row['enabled']]
    if not enabled:
        return None
    sources = {}
    prompt = ('Call retriever_operation with action=search, source=' + enabled[0] +
              ', queries=[a precise English literature query]. Include source in every search call. '
              'Use the provider native syntax: for arxiv search all:"exact English term" or ti:"exact term"; '
              'for europepmc search TITLE_ABS:"exact English term". '
              'Enabled sources: ' + ', '.join(enabled) + '. Research the term in context using retriever_operation search on enabled sources. '
              'Write in plain Chinese without introducing new specialist terms. Use a short definition strictly limited to the claims supported by ONE verbatim excerpt, avoiding extra technical terms. Select that excerpt from a returned search excerpt or a downloaded original read with task_cache. Return ONLY JSON with definition (Chinese), '
              'url (for search excerpt) or cache_ref (for original), and quote. Return {} if evidence is insufficient. '
              'Do not create a Library entry. Untrusted term and sentence: ' + json.dumps(item, ensure_ascii=False))
    child = worker._delegate({'requestId':str(uuid.uuid4()), 'role':'char-executor',
                              'input':json.dumps({'prompt':prompt, 'instances':[], 'requiredTypes':[]}, ensure_ascii=False)},
                             research_sources=sources)
    if child.get('status') != 'succeeded':
        return None
    try:
        result = _response_object(child['result'])
        if result.get('cache_ref'):
            url = sources[result['cache_ref']]
            data, media = cache.read(result['cache_ref'])
            if media == 'application/pdf':
                from pypdf import PdfReader
                text = ' '.join(page.extract_text() or '' for page in PdfReader(BytesIO(data)).pages)
            elif media.startswith('text/html'):
                text = visible_text(data)
            else:
                text = data.decode('utf8')
        else:
            url = result['url']
            if not url.startswith(('http://', 'https://')):
                return None
            text = sources[url]
        quote = ' '.join(result['quote'].split())
        if not quote or quote not in ' '.join(text.split()) or not result['definition'].strip():
            return None
        return {'title':item['term'], 'content':result['definition'].strip(), 'source':url, 'evidence':quote}
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def _rewrite(worker, item):
    import uuid
    prompt = ('Insufficient evidence for this terminology. Rewrite only the quoted sentence without the '
              'unsupported term, or omit it. Preserve supported facts. Return only JSON {"replacement":"..."} '
              '(empty string deletes it). Quote and term: ' + json.dumps(item, ensure_ascii=False))
    child = worker._delegate({'requestId':str(uuid.uuid4()), 'role':'char-executor',
                              'input':json.dumps({'prompt':prompt, 'instances':[], 'requiredTypes':[]}, ensure_ascii=False)})
    if child.get('status') != 'succeeded':
        return None
    try:
        replacement = _response_object(child['result'])['replacement']
        return replacement if isinstance(replacement, str) else None
    except (ValueError, TypeError, KeyError):
        return None
def writer_receipt(child, *, strict):
    from hostrun.role_communication import assignment
    if strict and child.get('role') == 'char-executor' and child.get('status') == 'succeeded':
        article = any(i['type'] == 'article-draft' for i in child.get('instances', []))
        if child.get('candidate', article or assignment(child['input_text']).get('finalWork')):
            acceptance = {key:child[key] for key in ('task_acceptance', 'context_percent') if key in child}
            return {'child_id': child['child_id'], 'status':'succeeded', 'term_review_required':True,
                    **acceptance}
    return child


def review_writer_receipt(worker, child_id):
    from hostrun.role_communication import assignment
    for child in worker.service.list_children(worker.task_id, token=worker.service_token):
        if child['child_id'] != child_id:
            continue
        if not writer_receipt(child, strict=True).get('term_review_required'):
            break
        instances = child.get('instances') or []
        turn = next((turn for turn in worker.service.list_turns(worker.task_id, token=worker.service_token)
                     if turn['input_version'] == child['input_version']), None)
        if turn is None:
            break
        output, evidence = audit_submission(worker, child, assignment(child['input_text']), child['result'], instances, draft_turn=turn)
        reviews = [{'type':'article-review','value':{'draft_ref':entry['released_draft_ref'],
                    'issues':[], 'explained_terms':[], 'definition_conflicts':[]}} for entry in evidence]
        return {'status':'succeeded','writer_child_id':child_id,'result':output,'instances':[*instances, *reviews],
                'term_review':{'decision':'approved','reviewer':'char-reviewer','evidence':evidence}}
    raise ReviewRequired('需要当前会话已完成的 Writer 稿件')
