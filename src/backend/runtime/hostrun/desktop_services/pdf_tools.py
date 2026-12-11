"""Resolve PDF references against the current turn before reading cached evidence."""
import json
from pathlib import Path

from hostrun.agent_service import CommandError
from pdf_ingest.pages import inspect_pdf, read_pages, MAX_FILE

TOOLS = json.loads((Path(__file__).resolve().parents[5] / 'contracts/pdf-tools.json').read_text(encoding='utf8'))
EVENTS = {tool['event']: tool for tool in TOOLS.values()}


def _source(worker, ref):
    if not isinstance(ref, str) or len(ref) > 2048:
        raise ValueError('invalid_reference')
    kind, _, identity = ref.partition(':')
    from hostrun.desktop_services.knowledge_maintenance import maintenance_context, excluded_material
    task = worker.service.read_task(worker.task_id, token=worker.service_token) if getattr(worker, 'task_id', None) else None
    context = (maintenance_context(task) or {}) if task else {}
    if context.get('cancelled'):
        raise ValueError('maintenance_cancelled')
    if kind == 'attachment' and worker.turn.get('attachments'):
        service = worker.service
        owner = (service.turn_home(worker.turn['turn_id'], token=worker.service_token)
                 if hasattr(service, 'turn_home') else service.home)
        manifest = Path(owner) / 'agent/attachments' / (worker.turn['attachments'] + '.json')
        for item in json.loads(manifest.read_text(encoding='utf8')):
            if item['id'] == identity and item.get('pdf'):
                return item['pdf'], owner
    if kind == 'workspace' and task:
        from hostrun.desktop_services.composer_references import _private_artifact_path
        workspace = Path(task['workspace']).resolve()
        path = workspace / identity
        scope = (workspace / context.get('directory', '')).resolve()
        roots = [Path(worker.home), *(Path(item['path']) for item in worker.library_locations.catalog())]
        if (context.get('directory') and scope.is_relative_to(workspace) and path.resolve() == path
                and path.is_relative_to(scope) and path.suffix.lower() == '.pdf'
                and not _private_artifact_path(path.relative_to(workspace))
                and not excluded_material(path, workspace, context.get('formal'), [r.resolve() for r in roots])):
            with path.open('rb') as source:
                return inspect_pdf(source.read(MAX_FILE + 1), worker.home), worker.home
    if kind == 'archive' and not getattr(worker, '_maintenance_turn', None):
        from hostrun.domain_operations import ArchiveOperations
        from library.pedia.knowledge_cards import KnowledgeCardService
        token = worker.service_token
        cards = KnowledgeCardService(worker.home, token=token, locations=worker.library_locations)
        archive = ArchiveOperations(cards, token=token, locations=worker.library_locations)
        return inspect_pdf(archive.source_pdf(identity, token=token), worker.home), worker.home
    raise ValueError('unavailable_or_outside_scope')


def pdf_request(worker, role, event):
    spec = EVENTS[event['type']]
    if role not in spec['roles']:
        raise CommandError('role_forbidden', '该角色不能读取此资料')
    if event['type'] == TOOLS['pdf_inspect']['event']:
        refs = event.get('refs')
        if not isinstance(refs, list) or not 1 <= len(refs) <= 16 or any(
                not isinstance(ref, str) or not 1 <= len(ref) <= 2048 for ref in refs):
            raise CommandError('invalid_pdf_batch', '请选择 1 至 16 份 PDF')
        results = []
        for ref in refs:
            try:
                info, _ = _source(worker, ref)
                results.append({'ref': ref, **info})
            except (OSError, ValueError, CommandError) as error:
                reason = str(error) if isinstance(error, ValueError) else 'unavailable'
                results.append({'ref': ref, 'reason': reason})
        return {'files': results}
    try:
        info, home = _source(worker, event.get('ref'))
        if info['sha256'] != event.get('sha256'):
            raise ValueError('original_changed')
        return {'ref': event['ref'], **read_pages(info, home, start_page=event.get('page'),
                     offset=event.get('offset', 0), page_count=event.get('page_count', 4))}
    except (ValueError, OSError) as error:
        raise CommandError('invalid_pdf_read', str(error)) from error
