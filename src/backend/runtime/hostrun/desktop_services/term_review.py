"""Compare every passage of an immutable Writer submission to every full term block."""
import json
import re


class ReviewRequired(ValueError):
    def __init__(self, message, *, unknown=()):
        super().__init__(message)
        self.unknown = tuple(unknown)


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
    sections = [s for s in re.split(r'(?<=[。！？.!?])|\n+', text) if s.strip()]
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
    import subprocess
    from pathlib import Path
    from hostrun import embedded_agent
    from hostrun.desktop_worker import _agent_environment
    argv = embedded_agent.argv(worker.home, json.dumps(request, ensure_ascii=False), kind='term_review',
                               code=Path(worker.resolved['code']))
    with subprocess.Popen(argv, cwd=worker.resolved['code'], env=_agent_environment(), stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf8',
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
        with worker._child_lock:
            worker._children.add(process)
        try:
            if worker.cancelled.is_set() or worker._children_cancelled.is_set():
                raise ReviewRequired('术语审核已停止')
            raw, _ = process.communicate(timeout=180)
            if process.returncode:
                raise ReviewRequired('审核子代理未完成，请重试')
            messages = [json.loads(line) for line in raw.splitlines()]
            finals = [message['text'] for message in messages if message.get('type') == 'final']
            if len(finals) != 1:
                raise ReviewRequired('缺少完整的审核子代理结果')
            return json.loads(finals[0])
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            with worker._child_lock:
                worker._children.discard(process)


def audit_submission(worker, child, envelope, output, instances):
    from cache.task_cache import TaskCache
    from hostrun.report_reconciliation import VisibleReportText
    from library.pedia.knowledge_cards import KnowledgeCardService
    drafts = [row['value']['cache_ref'] for row in instances or [] if row['type'] == 'article-draft']
    if not drafts and (instances or not envelope.get('finalWork')):
        return
    review_id = child['child_id']
    def update(label, status):
        worker.service.set_review_todo(worker.task_id, review_id, label, status, token=worker.service_token)
        worker.events.put(('plan_changed', worker.task_id))
    update('审核 Writer 作品的术语', 'active')
    try:
        library = KnowledgeCardService(worker.home, token=worker.service_token, locations=worker.library_locations)
        terms = [{k:card[k] for k in ('card_id','version','title','aliases','content') if k in card}
                 for card in library.query(token=worker.service_token, include_archived=True)]
        texts = []
        for ref in drafts:
            parser = VisibleReportText()
            data, media = TaskCache(worker.home, task=worker.turn).read(ref)
            if media != 'text/html':
                raise ReviewRequired('Writer 稿件不是 HTML 正文')
            parser.feed(data.decode('utf8'))
            parser.close()
            texts.append(''.join('\n' if part == ' ' else part for part in parser.parts))
        if not texts:
            texts.append(output)
        for text in texts:
            review_article(text, terms, lambda request: _check(worker, request),
                           lambda n,total: update(f'审核 Writer 作品的术语（{n}/{total}）', 'active'))
    except Exception as exc:
        error = exc if isinstance(exc, ReviewRequired) else ReviewRequired('术语审核未完成，请重试')
        update(str(error), 'pending')
        raise error
    update('Writer 作品术语审核通过', 'done')
