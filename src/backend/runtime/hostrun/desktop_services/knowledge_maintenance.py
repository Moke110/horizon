"""Recognize conversation maintenance and read its fixed material scope."""
import json
import os
import re
from pathlib import Path

from hostrun.agent_service import CommandError
from hostrun.managed_database import database_connection


COMMAND_PATTERN = re.compile(
    r'(?<!\S)/(update-(?:knowledge|terms?|qna|frontier)|init-(?:terms?|qna|frontier))(?!\S)'
)
MAINTENANCE_KINDS = {
    'update-terms': ('term',),
    'update-term': ('term',),
    'update-qna': ('qna',),
    'update-frontier': ('frontier',),
    'update-knowledge': ('term', 'qna', 'frontier'),
    'init-terms': ('term',),
    'init-term': ('term',),
    'init-qna': ('qna',),
    'init-frontier': ('frontier',),
}
QUANTITY_COMMANDS = {'init-qna', 'init-frontier'}
CREDENTIAL_DIRECTORIES = {'.aws', '.azure', '.codex', '.gnupg', '.kube', '.ssh'}
TEXT_SUFFIXES = {'.txt', '.md', '.csv', '.json', '.yaml', '.yml', '.html', '.htm', '.rst'}


def maintenance_commands(text):
    commands = {}
    for name in COMMAND_PATTERN.findall(text):
        canonical = {'init-term': 'init-terms', 'update-term': 'update-terms'}.get(name, name)
        commands.setdefault(canonical, name)
    return list(commands.values())


def _read_material(path, cache_home=None):
    if path.suffix.lower() == '.pdf':
        from library.archive.library_materials import MaterialsService

        from pdf_ingest.pages import MAX_FILE
        with path.open('rb') as source:
            data = source.read(MAX_FILE + 1)
        extracted = MaterialsService.extract_pdf(data, home=cache_home)
        if not extracted['text'].strip():
            raise ValueError(extracted['pdf']['reason'])
        return extracted['text']
    if path.suffix.lower() not in TEXT_SUFFIXES:
        raise ValueError('unsupported material')
    return path.read_text(encoding='utf-8-sig')


def excluded_material(path, workspace, formal, private_roots):
    if not path.is_relative_to(workspace) or any(path.is_relative_to(root) for root in private_roots):
        return True
    excluded = CREDENTIAL_DIRECTORIES
    if formal:
        excluded = excluded | {'.horizon', '.horizon-agent', 'horizon-library', 'tmp'}
    return any(part.casefold() in excluded for part in path.relative_to(workspace).parts)


def material_paths(workspace, directory, *, formal=False, private_roots=()):
    workspace = Path(workspace).resolve()
    directory = (workspace / directory).resolve()
    private_roots = {Path(root).resolve() for root in private_roots}
    if not directory.is_dir() or excluded_material(directory, workspace, formal, private_roots):
        raise CommandError('invalid_location', '请选择工作区内可读取的目录。')
    materials = []
    omitted = []

    def walk_error(error):
        omitted.append(Path(error.filename).relative_to(workspace).as_posix())

    for root, dirs, files in os.walk(directory, onerror=walk_error):
        root = Path(root)
        for name in sorted(dirs):
            path = root / name
            if excluded_material(path, workspace, formal, private_roots):
                dirs.remove(name)
            elif path.resolve() != path:
                omitted.append(path.relative_to(workspace).as_posix())
                dirs.remove(name)
        dirs.sort()
        for name in sorted(files):
            path = root / name
            relative = path.relative_to(workspace).as_posix()
            try:
                if path.resolve() != path:
                    raise ValueError('linked material')
                materials.append(relative)
            except (OSError, RuntimeError, ValueError):
                omitted.append(relative)
    return materials, sorted(omitted)

def scan_materials(workspace, directory, *, formal=False, private_roots=(), cache_home=None):
    paths, omitted = material_paths(workspace, directory, formal=formal, private_roots=private_roots)
    materials = []
    for relative in paths:
        try:
            materials.append({'path': relative, 'text': _read_material(Path(workspace) / relative, cache_home)})
        except (OSError, RuntimeError, ValueError):
            omitted.append(relative)
    return materials, sorted(omitted)


def maintenance_context(task):
    """Keep the command across answers, until a new ordinary user message."""
    origin = next((message for message in reversed(task['messages'])
                   if message['role'] == 'You' and 'question_round_id' not in message), None)
    commands = maintenance_commands(origin['text']) if origin else []
    if not commands:
        return None
    return {'origin': origin['turn_id'], 'commands': commands, **(task.get('knowledge_maintenance', {})
            if task.get('knowledge_maintenance', {}).get('origin') == origin['turn_id'] else {})}


def selected_maintenance_command(task, context):
    commands = context['commands']
    if len(commands) == 1:
        return commands[0]
    round_id = context.get('command_round')
    result = next((item for item in reversed(task.get('question_round_history', []))
                   if item['id'] == round_id and item['status'] == 'answered'), None)
    selection = result['answers'][0].get('selected', []) if result else []
    if len(selection) == 1 and type(selection[0]) is int and 0 <= selection[0] < len(commands):
        return commands[selection[0]]
    return None


def _save_context(worker, context, *, question=None):
    locate = getattr(worker.service, 'locate', None)
    owner = locate('task', worker.task_id, token=worker.service_token) if locate else worker.service
    with database_connection(owner.home) as db, db:
        db.execute('BEGIN IMMEDIATE')
        task = owner.read_task_in_transaction(db, worker.task_id)
        current = maintenance_context(task)
        if not current or current['origin'] != context['origin']:
            raise CommandError('session_changed', '知识维护轮次已切换。')
        if question is not None:
            from hostrun.conversation_questions import change_round
            change_round(task, 'start', question)
        task['knowledge_maintenance'] = context
        db.execute('UPDATE agent_tasks SET result=? WHERE task_id=?',
                   (json.dumps(task), worker.task_id))


def _resolve_term_scope(worker, task, context, event):
    active = worker.library_locations.active_pedias(task['workspace'])
    active_ids = [entry['identity'] for entry in active]
    owner, directory = context.get('owner'), context.get('directory')
    pending = context.get('scope_question')
    if pending:
        response = next((item for item in task.get('question_round_history', []) if item['id'] == pending['id']), None)
        if response is None:
            return {'status': 'waiting_for_scope'}
        if response['status'] != 'answered':
            _save_context(worker, {**context, 'cancelled': True})
            return {'status': 'cancelled'}
        for field, answer in zip(pending['fields'], response['answers'], strict=True):
            value = answer.get('custom', '').strip()
            if field == 'directory':
                directory = value
            elif answer.get('selected'):
                owner = pending['owners'][answer['selected'][0]]
            else:
                matches = [item['identity'] for item in active if value in (item['identity'], item['name'])]
                owner = matches[0] if len(matches) == 1 else None
        context.pop('scope_question')
    else:
        if not owner:
            owner = active_ids[0] if event.get('current') and len(active_ids) == 1 else event.get('owner')
            if owner not in active_ids:
                named = [item['identity'] for item in active if item['name'] == owner]
                owner = named[0] if len(named) == 1 else None
        directory = directory or event.get('directory')

    questions, fields = [], []
    if not context.get('owner') and owner not in active_ids:
        options = [f"{item['name']} ({item['identity']})" for item in active]
        questions.append({'text': '请选择目标知识库。', 'kind': 'single', 'options': options} if options
                         else {'text': '请先激活目标知识库，再输入库名。', 'kind': 'text'})
        fields.append('owner')
    else:
        context['owner'] = owner
    if isinstance(directory, str) and directory.strip():
        context['directory'] = directory.strip()
        context['formal'] = context['directory'] == '.'
    else:
        questions.append({'text': '请输入工作区内的资料目录。使用工作区正式目录请输入 .', 'kind': 'text'})
        fields.append('directory')
    if questions:
        identity = event['requestId']
        context['scope_question'] = {'id': identity, 'fields': fields, 'owners': active_ids}
        _save_context(worker, context, question={'id': identity, 'questions': questions})
        worker.events.put(('plan_changed', worker.task_id))
        return {'status': 'waiting_for_scope'}
    _save_context(worker, context)
    return {'status': 'bound', 'owner': owner, 'directory': context['directory'], 'formal': context['formal']}


def maintain_knowledge(worker, event):
    from hostrun.desktop_services.strict_delivery import review_batches
    from hostrun.desktop_services.term_review import ReviewRequired, ReviewerFailure, _check
    from hostrun.domain_operations import KnowledgeOperations
    from library.pedia import frontier_progress, hpedia
    from library.pedia.knowledge_cards import KnowledgeCardService

    task = worker.service.read_task(worker.task_id, token=worker.service_token)
    context = maintenance_context(task)
    workspace = task.get('workspace')
    if context is None or not workspace:
        raise CommandError('invalid_maintenance', '请从工作区会话发送知识维护指令。')
    locations = worker.library_locations
    if context.get('cancelled'):
        return {'status': 'cancelled'}
    command = selected_maintenance_command(task, context)
    if command is None:
        identity = event['requestId']
        _save_context(worker, {**context, 'command_round': identity}, question={
            'id': identity, 'questions': [{'kind': 'single', 'text': '请选择本轮要运行的一条指令。',
                                         'options': ['/' + name for name in context['commands']]}],
        })
        worker.events.put(('plan_changed', worker.task_id))
        return {'status': 'waiting_for_command'}
    kinds = MAINTENANCE_KINDS.get(command)
    if not kinds:
        raise CommandError('invalid_maintenance', '该知识维护指令暂不可运行。')
    context = {**context, 'command': command}
    if event['action'] == 'scope':
        active = locations.active_pedias(workspace)
        shortage = context.get('shortage', {})
        response = next((item for item in reversed(task.get('question_round_history', []))
                         if item['id'] == shortage.get('id') and item['status'] == 'answered'), None)
        selection = response['answers'][0].get('selected') if response else None
        return {'active': [{key: entry[key] for key in ('identity', 'name')} for entry in active],
                'bound_owner': context.get('owner'), 'directory': context.get('directory'),
                'command': command, 'kinds': list(kinds),
                'quantity_required': command in QUANTITY_COMMANDS, 'quantity': context.get('quantity'),
                **({'accepted_changes': shortage['changes']} if selection == [0] else {})}
    if event['action'] == 'resolve' and command in ('init-term', 'init-terms', 'update-term', 'update-terms'):
        return _resolve_term_scope(worker, task, context, event)
    if event['action'] == 'cancel':
        _save_context(worker, {**context, 'cancelled': True})
        return {'status': 'cancelled'}
    if event['action'] not in ('bind', 'review') or context.get('cancelled'):
        raise CommandError('invalid_maintenance', '知识维护已经取消或指令不可用。')
    if context.get('scope_question'):
        return {'status': 'waiting_for_scope'}
    owner = event.get('owner')
    if event['action'] == 'bind':
        active = {entry['identity'] for entry in locations.active_pedias(workspace)}
        if context.get('owner', owner) != owner or (not context.get('owner') and owner not in active):
            raise CommandError('invalid_pedia_target', '请选择一本已激活的知识库。')
        _save_context(worker, {**context, 'owner': owner})
        return {'status': 'bound', 'owner': owner}
    if command in QUANTITY_COMMANDS:
        quantity = event.get('quantity', context.get('quantity'))
        if type(quantity) is not int or quantity <= 0:
            raise CommandError('invalid_maintenance_quantity', '请指定要初建的正整数条目数。')
        if context.get('quantity', quantity) != quantity:
            raise CommandError('invalid_maintenance_quantity', '本轮初建数量已经固定。')
        context = {**context, 'quantity': quantity}
    directory = event.get('directory')
    formal = event.get('formal') is True
    if not isinstance(directory, str) or not directory.strip():
        raise CommandError('invalid_location', '请明确选择资料目录或确认扫描工作区正式目录。')
    if context.get('owner'):
        if (context['owner'] != owner or
                ('directory' in context and (context['directory'], context['formal']) != (directory, formal))):
            raise CommandError('invalid_maintenance', '知识维护目标和资料目录已经固定。')
    elif owner not in {entry['identity'] for entry in locations.active_pedias(workspace)}:
        raise CommandError('invalid_pedia_target', '请选择一本已激活的知识库。')
    if owner not in {entry['identity'] for entry in locations.catalog()}:
        raise CommandError('invalid_pedia_target', '已固定的知识库不可用。')
    current_turn = getattr(worker, '_maintenance_attempt', None) or (
        getattr(worker, 'turn', None) or {}).get('turn_id', context['origin'])
    if context.get('review_failure') and context.get('failed_turn') == current_turn and not context.get('skip_unknown_round'):
        return context['review_failure']
    context = {**context, 'owner': owner, 'directory': directory, 'formal': formal, 'reviewed': False}
    context.pop('review_failure', None)
    context.pop('failed_turn', None)
    context.pop('shortage', None)
    cards = KnowledgeCardService(worker.home, token=worker.service_token, locations=locations)
    library = KnowledgeOperations(cards, token=worker.service_token, locations=locations).library
    if command in ('init-term', 'init-terms') and not context.get('initialization_authorized'):
        round_id = context.get('confirmation_round')
        if round_id:
            answer = next((item for item in task.get('question_round_history', []) if item['id'] == round_id), None)
            if answer is None:
                return {'status': 'waiting_for_confirmation'}
            if answer['status'] != 'answered' or answer['answers'][0].get('selected') != [0]:
                _save_context(worker, {**context, 'cancelled': True})
                return {'status': 'cancelled'}
        else:
            with locations.read_pedia(owner), library.connect() as db:
                db.execute('BEGIN')
                populated = (library.query_all_in_transaction(db) or hpedia.list_questions(db)
                             or any(item['status'] != 'deleted' for item in library.query_frontiers_in_transaction(db)))
            if populated:
                identity = event['requestId']
                name = next(entry['name'] for entry in locations.catalog() if entry['identity'] == owner)
                _save_context(worker, {**context, 'confirmation_round': identity}, question={
                    'id': identity, 'questions': [{'kind': 'single',
                        'text': f'知识库「{name}」已有条目。是否使用目录「{directory}」初始化并自动写入术语？',
                        'options': ['确认开始', '取消']}],
                })
                worker.events.put(('plan_changed', worker.task_id))
                return {'status': 'waiting_for_confirmation'}
        context['initialization_authorized'] = True
    private_roots = [worker.home, *(item['path'] for item in locations.catalog())]
    if command in ('init-terms', 'init-term'):
        from hostrun.desktop_services.term_initialization import review_initialization
        return review_initialization(worker, context, task, library, private_roots, current_turn, event)
    _save_context(worker, context)
    last = next((item for item in reversed(task.get('question_round_history', []))
                 if item['id'] == context.get('omission_round')), None)
    answer = last['answers'][0].get('selected') if last else None
    if answer == [2]:
        _save_context(worker, {**context, 'cancelled': True})
        return {'status': 'cancelled'}
    materials, omitted = scan_materials(workspace, directory, formal=formal, private_roots=private_roots, cache_home=worker.home)
    if omitted and not context.get('initialization_authorized') and (answer != [1] or context.get('omitted') != omitted):
        identity = event['requestId']
        _save_context(worker, {**context, 'omitted': omitted, 'omission_round': identity}, question={
            'id': identity,
            'questions': [{'kind': 'single', 'text': '以下资料无法读取：\n' + '\n'.join(omitted),
                           'options': ['补齐后重试', '基于已读资料继续', '取消']}],
        })
        worker.events.put(('plan_changed', worker.task_id))
        return {'status': 'waiting_for_material_answer', 'omitted': omitted}
    with locations.read_pedia(owner), library.connect() as db:
        db.execute('BEGIN')
        terms = library.query_all_in_transaction(db) if 'term' in kinds or 'qna' in kinds else []
        questions = hpedia.list_questions(db) if 'qna' in kinds else []
        frontiers = [
            dict(entry, progress=frontier_progress.list_for_frontier(db, entry['frontier_id']))
            for entry in library.query_frontiers_in_transaction(db) if entry['status'] != 'deleted'
        ] if 'frontier' in kinds else []
    try:
        review_sources = [record for record in materials if record['text'].strip()] or [{'path': None, 'text': ''}]
        findings, files = [], []
        for record in review_sources:
            reviewed = review_batches(record['text'].encode('utf8'), terms, questions,
                                      lambda request: _check(worker, request), kinds=kinds, frontiers=frontiers)
            findings.extend(dict(item, path=record['path']) for item in reviewed)
            if record['path']:
                files.append(record['path'])
    except ReviewerFailure as error:
        result = {'status': 'partial_success' if files else 'failed', 'failure': error.details,
                  'files': files, 'findings': findings, 'omitted': omitted, 'failed_file': record['path']}
        _save_context(worker, {**context, 'review_failure': result, 'failed_turn': current_turn})
        return result
    except ReviewRequired as error:
        raise CommandError('review_returned', str(error)) from error
    records = {'terms': (terms, 'card_id'), 'questions': (questions, 'question_id'),
               'frontiers': (frontiers, 'frontier_id')}
    versions = {entry[key]: entry['version'] for collection, key in records.values() for entry in collection}
    progress_versions = {item['progress_id']: [entry['frontier_id'], item['version']]
                         for entry in frontiers for item in entry['progress']}
    findings = [dict(finding, evidence_id=index) for index, finding in enumerate(findings)]
    evidence = {str(finding['evidence_id']): finding for finding in findings
                if finding['item_id'] is None and finding['path'] is not None}
    outcome = ('partial_success' if omitted and files else 'failed' if omitted
               else 'findings' if findings else 'no_changes')
    _save_context(worker, {**context, 'review_outcome': outcome, 'reviewed': True, 'versions': versions, 'creation_evidence': evidence,
                           'term_evidence': {str(item['evidence_id']): item for item in findings if item['path'] and item['direction'] == 'term'},
                           'kinds': list(kinds), 'progress_versions': progress_versions})
    found_ids = {finding['item_id'] for finding in findings}
    if command == 'init-qna':
        found_ids.update(term_id for question in questions if question['question_id'] in found_ids
                         for term_id in question.get('term_ids', []))
        passages = '\n'.join(record['text'] for record in materials).casefold()
        found_ids.update(term['card_id'] for term in terms
                         if any(name.casefold() in passages for name in (term['title'], *term.get('aliases', []))))
    return {'status': 'reviewed', 'owner': owner,
            'review_outcome': outcome,
            **{name: [entry for entry in collection if entry[key] in found_ids]
               for name, (collection, key) in records.items()},
            'findings': findings,
            'files': [record['path'] for record in materials], 'omitted': omitted}
