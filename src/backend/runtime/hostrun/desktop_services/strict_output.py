"""Release reviewed Strict chat, proposals and content-addressed workspace artifacts."""
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from cache.task_cache import MAX_ARTIFACT_BYTES, TaskCache, strict_staging_root
from hostrun.agent_service import CommandError
from hostrun.desktop_services.strict_delivery import StrictDelivery, _review_fragments, target_snapshot, write_reviewed
from hostrun.desktop_services.term_review import ReviewRequired, _blocks, _check


REVIEWER = '[Reviewer] Knowledge compliance'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode('utf8')


def public_trace(event):
    """Strict traces expose stage names and outcomes without leaking unreviewed content."""
    return {key:value for key,value in event.items()
            if key in ('type','toolCallId','parent','name','isError','at','turn_id','sequence')}


@dataclass(frozen=True)
class StagedArtifact:
    target: Path
    stage: Path
    digest: str
    baseline: str | None
    original: bytes | None
    readable: str


class StrictOutput:
    def __init__(self, worker, turn):
        self.worker = worker
        self.turn = turn

    def _knowledge(self, delivery, library):
        from library.pedia.frontier import FrontierService
        with library.connect() as db, db:
            terms, questions, _, _ = delivery._pedia_snapshot(db, library)
        frontiers = []
        for owner in delivery._active_pedias(library) or ():
            with library.locations.read_pedia(owner['identity']), library.connect() as db:
                frontiers.extend({**item, 'pedia_identity':owner['identity']}
                                 for item in FrontierService.query_all_in_transaction(db))
        return [
            {'id':item.get('card_id') or item.get('question_id') or item.get('frontier_id'),
             'owner':item.get('pedia_identity'), 'record':item}
            for item in (*terms, *questions, *frontiers)
        ]

    def review(self, kind, pieces):
        if not pieces or any(not isinstance(piece.get('text'), str) or not piece['text'].strip() for piece in pieces):
            raise ReviewRequired('严格模式审核要求可阅读的实际内容。')
        delivery = StrictDelivery(self.worker, self.turn)
        library = delivery._pedia_library()
        locations = library.locations
        with locations.guard if locations else nullcontext():
            knowledge = self._knowledge(delivery, library)
        basis = digest(_encoded(knowledge))
        excerpted = ({'name':piece['name'], 'text':piece['text'][i:i+1100]}
                    for piece in pieces for i in range(0, len(piece['text']), 1000))
        fragments = (
            {'id':item['id'], 'owner':item['owner'], 'record':fragment}
            for item in knowledge
            for fragment in _review_fragments(
                {key:value for key,value in item['record'].items()
                 if key in ('title','content','aliases','question','answer','description','term_ids','certainty','status')},
                4500,
            )
        )
        records = list(_blocks(fragments, 5500)) or [[]]
        revisions = []
        for group in _blocks(excerpted, 5500):
            for context in records:
                request = {'release_review':kind,'reviewer':REVIEWER,'pieces':group,'knowledge':context,
                           'members':[piece['name'] for piece in pieces]}
                result = _check(self.worker, request)
                self._validate_review(kind, context, group, result)
                if kind == "proposal":
                    revisions.append(result["revision"])
        with locations.guard if locations else nullcontext():
            if digest(_encoded(self._knowledge(delivery, library))) != basis:
                raise ReviewRequired('审核期间知识库已变更，请重新审核此版本。')
        return {'reviewer':REVIEWER,'digest':digest(_encoded(pieces)), 'knowledge_basis':basis,
                **({'revision_checks':revisions} if revisions else {})}

    @staticmethod
    def _validate_review(kind, knowledge, pieces, result):
        if not isinstance(result, dict) or not isinstance(result.get('findings'), list):
            raise ReviewRequired('严格模式审核未提供可验证的决定。')
        ids = {item['id'] for item in knowledge}
        for finding in result['findings']:
            if not isinstance(finding, dict):
                raise ReviewRequired('严格模式审核未提供可验证的冲突依据。')
            identity, quote, reason = (finding.get(key) for key in ('item_id','quote','reason'))
            if ((identity not in ids and not (kind == 'proposal' and identity is None))
                    or not isinstance(quote, str) or not quote.strip()
                    or not any(quote in piece['text'] for piece in pieces)
                    or not isinstance(reason,str) or not reason.strip()):
                raise ReviewRequired('严格模式审核未提供可验证的冲突依据。')
            raise ReviewRequired(f'{REVIEWER} · {identity or "拟议变更"} · {quote} · {reason}')
        if result.get('approved') is not True:
            raise ReviewRequired('严格模式审核未批准这版内容。')
        if kind == 'proposal':
            revision = result.get('revision')
            if not isinstance(revision, dict) or any(not isinstance(revision.get(key),str) or not revision[key].strip()
                                                    for key in ('references','changes','impact')):
                raise ReviewRequired('修改提议尚未审核引用、变更和影响。')

    def review_text(self, text, *, kind='chat'):
        return self.review(kind, [{'name':'conversation', 'text':text}])

    def review_proposal(self, comparisons):
        return self.review('proposal', [{'name':item['text'], 'text':_encoded(item['comparison']).decode('utf8')}
                                       for item in comparisons])

    def _workspace(self):
        workspace = self.turn.get('workspace')
        task_id = self.turn.get('storage_task_id', self.turn.get('task_id'))
        if not workspace or not isinstance(task_id, str) or not re.fullmatch(r'[a-zA-Z0-9-]+', task_id):
            raise ReviewRequired('工作区文件审核要求有效的会话工作区。')
        return Path(workspace).resolve(), task_id

    def stage(self, data):
        workspace, task_id = self._workspace()
        key = digest(data)
        path = strict_staging_root(workspace,task_id) / key
        if path.resolve() != path:
            raise ReviewRequired('暂存目录不能重定向到其他位置。')
        write_reviewed(path, None, data)
        return path

    def _target(self, workspace, supplied):
        if not isinstance(supplied, str) or not supplied.strip():
            raise ReviewRequired('正式交付必须指定工作区内的文件路径。')
        target = workspace / supplied
        if target.resolve() != target or not target.is_relative_to(workspace) or target == workspace:
            raise ReviewRequired('正式交付目标必须是工作区内的普通路径。')
        if target.relative_to(workspace).parts[0].casefold() in ('tmp','.horizon','.horizon-agent','.git'):
            raise ReviewRequired('请选择工作区内的正式文件目标。')
        return target

    def _file(self, workspace, candidate):
        if not isinstance(candidate, dict) or set(candidate) not in ({'target','text'},{'target','cache_ref'}):
            raise ReviewRequired('每个文件需要一个目标和文字或缓存引用。')
        target = self._target(workspace, candidate['target'])
        if 'cache_ref' in candidate:
            data, _ = TaskCache(self.worker.home, task=self.turn).read(candidate['cache_ref'])
        else:
            if not isinstance(candidate['text'],str):
                raise ReviewRequired('暂存文件正文必须是文本。')
            data = candidate['text'].encode('utf8')
        if not 0 < len(data) <= MAX_ARTIFACT_BYTES:
            raise ReviewRequired('暂存文件没有内容或超过缓存容量。')
        readable = self._readable(data)
        before = target_snapshot(target)
        original = target.read_bytes() if before is not None else None
        if original is not None and digest(original) != before:
            raise ReviewRequired('正式文件在读取时已被修改。')
        return StagedArtifact(target, self.stage(data), digest(data), before, original, readable)

    @staticmethod
    def _readable(data):
        if data.startswith(b'%PDF-'):
            import pymupdf
            try:
                with pymupdf.open(stream=data, filetype='pdf') as document:
                    if document.needs_pass or document.embfile_count():
                        raise ReviewRequired('严格模式无法审核加密或内嵌文件的 PDF。')
                    pages = []
                    for page in document:
                        if page.get_images(full=True) or page.get_drawings() or page.first_annot or page.first_widget:
                            raise ReviewRequired('严格模式当前只支持可提取全文的纯文本 PDF。')
                        text = page.get_text()
                        if not text.strip():
                            raise ReviewRequired('PDF 页面缺少可审核文字。')
                        pages.append(text)
                    if pages:
                        return '\n\n'.join(pages)
            except (RuntimeError,ValueError) as error:
                if isinstance(error,ReviewRequired):
                    raise
                raise ReviewRequired('PDF 正文无法验证。') from error
            raise ReviewRequired('PDF 正文为空。')
        try:
            text = data.decode('utf8')
        except UnicodeDecodeError as error:
            raise ReviewRequired('当前 Reviewer 无法检查此二进制格式，未交付该版本。') from error
        if '\0' in text:
            raise ReviewRequired('当前 Reviewer 无法检查此二进制格式，未交付该版本。')
        return text

    @contextmanager
    def _publication_guard(self):
        if self.worker is None:
            yield
            return
        try:
            with self.worker.service.while_turn_running(
                self.turn['turn_id'], self.turn['version'], token=self.worker.service_token,
            ):
                self._check_stopped()
                yield
        except CommandError as error:
            if error.code != 'turn_stopped':
                raise
            raise ReviewRequired(str(error)) from error

    def _check_stopped(self):
        if self.worker is not None and self.worker.cancelled.is_set():
            raise ReviewRequired('审核后交付已停止。')

    def release(self, candidates):
        if not isinstance(candidates,list) or not candidates:
            raise ReviewRequired('提交至少一个需要审核的文件。')
        workspace, _ = self._workspace()
        artifacts = [self._file(workspace, item) for item in candidates]
        targets = [str(artifact.target).casefold() for artifact in artifacts]
        if len(targets) != len(set(targets)):
            raise ReviewRequired('同一审核组不能重复指定正式目标。')
        approval = self.review('files', [
            {'name':str(artifact.target.relative_to(workspace)), 'text':artifact.readable}
            for artifact in artifacts
        ])
        with self._publication_guard():
            self._publish(artifacts)
        return {**approval, 'status':'released', 'files':[
            {'target':str(artifact.target),'digest':artifact.digest} for artifact in artifacts
        ]}

    def _publish(self, artifacts):
        for artifact in artifacts:
            if (target_snapshot(artifact.target) != artifact.baseline
                    or target_snapshot(artifact.stage) != artifact.digest):
                raise ReviewRequired('审核期间文件已变更，请重新审核此版本。')
        published = []
        try:
            for artifact in artifacts:
                self._check_stopped()
                data = artifact.stage.read_bytes()
                if digest(data) != artifact.digest:
                    raise ReviewRequired('暂存版本已变化，无法交付。')
                if artifact.baseline != artifact.digest:
                    write_reviewed(artifact.target,artifact.baseline,data)
                    published.append(artifact)
            self._check_stopped()
        except (OSError, ReviewRequired) as error:
            failed = []
            for artifact in reversed(published):
                try:
                    if target_snapshot(artifact.target) != artifact.digest:
                        failed.append(str(artifact.target))
                    elif artifact.original is None:
                        artifact.target.unlink()
                    else:
                        write_reviewed(artifact.target,artifact.digest,artifact.original)
                except (OSError,ReviewRequired):
                    failed.append(str(artifact.target))
            if failed:
                raise ReviewRequired('文件组没有完整交付，以下目标已变更或无法恢复：' + '、'.join(failed)) from error
            raise
