"""Durable source manifest, page coverage and batch receipts for a confirmed term run."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time

from common import file_lock
from hostrun.agent_service import CommandError
from hostrun.desktop_services.knowledge_maintenance import (
    _save_context, maintenance_context, material_paths, TEXT_SUFFIXES,
)
from hostrun.desktop_services.strict_delivery import _source_quote, review_batches
from hostrun.desktop_services import term_review
from pdf_ingest.pages import MAX_FILE, cached_pages, inspect_pdf


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def _source_bytes(root, name):
    path = root / name
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError('linked_or_outside_scope')
    if path.suffix.lower() not in TEXT_SUFFIXES | {'.pdf'}:
        raise ValueError('unsupported_format')
    with path.open('rb') as stream:
        data = stream.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ValueError('file_size_limit')
    return data


def _ledger(home, origin):
    return Path(home) / 'agent/term-initialization' / hashlib.sha256(origin.encode()).hexdigest()


def _verified_source(value, text, raw_spans):
    actual = _source_quote(value.get('quote'), text)
    if actual is None:
        return None
    spans = json.loads(raw_spans)
    pages = next(([page] for part, page in zip(text.split('\n\n'), spans) if actual in part),
                 sorted(set(spans)))
    return dict(value, quote=actual, pages=pages)


def verified_commit_evidence(home, origin, evidence):
    # A resumed model can submit a previously published window before calling review again.
    if 'batch_id' not in evidence:
        return evidence
    path = _ledger(home, origin).with_suffix('.sqlite3')
    try:
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
            row = db.execute("""SELECT f.value,b.text,b.spans FROM findings f JOIN batches b ON b.id=f.batch
                WHERE f.id=? AND b.id=?""", (evidence['evidence_id'] + 1, evidence['batch_id'])).fetchone()
    except sqlite3.Error as error:
        raise CommandError('invalid_maintenance_evidence', '无法读取冻结的复核证据。') from error
    if row:
        verified = _verified_source(json.loads(row[0]), row[1], row[2])
        if verified is not None:
            return dict(verified, evidence_id=evidence['evidence_id'])
    raise CommandError('invalid_maintenance_evidence', '引文无法定位到本批原文。')


def _audit_completed_findings(db):
    changed = {}
    for number, batch, value, text, spans in db.execute("""
            SELECT f.id,b.id,f.value,b.text,b.spans FROM findings f JOIN batches b ON b.id=f.batch
            WHERE b.status IN ('done','partial') ORDER BY f.id"""):
        evidence = json.loads(value)
        verified = _verified_source(evidence, text, spans)
        if verified is None:
            db.execute('INSERT INTO excluded_findings VALUES (?,?)', (number, 'quote_absent_from_source'))
            changed[batch] = changed.get(batch, 0) + 1
        elif verified != evidence:
            db.execute('UPDATE findings SET value=? WHERE id=?', (_json(verified), number))
    for batch, count in changed.items():
        old = db.execute('SELECT reason FROM batches WHERE id=?', (batch,)).fetchone()[0]
        receipt = json.loads(old) if old and old.startswith('{') else {}
        receipt['rejected'] = receipt.get('rejected', 0) + count
        receipt['reasons'] = sorted(set(receipt.get('reasons', [])) | {'quote_absent_from_source'})
        valid = db.execute('SELECT 1 FROM eligible_findings WHERE batch=? LIMIT 1', (batch,)).fetchone()
        db.execute('UPDATE batches SET status=?,reason=? WHERE id=?',
                   ('partial' if valid else 'failed', _json(receipt), batch))


def _history_exceptions(db, rounds):
    excluded = {number - 1:(batch, path, reason) for number, batch, path, reason in db.execute("""
        SELECT f.id,b.id,b.path,x.reason FROM excluded_findings x JOIN findings f ON x.id=f.id
        JOIN batches b ON b.id=f.batch""")}
    exceptions = []
    for receipt in rounds:
        for applied in receipt['applied_knowledge_changes']:
            number = applied.get('evidence', {}).get('evidence_id')
            if number in excluded:
                batch, path, reason = excluded[number]
                exceptions.append(dict(evidence_id=number, path=path, batch_id=batch, reason=reason,
                                       entry_id=applied['id'], operation_id=applied.get('operation_id')))
    return exceptions


def _initialize(db, worker, task, context, library, roots, model_context):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS run (terms TEXT, budget INTEGER, started REAL);
        CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, digest TEXT, status TEXT, reason TEXT, pages INTEGER);
        CREATE TABLE IF NOT EXISTS batches (id INTEGER PRIMARY KEY, path TEXT, text TEXT, spans TEXT, status TEXT, reason TEXT);
        CREATE TABLE IF NOT EXISTS findings (id INTEGER PRIMARY KEY, batch INTEGER, value TEXT);
        CREATE TABLE IF NOT EXISTS excluded_findings (id INTEGER PRIMARY KEY, reason TEXT NOT NULL);
        CREATE VIEW IF NOT EXISTS eligible_findings AS SELECT id,batch,value FROM findings
            WHERE id NOT IN (SELECT id FROM excluded_findings);
        CREATE TABLE IF NOT EXISTS calls (batch INTEGER, request TEXT, result TEXT, elapsed REAL, error TEXT, launches INTEGER, model_calls INTEGER);
    """)
    if db.execute('SELECT 1 FROM run').fetchone():
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version < 2:
            with db:
                if version == 0:
                    db.execute("""UPDATE batches SET status='replay' WHERE status='failed'
                        AND EXISTS (SELECT 1 FROM calls WHERE batch=batches.id AND result IS NOT NULL)""")
                _audit_completed_findings(db)
                db.execute('PRAGMA user_version=2')
        return
    root = Path(task['workspace']).resolve()
    paths, denied = material_paths(root, context['directory'], formal=context['formal'], private_roots=roots)
    with worker.library_locations.read_pedia(context['owner']), library.connect() as library_db:
        library_db.execute('BEGIN')
        terms = library.query_all_in_transaction(library_db)
    # Pi reserves one quarter of its model window and checks UTF-8 request bytes.
    # Leave space for its exact instructions, response reserve and JSON envelope.
    budget = max(512, min(18000, int(model_context) // 4 - 7000))
    with db:
        db.execute('PRAGMA user_version=2')
        db.execute('INSERT INTO run VALUES (?,?,?)', (_json(terms), budget, time.time()))
        for name in paths:
            try:
                digest = hashlib.sha256(_source_bytes(root, name)).hexdigest()
                row = (name, digest, 'pending', None, 0)
            except (ValueError, OSError) as error:
                row = (name, None, 'unread', str(error) if isinstance(error, ValueError) else 'read_failed', 0)
            db.execute('INSERT INTO files VALUES (?,?,?,?,?)', row)
        db.executemany("INSERT INTO files VALUES (?,NULL,'unread','inaccessible',0)", [(p,) for p in denied])


def _segments(pages, budget):
    paragraphs = ((page, part.strip()) for page, record in enumerate(pages, 1)
                  for part in re.split(r'\n\s*\n', record['text']))
    yield from _pack_paragraphs(paragraphs, budget)


def _escaped_size(text):
    return len(_json(text).encode()) - 2


def _pack_paragraphs(paragraphs, budget):
    parts, spans, size = [], [], 0
    for page, paragraph in paragraphs:
        cursor = 0
        while cursor < len(paragraph):
            piece = paragraph[cursor:cursor + budget]
            weight = _escaped_size(piece)
            while weight > budget:
                piece = piece[:max(1, len(piece) * budget // weight)]
                weight = _escaped_size(piece)
            if cursor + len(piece) < len(paragraph):
                end = max(piece.rfind(ch) for ch in ('。', '.', ' ', '\n'))
                if end > len(piece) // 2:
                    piece = piece[:end + 1]
            weight = _escaped_size(piece)
            if parts and size + weight + 4 > budget:
                yield '\n\n'.join(parts), spans
                parts, spans, size = [], [], 0
            parts.append(piece)
            spans.append(page)
            size += weight + (4 if len(parts) > 1 else 0)
            cursor += len(piece)
    if parts:
        yield '\n\n'.join(parts), spans


def _split_pending(db, batch, budget):
    identity, name, text, raw_spans, _, state = batch
    if state != 'pending' or _escaped_size(text) <= budget:
        return False
    paragraphs = zip(json.loads(raw_spans), text.split('\n\n'), strict=True)
    chunks = _pack_paragraphs(paragraphs, budget)
    with db:
        first, spans = next(chunks)
        db.execute('UPDATE batches SET text=?,spans=? WHERE id=?', (first, _json(spans), identity))
        db.executemany("INSERT INTO batches(path,text,spans,status) VALUES (?,?,?,'pending')",
                       ((name, piece, _json(pages)) for piece, pages in chunks))
    return True


def _prepare(db, worker, workspace, name, digest, budget):
    try:
        data = _source_bytes(workspace, name)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('original_changed')
        if name.lower().endswith('.pdf'):
            info = inspect_pdf(data, worker.home)
            pages = cached_pages(info, worker.home)
            if not pages:
                raise ValueError(info['reason'])
        else:
            pages = [{'text': data.decode('utf-8-sig'), 'reason': None}]
        missing = {i:p.get('reason') or 'no_text' for i,p in enumerate(pages, 1) if not p['text'].strip()}
        with db:
            db.executemany("INSERT INTO batches(path,text,spans,status) VALUES (?,?,?,'pending')",
                           ((name, text, _json(spans)) for text, spans in _segments(pages, budget)))
            db.execute('UPDATE files SET status=?,reason=?,pages=? WHERE path=?',
                       ('unread' if len(missing) == len(pages) else 'prepared',
                        _json(missing) if missing else None, len(pages), name))
    except (ValueError, OSError, RuntimeError) as error:
        with db:
            db.execute("UPDATE files SET status='unread',reason=? WHERE path=?",
                       ('read_failed' if isinstance(error, OSError) else str(error), name))


def _review_batch(db, worker, batch, terms, item_budget, skipped=None):
    identity, name, text, raw_spans, digest, state = batch
    rejected = []
    reviewed_blocks = 0
    def checked(request):
        nonlocal reviewed_blocks
        key = hashlib.sha256(_json(request).encode()).hexdigest()
        saved = db.execute('SELECT result FROM calls WHERE batch=? AND request=? AND result IS NOT NULL',
                           (identity, key)).fetchone()
        if saved:
            reviewed_blocks += 1
            return json.loads(saved[0])
        if state == 'replay':
            rejected.append(skipped or 'missing_review_receipt')
            return {'findings': []}
        prior = db.execute("SELECT error FROM calls WHERE batch=? AND request=? AND error LIKE '{%' ORDER BY rowid DESC LIMIT 1",
                           (identity, key)).fetchone()
        if prior and (receipt := json.loads(prior[0])).get('scope') == 'request':
            error = term_review.ReviewerFailure('execute', 'request_refused', False)
            error.details['provider'] = receipt
            raise error
        started = time.monotonic()
        with db:
            call = db.execute('INSERT INTO calls(batch,request) VALUES (?,?)', (identity, key)).lastrowid
        meter = {'launches':0, 'model_calls':0}
        token = term_review.review_usage.set(meter)
        try:
            response = term_review._check(worker, request)
        except Exception as error:
            with db:
                db.execute('UPDATE calls SET elapsed=?,error=? WHERE rowid=?',
                           (time.monotonic()-started, _json(error.details.get('provider', {})) if isinstance(error, term_review.ReviewerFailure) else type(error).__name__, call))
            raise
        finally:
            term_review.review_usage.reset(token)
            with db:
                db.execute('UPDATE calls SET launches=?,model_calls=? WHERE rowid=?',
                           (meter['launches'] or 1, meter['model_calls'], call))
        with db:
            db.execute('UPDATE calls SET elapsed=?,result=? WHERE rowid=?',
                       (time.monotonic()-started, _json(response), call))
        reviewed_blocks += 1
        return response
    try:
        findings = review_batches(text.encode(), terms, [], checked, kinds=('term',),
                                  passage_ready=True, item_budget=item_budget, rejected=rejected)
    except term_review.ReviewerFailure as error:
        receipt = error.details.get('provider', {})
        if receipt.get('scope') != 'request':
            raise
        # Reconstruct only previously successful responses. The refused passage
        # must never be sent again, including with a different encyclopedia block.
        return _review_batch(db, worker, (*batch[:-1], 'replay'), terms, item_budget,
                             skipped=receipt.get('code', 'request_refused'))
    except term_review.ReviewRequired as error:
        if getattr(worker, 'cancelled', None) and worker.cancelled.is_set():
            raise
        with db:
            db.execute("UPDATE batches SET status='failed',reason=? WHERE id=?", (str(error), identity))
        return
    spans = json.loads(raw_spans)
    with db:
        for item in findings:
            item = dict(item, path=name, sha256=digest, batch_id=identity,
                        pages=sorted(set(spans)))
            for part, page in zip(text.split('\n\n'), spans):
                if item['quote'] in part:
                    item['pages'] = [page]
                    break
            db.execute('INSERT INTO findings(batch,value) VALUES (?,?)', (identity, _json(item)))
        status = 'partial' if rejected and (findings or (skipped and reviewed_blocks)) else 'failed' if rejected else 'done'
        receipt = {'rejected':len(rejected), 'reasons':sorted(set(rejected))}
        if skipped:
            receipt['unreviewed_blocks'] = rejected.count(skipped)
            receipt['reviewed_blocks'] = reviewed_blocks
            receipt['rejected'] -= receipt['unreviewed_blocks']
        reason = _json(receipt) if rejected else None
        db.execute("UPDATE batches SET status=?,reason=? WHERE id=?", (status, reason, identity))


def _coverage(db):
    complete, partial, unread = [], {}, {}
    reviewed_pages = {}
    rejection_counts = {}
    for name, status, reason, pages in db.execute('SELECT path,status,reason,pages FROM files ORDER BY path'):
        batches = db.execute('SELECT spans,status,reason FROM batches WHERE path=?', (name,)).fetchall()
        covered = {p for spans,state,_ in batches if state in ('done', 'partial') for p in json.loads(spans)}
        unfinished = {p for spans,state,_ in batches if state not in ('done','partial') for p in json.loads(spans)}
        for spans, state, detail in batches:
            if state == 'partial' and detail and detail.startswith('{') and json.loads(detail).get('unreviewed_blocks'):
                unfinished.update(json.loads(spans))
        reviewed_pages[name] = {'total': pages, 'reviewed': sorted(covered - unfinished)}
        failures = [why for _,state,why in batches if state in ('failed','partial','deferred')]
        rejected_count = 0
        for cause in failures:
            if cause.startswith('{'):
                receipt = json.loads(cause)
                rejected_count += receipt.get('rejected', 0)
        if rejected_count:
            rejection_counts[name] = rejected_count
        if covered and (reason or failures or unfinished):
            partial[name] = reason or (failures[0] if failures else 'pending')
        elif covered:
            complete.append(name)
        else:
            unread[name] = reason or (failures[0] if failures else 'pending')
    count, duration, models = db.execute(
        'SELECT sum(coalesce(launches,1)),sum(elapsed),sum(model_calls) FROM calls').fetchone()
    return {'complete':complete, 'partial':partial, 'unread':unread, 'pages':reviewed_pages,
            'rejected_findings':sum(rejection_counts.values()), 'rejected_by_file':rejection_counts,
            'reviewer_calls':count or 0, 'model_calls':models or 0, 'reviewer_seconds':round(duration or 0, 3),
            'elapsed_seconds':round(time.time()-db.execute('SELECT started FROM run').fetchone()[0], 3)}


def _resume_unknown(db, previous, *, allow_skip=False):
    failure = previous.get('failure', {})
    if failure.get('stage') != 'execute' or failure.get('provider', {}).get('scope', 'unknown') != 'unknown':
        return True
    if failure.get('category') not in ('unknown', 'permanent') and not re.fullmatch(
            r'审核子进程退出 \(\d+, permanent\)', failure.get('reason', '')):
        return True
    row = db.execute("""SELECT b.id FROM batches b JOIN calls c ON c.batch=b.id
        WHERE b.status='pending' AND b.path=? AND c.model_calls>0 AND c.error IS NOT NULL
        ORDER BY c.rowid DESC LIMIT 1""", (previous.get('failed_file'),)).fetchone()
    if row:
        if not allow_skip and db.execute("SELECT 1 FROM batches WHERE status='deferred' OR reason LIKE '%unknown_service_error%'").fetchone():
            return False
        with db:
            db.execute("UPDATE batches SET status='deferred',reason='unknown_service_error' WHERE id=?", row)
    return True


def review_initialization(worker, context, task, library, roots, attempt, event):
    locate = getattr(worker.service, 'locate', None)
    owner = locate('task', worker.task_id, token=worker.service_token) if locate else worker.service
    run = _ledger(owner.home, context['origin'])
    with file_lock(run.with_suffix('.lock'), blocking=False) as acquired:
        if not acquired:
            raise CommandError('maintenance_busy', '当前初始化批次正在处理，请稍后读取进度。')
        task = worker.service.read_task(worker.task_id, token=worker.service_token)
        current = maintenance_context(task)
        if not current or current['origin'] != context['origin']:
            raise CommandError('session_changed', '初始化轮次已切换。')
        if current.get('cancelled') or current.get('owner', context['owner']) != context['owner']:
            raise CommandError('session_changed', '初始化目标已切换。')
        if not current.get('initialization_authorized'):
            _save_context(worker, context)
        else:
            context = current.copy()
            context.pop('review_failure', None)
            context.pop('failed_turn', None)
        with closing(sqlite3.connect(run.with_suffix('.sqlite3'))) as db:
            _initialize(db, worker, task, context, library, roots, event.get('modelContext', 64000))
            previous = current.get('review_failure', {})
            if previous and not _resume_unknown(db, previous):
                round_id = current.get('skip_unknown_round')
                if not round_id:
                    round_id = event['requestId']
                    _save_context(worker, {**current, 'skip_unknown_round': round_id}, question={
                        'id': round_id, 'questions': [{'kind':'single',
                            'text': f"审核服务再次失败。是否跳过「{previous['failed_file']}」的当前批次并继续？",
                            'options':['跳过该批并继续', '结束维护']}]})
                    worker.events.put(('plan_changed', worker.task_id))
                answer = next((r for r in task.get('question_round_history', []) if r['id'] == round_id), None)
                if not answer:
                    return {'status':'waiting_for_confirmation'}
                context.pop('skip_unknown_round', None)
                if answer['status'] != 'answered' or answer['answers'][0].get('selected') != [0]:
                    _save_context(worker, {**context, 'cancelled':True})
                    return {'status':'cancelled'}
                _resume_unknown(db, previous, allow_skip=True)
            context.pop('skip_unknown_round', None)
            return _advance(db, worker, context, task, attempt)


def _advance(db, worker, context, task, attempt):
    raw_terms, budget = db.execute('SELECT terms,budget FROM run').fetchone()
    terms = json.loads(raw_terms)
    rounds = [r for r in task.get('automatic_knowledge_rounds', {}).values() if r.get('origin') == context['origin']]
    submitted = max((r.get('through_evidence', -1) for r in rounds), default=-1)
    committed = sum(len(r['applied_knowledge_changes']) for r in rounds)
    workspace = Path(task['workspace']).resolve()
    item_budget = max(256, budget // 2)
    passage_budget = budget - item_budget if terms else budget
    for batch in db.execute("""SELECT b.id,b.path,b.text,b.spans,f.digest,b.status FROM batches b
            JOIN files f ON f.path=b.path WHERE b.status='deferred' AND EXISTS
            (SELECT 1 FROM calls c WHERE c.batch=b.id AND c.result IS NOT NULL)""").fetchall():
        _review_batch(db, worker, (*batch[:-1], 'replay'), terms, item_budget, skipped='unknown_service_error')
    failure = None
    while not db.execute('SELECT 1 FROM eligible_findings WHERE id>?', (submitted + 1,)).fetchone():
        batch = db.execute("""SELECT b.id,b.path,b.text,b.spans,f.digest,b.status FROM batches b JOIN files f ON f.path=b.path
                              WHERE b.status IN ('pending','replay') ORDER BY b.id LIMIT 1""").fetchone()
        if batch:
            if _split_pending(db, batch, passage_budget):
                continue
            try:
                _review_batch(db, worker, batch, terms, item_budget)
            except term_review.ReviewerFailure as error:
                failure = error.details
                break
        else:
            pending = db.execute("SELECT path,digest FROM files WHERE status='pending' ORDER BY path LIMIT 1").fetchone()
            if not pending:
                break
            _prepare(db, worker, workspace, *pending, passage_budget)
    coverage = _coverage(db)
    coverage['historical_commit_exceptions'] = _history_exceptions(db, rounds)
    files = sorted(set(coverage['complete']) | set(coverage['partial']))
    omitted = sorted(name for name,why in coverage['unread'].items() if why != 'pending')
    findings = []
    size = 0
    for number, value in db.execute('SELECT id,value FROM eligible_findings WHERE id>? ORDER BY id', (submitted + 1,)):
        if findings and (size + len(value.encode()) > 12000 or len(findings) >= 32):
            break
        findings.append(dict(json.loads(value), evidence_id=number-1))
        size += len(value.encode())
    has_more = bool(db.execute("""SELECT 1 FROM files WHERE status='pending' UNION ALL
        SELECT 1 FROM batches WHERE status IN ('pending','replay') UNION ALL SELECT 1 FROM eligible_findings WHERE id>? LIMIT 1""",
        ((findings[-1]['evidence_id'] if findings else submitted) + 1,)).fetchone())
    commit_failures = [failure for record in rounds for failure in record['result'].get('failed', [])]
    outcome = ('partial_success' if (omitted or coverage['partial'] or failure or commit_failures) and files else
               'failed' if omitted or failure else 'findings' if findings else 'written' if committed else 'no_changes')
    result = {'status': 'reviewed', 'review_outcome': outcome, 'has_more': has_more,
              'owner':context['owner'], 'files': files, 'omitted': omitted, 'findings': findings,
              'terms':[t for t in terms if t['card_id'] in {f['item_id'] for f in findings}],
              'questions':[], 'frontiers':[], 'coverage':coverage, 'committed_count':committed,
              'commit_failures':commit_failures, 'diff':'#horizon-knowledge-history'}
    evidence = {str(f['evidence_id']):f for f in findings}
    context.update(reviewed=True, review_outcome=outcome, has_more=has_more, versions={t['card_id']:t['version'] for t in terms},
                   kinds=['term'], progress_versions={}, term_evidence=evidence,
                   creation_evidence={i:f for i,f in evidence.items() if f['item_id'] is None},
                   through_evidence=findings[-1]['evidence_id'] if findings else submitted, coverage=coverage)
    if failure:
        result.update(status=outcome, failure=failure, failed_file=batch[1])
        context.update(review_failure=result, failed_turn=attempt)
    _save_context(worker, context)
    if has_more and len(coverage['pages']) > 32 and not failure:
        # Keep repeated model tool replies small; the complete ledger stays in the task.
        result['coverage'] = {key:len(coverage[key]) for key in ('complete', 'partial', 'unread')}
        result['coverage'].update(reviewer_calls=coverage['reviewer_calls'], reviewer_seconds=coverage['reviewer_seconds'],
                                  historical_commit_exception_count=len(coverage['historical_commit_exceptions']))
        result['files'] = sorted({f['path'] for f in findings})
        result.pop('omitted')
    return result
