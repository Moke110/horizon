"""Preview and commit a conversation's Knowledge changes against stable entries."""
from contextlib import contextmanager
import json
import re
import sqlite3
import time
from uuid import NAMESPACE_URL, uuid5

from hostrun.agent_service import CommandError
from hostrun.conversation_questions import change_round, validate_answer
from hostrun.desktop_services.knowledge_maintenance import QUANTITY_COMMANDS, maintenance_context
from library.pedia import hpedia
from library.pedia.database import attach_pedia, pedia_connection, pedia_execute


ENTRY_FIELDS = {
    'term': ('t', 'card_id', {'title', 'content', 'aliases', 'relations', 'validity', 'tracked', 'certainty'}),
    'qna': ('q', 'question_id', {'question', 'answer', 'term_ids', 'validity', 'tracked', 'certainty'}),
    'frontier': ('f', 'frontier_id', {'question', 'description', 'relations', 'status', 'tracked'}),
    'progress': ('', 'progress_id', {'content', 'source_ids'}),
}
FRONTIER_STATUS_LABEL = {'following': '关注中', 'paused': '已暂停', 'resolved': '已解决'}
CHOICES = ['同意修改', '不修改']
CONFLICT_PROMPT = '知识库已变更，本轮没有写入。请勿跨会话或与手动编辑同时修改同一知识库。其他修改已经停止了吗？'


def comparable(card):
    return None if card is None else {key: value for key, value in card.items()
                                     if key not in ('created_at', 'updated_at', 'resolved_at')}


class KnowledgeQuestions:
    def __init__(self, service, library, token):
        self.service = service
        self.library = library
        self.token = token

    @contextmanager
    def _transaction(self, owners, *, archive=False, permit_unavailable=False):
        locations = self.library.locations
        with pedia_connection(self.service.home, locations, archive=archive) as db, db:
            current_id = db.execute('SELECT identity FROM library_pedia.library_identity').fetchone()[0]
            aliases = {current_id: 'library_pedia'}
            for owner in sorted(set(owners) - aliases.keys()):
                schema = f'knowledge_proposal_{len(aliases)}'
                try:
                    with locations.read_pedia(owner):
                        attach_pedia(db, locations, schema)
                except CommandError:
                    if not permit_unavailable:
                        raise
                else:
                    aliases[owner] = schema
            db.execute('BEGIN IMMEDIATE')
            yield db, {owner:aliases[owner] for owner in owners if owner in aliases}

    @staticmethod
    def _target(db, aliases, owner):
        db.pedia_schema = aliases[owner]
        db.bound_pedia_id = owner

    def _read(self, db, kind, identity):
        try:
            if kind == 'term':
                return self.library.read_in_transaction(db, identity)
            if kind == 'qna':
                return hpedia.read(db, identity)
            if kind == 'progress':
                row = pedia_execute(db, "SELECT result FROM {pedia}.frontier_progress WHERE progress_id=?",
                                    (identity,)).fetchone()
                progress = json.loads(row[0]) if row else None
                return progress if progress and progress['status'] == 'active' else None
            entry = self.library.read_frontier_in_transaction(db, identity)
            return None if entry['status'] == 'deleted' else entry
        except CommandError as error:
            if error.code != 'not_found':
                raise
            return None

    def _apply(self, db, entry):
        kind, action, identity = (entry[key] for key in ('kind', 'action', 'id'))
        identity_field = ENTRY_FIELDS[kind][1]
        command = {**entry['fields'], 'schema_version': 1, 'operation_id': entry['operation_id']}
        imported = identity if action == 'create' else None
        if imported is None:
            command.update({identity_field: identity, 'expected_version': entry['before']['version']})
        now = time.time()
        if kind == 'term':
            result, _ = self.library.apply(db, action, command, token=self.token, import_id=imported)
        elif kind == 'qna':
            result = self.library.apply_question(db, action, command, now=now, import_id=imported)
        elif kind == 'progress':
            command['frontier_id'] = entry['frontier_id']
            result = self.library.apply_progress(db, action, command, now=now, import_id=imported)
        else:
            result, _ = self.library.apply_frontier(db, action, command, token=self.token, now=now, import_id=imported)
        return None if action == 'delete' else result

    def _save(self, db, task):
        db.execute('UPDATE agent_tasks SET result=? WHERE task_id=?', (json.dumps(task), task['task_id']))

    def _frontier_update_target(self, task, active):
        messages = [message for message in task.get('messages', []) if message.get('role') == 'You']
        if not messages:
            return None
        current = messages[-1]
        text = current.get('text', '')
        invocation = text
        if current.get('question_round_id'):
            history = task.get('question_round_history', [])
            if (len(messages) < 2 or not history or history[-1]['id'] != current['question_round_id']
                    or history[-1].get('knowledge_changes') or history[-1]['status'] != 'answered'):
                return None
            invocation = messages[-2].get('text', '')
            choices = history[-1]
            text = '\n'.join(value for question, answer in zip(choices['questions'], choices['answers'], strict=True)
                             for value in validate_answer(question, answer, complete=True))
        if '/get-frontier-update' not in invocation.split():
            return None
        links = re.findall(r'\]\(#horizon-card/frontier/([A-Za-z0-9_-]+)(?:/([A-Za-z0-9_-]+))?\)', text)
        ids = set(re.findall(r'(?<![A-Za-z0-9_-])f-[a-zA-Z0-9_-]+', text))
        matches = set()
        for owner in active:
            with self.library.locations.read_pedia(owner):
                for row in self.library.list_frontiers(token=self.token):
                    if row['status'] == 'deleted':
                        continue
                    fid = row['frontier_id']
                    if links:
                        matched = (fid, owner) in links or (fid, '') in links
                    elif ids:
                        matched = fid in ids
                    else:
                        matched = row['question'] in text
                    if matched:
                        matches.add((owner, fid))
        return matches.pop() if len(matches) == 1 else None

    def _commit_terms(self, task_id, round_id, changes, maintenance):
        if not isinstance(changes, list) or any(not isinstance(change, dict) for change in changes):
            raise CommandError('invalid_questions', '术语变更必须为列表。')
        owner = maintenance.get('owner')
        with self._transaction([owner]) as (db, aliases):
            self._target(db, aliases, owner)
            task = self.service.read_task_in_transaction(db, task_id)
            scope = maintenance_context(task)
            if (not scope or scope['origin'] != maintenance['origin'] or scope.get('owner') != owner
                    or scope.get('cancelled') or not scope.get('initialization_authorized') or not scope.get('reviewed')):
                raise CommandError('invalid_maintenance', '本轮尚未完成授权和复核。')
            rounds = task.setdefault('automatic_knowledge_rounds', {})
            if round_id in rounds:
                if rounds[round_id]['proposal_request'] != changes:
                    raise CommandError('invalid_questions', '提交标识已使用。')
                return rounds[round_id]['result']

            if 'through_evidence' in scope and changes and all(
                    str(change.get('evidence_id')) not in scope.get('term_evidence', {}) for change in changes):
                raise CommandError('stale_evidence', '这组证据已经处理，请读取当前批次。')

            # Connected proposals share a savepoint, including updates required by several additions.
            edges = [set() for change in changes]
            invalid = set()
            for index, change in enumerate(changes):
                dependencies = change.get('depends_on', [])
                if not isinstance(dependencies, list):
                    invalid.add(index)
                    continue
                for dep in dependencies:
                    if type(dep) is int and 0 <= dep < len(changes):
                        edges[index].add(dep)
                        edges[dep].add(index)
                        if change.get('action') == 'create' and changes[dep].get('action') == 'update':
                            continue
                    invalid.add(index)

            remaining = set(range(len(changes)))
            applied, failed = [], []
            prior = [entry for record in rounds.values() if record.get('origin') == scope['origin']
                     for entry in record['applied_knowledge_changes']]
            seen = {entry['commit_key'] for entry in prior}
            for index in range(len(changes)):
                if index not in remaining:
                    continue
                group, pending = [], [index]
                while pending:
                    member = pending.pop()
                    if member in remaining:
                        remaining.remove(member)
                        group.append(member)
                        pending.extend(edges[member])
                db.execute('SAVEPOINT term_group')
                staged = []
                try:
                    if invalid.intersection(group):
                        raise CommandError('invalid_dependency', '术语依赖无效。')
                    for member in sorted(group, key=lambda i: changes[i].get('action') != 'update'):
                        entry = self._commit_term(db, task_id, changes[member], scope, seen)
                        if entry:
                            staged.append(entry)
                            seen.add(entry['commit_key'])
                except (CommandError, sqlite3.IntegrityError) as error:
                    db.execute('ROLLBACK TO term_group')
                    seen.difference_update(entry['commit_key'] for entry in staged)
                    failed.append({'indices': sorted(group), 'reason': str(error)})
                else:
                    applied.extend(staged)
                finally:
                    db.execute('RELEASE term_group')
            result = {'status': 'partial_success' if failed and (prior or applied) else 'failed' if failed else 'applied',
                      'automatic_applied': len(applied), 'committed_count': len(prior) + len(applied),
                      'failed': failed, 'diff': '#horizon-knowledge-history'}
            result['has_more'] = scope.get('has_more', False)
            result['coverage'] = {key:len(scope.get('coverage', {}).get(key, []))
                                  for key in ('complete', 'partial', 'unread')}
            rounds[round_id] = {'id': round_id, 'origin': scope['origin'],
                                'through_evidence': scope.get('through_evidence', -1), 'proposal_request': changes,
                                'result': result, 'applied_knowledge_changes': applied}
            self._save(db, task)
            return result

    def _commit_term(self, db, task_id, change, scope, seen):
        action, fields = change.get('action'), change.get('fields')
        evidence = scope.get('term_evidence', {}).get(str(change.get('evidence_id')))
        identity = change.get('id')
        if (change.get('owner') != scope['owner'] or change.get('kind') != 'term' or action not in ('create', 'update')
                or not isinstance(fields, dict) or not fields or fields.keys() - ENTRY_FIELDS['term'][2]
                or not evidence or type(change.get('evidence_id')) is not int):
            raise CommandError('invalid_maintenance_evidence', '需要本轮已复核的术语证据。')
        from hostrun.desktop_services.term_initialization import verified_commit_evidence
        evidence = verified_commit_evidence(self.service.home, scope['origin'], evidence)
        if action == 'create':
            title = fields.get('title')
            if (not isinstance(title, str) or evidence.get('item_id') is not None
                    or title.strip().casefold() != evidence.get('term', '').strip().casefold()):
                raise CommandError('invalid_maintenance_evidence', '新增术语名称与证据不符。')
            key = 'create:' + ' '.join(title.casefold().split())
        else:
            if not isinstance(identity, str) or identity != evidence.get('item_id'):
                raise CommandError('invalid_maintenance_evidence', '修订目标与证据不符。')
            key = f"update:{identity}:{scope['versions'].get(identity)}"
        if key in seen:
            return None
        operation = uuid5(NAMESPACE_URL, f"horizon-term/{task_id}/{scope['origin']}/{key}")
        if action == 'create':
            existing = self.library.query_all_in_transaction(db)
            if any(' '.join(item['title'].casefold().split()) == key.removeprefix('create:') for item in existing):
                raise CommandError('knowledge_conflict', '同名术语已存在，请重新复核。')
            identity = f't-{operation.hex}'
        before = self._read(db, 'term', identity)
        if action == 'update' and (not before or before['version'] != scope['versions'].get(identity)):
            raise CommandError('knowledge_conflict', '复核后条目已变更。')
        entry = dict(owner=scope['owner'], id=identity, kind='term', action=action, fields=fields,
                     operation_id=str(operation), before=before)
        after = self._apply(db, entry)
        return dict(owner=scope['owner'], kind='term', id=identity, before=before, after=after,
                    commit_key=key, evidence=evidence)

    def start(self, task_id, round_id, changes, *, review=None, maintenance=None):
        self.library.authorize(self.token)
        if maintenance and maintenance.get('command') in ('init-term', 'init-terms'):
            return self._commit_terms(task_id, round_id, changes, maintenance)
        initiating = maintenance is not None and maintenance.get('command', '').startswith('init-')
        quantified = initiating and maintenance['command'] in QUANTITY_COMMANDS
        if (not isinstance(changes, list) or (not changes and not quantified)
                or any(not isinstance(item, dict) for item in changes)):
            raise CommandError('invalid_questions', 'At least one Knowledge change is required')
        task = self.service.read_task(task_id, token=self.token)
        locations = self.library.locations
        needs_archive = any(change.get('kind') == 'progress' for change in changes)
        with locations.guard:
            active = {item['identity']: item['name'] for item in locations.active_pedias(task.get('workspace'))}
            target = self._frontier_update_target(task, active) if needs_archive and maintenance is None else None
            owners = [entry.get('owner') for entry in changes] or [maintenance['owner']]
            if maintenance is not None:
                owner = maintenance.get('owner')
                target = next((item for item in locations.catalog() if item['identity'] == owner), None)
                allowed_kinds = list(maintenance.get('kinds', ['term']))
                if 'frontier' in allowed_kinds:
                    allowed_kinds.append('progress')
                if (not target or not maintenance.get('reviewed') or maintenance.get('cancelled')
                        or any(entry.get('owner') != owner or entry.get('kind') not in allowed_kinds
                               for entry in changes)):
                    raise CommandError('invalid_maintenance', '只可为已完成审核的固定知识库提交已审查类型的变更。')
                active = {owner: target['name']}
            if any(not isinstance(owner, str) or owner not in active for owner in owners):
                raise CommandError('invalid_pedia_target', 'Select an active Knowledge collection')
            with self._transaction(owners, archive=needs_archive) as (db, aliases):
                task = self.service.read_task_in_transaction(db, task_id)
                if current := task.get('question_round'):
                    if current['id'] == round_id and current.get('proposal_request') == changes:
                        return current
                    raise CommandError('invalid_questions', 'This conversation already has pending questions')
                if task.get('knowledge_conflict'):
                    followup = self._ask_conflict(task, f'{round_id}:conflict')
                    self._save(db, task)
                    return followup
                if quantified:
                    current_scope = maintenance_context(task)
                    if not current_scope or current_scope['origin'] != maintenance['origin']:
                        raise CommandError('session_changed', '知识维护轮次已切换。')
                if automatic := task.get('automatic_knowledge_rounds', {}).get(round_id):
                    if automatic['proposal_request'] != changes:
                        raise CommandError('invalid_questions', 'Knowledge proposal identity already used')
                    return automatic['result']
                entries, questions = [], []
                automatic_entries, dependent_entries = [], []
                question_indices = {}
                targets = set()
                new_titles = set()
                used_evidence = set()
                frontier_baselines = {}
                db.execute('SAVEPOINT proposal')
                for index, change in enumerate(changes):
                    owner, kind, action = (change.get(key) for key in ('owner', 'kind', 'action'))
                    fields = change.get('fields', {})
                    source_update = maintenance is None and kind == 'progress' and action == 'create'
                    if source_update and (owner, change.get('frontier_id')) != target:
                        raise CommandError('invalid_questions', '请在当前前沿检索指令中选择唯一目标。')
                    permitted_extra = {'test_data'} if source_update else set()
                    if (not isinstance(kind, str) or kind not in ENTRY_FIELDS or action not in ('create','update','delete')
                            or not isinstance(fields, dict) or fields.keys() - ENTRY_FIELDS[kind][2] - permitted_extra
                            or (action == 'delete' and fields)):
                        raise CommandError('invalid_questions', 'Invalid Knowledge change fields')
                    if source_update and (not fields.get('source_ids') or type(fields.get('test_data', False)) is not bool):
                        raise CommandError('invalid_questions', '前沿新进展需要已登记的报道来源。')
                    if kind == 'progress' and maintenance is None and not source_update:
                        raise CommandError('invalid_questions', '前沿进展需要经过固定范围审查。')
                    if (maintenance is not None and kind == 'frontier' and action == 'update'
                            and fields.keys() & {'status', 'tracked'} and len(fields) != 1):
                        raise CommandError('invalid_questions', '请将前沿状态或追踪变更单独提交审批。')
                    dependencies = change.get('depends_on', [])
                    if ('depends_on' in change and (not initiating or action != 'create' or kind == 'progress'
                            or not isinstance(dependencies, list) or not dependencies
                            or any(type(dep) is not int or not 0 <= dep < len(changes)
                                   or changes[dep].get('action') != 'update' for dep in dependencies))):
                        raise CommandError('invalid_questions', 'Dependent additions must name existing-entry updates')
                    if initiating and action == 'create' and kind != 'progress':
                        evidence_id = change.get('evidence_id')
                        finding = (maintenance.get('creation_evidence', {}).get(str(evidence_id))
                                   if type(evidence_id) is int else None)
                        title = fields.get('title' if kind == 'term' else 'question')
                        if (not finding or finding['direction'] != kind or not isinstance(title, str)
                                or (kind == 'term' and title.strip().casefold() != finding['term'].strip().casefold())):
                            raise CommandError('invalid_maintenance_evidence', '新增条目必须引用本轮对应类型的审核依据。')
                        distinct_title = (kind, ' '.join(title.casefold().split()))
                        evidence_key = (kind, finding['path'], finding['quote'], finding.get('term'))
                        if distinct_title in new_titles or evidence_key in used_evidence:
                            continue
                        new_titles.add(distinct_title)
                        used_evidence.add(evidence_key)
                    self._target(db, aliases, owner)
                    operation = uuid5(NAMESPACE_URL, f'horizon-knowledge/{round_id}/{index}')
                    identity = change.get('id')
                    if action == 'create':
                        identity = str(operation) if kind == 'progress' else f'{ENTRY_FIELDS[kind][0]}-{operation.hex}'
                    if not isinstance(identity, str) or not identity or (owner, identity) in targets:
                        raise CommandError('invalid_questions', 'Each Knowledge entry must appear once')
                    targets.add((owner, identity))
                    before = self._read(db, kind, identity)
                    if (maintenance is not None and kind != 'progress' and action != 'create' and
                            (before is None or before.get('version') != maintenance['versions'].get(identity))):
                        raise CommandError('knowledge_conflict', '审核后条目已变更，请重新审核。')
                    if (action == 'create') != (before is None):
                        raise CommandError('knowledge_conflict', 'Read the current Knowledge entry before proposing changes')
                    entry = dict(owner=owner, id=identity, kind=kind, action=action, fields=fields,
                                 operation_id=str(operation), before=before)
                    if kind == 'frontier':
                        frontier_baselines.setdefault((owner, identity), before)
                    if kind == 'progress':
                        frontier_id = change.get('frontier_id')
                        if not isinstance(frontier_id, str):
                            raise CommandError('invalid_questions', '前沿进展需要一个前沿标识。')
                        key = (owner, frontier_id)
                        if key not in frontier_baselines:
                            frontier_baselines[key] = self._read(db, 'frontier', frontier_id)
                        frontier = frontier_baselines[key]
                        if not frontier:
                            raise CommandError('knowledge_conflict', '所选前沿已不可用。')
                        if maintenance is not None:
                            parent_changed = frontier['version'] != maintenance['versions'].get(frontier_id)
                            progress_changed = action != 'create' and (before is None or
                                maintenance['progress_versions'].get(identity) != [frontier_id, before['version']])
                            if parent_changed or progress_changed:
                                raise CommandError('knowledge_conflict', '审核后前沿或进展已变更，请重新审核。')
                        entry.update(frontier_id=frontier_id, frontier_before=frontier)
                    after = self._apply(db, entry)
                    entry['after'] = after
                    preview = before or after
                    label = preview.get('title') or preview.get('question') or identity
                    if kind == 'progress':
                        label = f"{entry['frontier_before']['question']} · 进展"
                    if kind == 'frontier' and action == 'update' and before['status'] != after['status']:
                        before_status = FRONTIER_STATUS_LABEL[before['status']]
                        after_status = FRONTIER_STATUS_LABEL[after['status']]
                        label += f' · {before_status} → {after_status}'
                    comparison = {'before': before, 'after': after}
                    if initiating and action == 'create' and kind != 'progress':
                        if dependencies:
                            dependent_entries.append((entry, dependencies))
                        else:
                            automatic_entries.append(entry)
                    else:
                        question_indices[index] = len(questions)
                        questions.append(dict(text=f'{active[owner]} · {label}', kind='single', options=CHOICES,
                                              comparison=comparison))
                        entries.append(entry)
                for entry, dependencies in dependent_entries:
                    indices = sorted({question_indices[dep] for dep in dependencies})
                    entry['requires_approval'] = indices
                    for index in indices:
                        questions[index].setdefault('related_comparisons', []).append(
                            {'before': None, 'after': entry['after']})
                    entries.append(entry)
                db.execute('ROLLBACK TO proposal')
                db.execute('RELEASE proposal')
                if quantified:
                    quantity = maintenance.get('quantity')
                    if type(quantity) is not int or quantity <= 0:
                        raise CommandError('invalid_maintenance_quantity', '请指定要初建的正整数条目数。')
                    count = len(automatic_entries) + len(dependent_entries)
                    if current_scope.get('quantity_completed') and count:
                        raise CommandError('invalid_maintenance', '本轮新增已提交；可以继续修订已有条目的提案。')
                    if count > quantity:
                        raise CommandError('invalid_maintenance_quantity', f'本轮最多初建 {quantity} 条。')
                    shortage = current_scope.get('shortage', {})
                    response = next((item for item in reversed(task.get('question_round_history', []))
                                     if item['id'] == shortage.get('id') and item['status'] == 'answered'), None)
                    selection = response['answers'][0].get('selected') if response else None
                    if selection == [2]:
                        current_scope['cancelled'] = True
                        task['knowledge_maintenance'] = current_scope
                        self._save(db, task)
                        return {'status': 'cancelled'}
                    if not current_scope.get('quantity_completed') and (
                            selection == [1] or (selection == [0] and shortage.get('changes') != changes)):
                        return {'status': 'retry_materials'}
                    if count < quantity and not current_scope.get('quantity_completed') and selection != [0]:
                        result = change_round(task, 'start', dict(
                            id=round_id, questions=[dict(kind='single',
                                text=f'计划初建 {quantity} 条，现有资料支持 {count} 条，缺少 {quantity - count} 条。',
                                options=['接受较少条目', '补资料后再审查', '取消'])]))
                        result.update(proposal_request=changes, status='waiting_for_quantity_answer')
                        current_scope['shortage'] = {'id': round_id, 'changes': changes}
                        task['knowledge_maintenance'] = current_scope
                        self._save(db, task)
                        return result
        receipt = review(questions) if review is not None else None
        with self._transaction(owners, archive=needs_archive) as (db, aliases):
            task = self.service.read_task_in_transaction(db, task_id)
            if task.get('knowledge_conflict'):
                raise CommandError('knowledge_conflict', 'The Knowledge situation changed during review')
            for entry in [*entries, *automatic_entries]:
                self._target(db, aliases, entry['owner'])
                if (self._read(db, entry['kind'], entry['id']) != entry['before'] or
                        not self._progress_parent_matches(db, entry)):
                    raise CommandError('knowledge_conflict', 'The Knowledge proposal changed during review')
            applied = self._apply_validated(db, automatic_entries, aliases)
            if questions:
                result = change_round(task, 'start', dict(id=round_id, questions=questions))
                result.update(knowledge_changes=entries, proposal_request=changes)
            else:
                result = {'status': 'applied', 'id': round_id}
            if quantified:
                scope = maintenance_context(task)
                if (not scope or scope['origin'] != maintenance['origin'] or
                        scope.get('quantity_completed') != current_scope.get('quantity_completed')):
                    raise CommandError('session_changed', '知识维护轮次已切换。')
                task['knowledge_maintenance'] = {**scope, 'quantity_completed': True}
            if applied:
                result['automatic_applied'] = len(applied)
            if applied or quantified:
                task.setdefault('automatic_knowledge_rounds', {})[round_id] = {
                    'id': round_id, 'proposal_request': changes, 'result': result,
                    'applied_knowledge_changes': applied,
                }
            if maintenance is not None:
                result['maintenance_owner'] = maintenance['owner']
            if receipt is not None:
                result['strict_review'] = receipt
            self._save(db, task)
            return result

    def _progress_parent_matches(self, db, entry):
        return (entry['kind'] != 'progress' or
                self._read(db, 'frontier', entry['frontier_id']) == entry['frontier_before'])

    def submit(self, command):
        task_id = command.get('task_id')
        pending = self.service.question_round(task_id, token=self.token)
        if not pending or 'knowledge_changes' not in pending:
            if pending and pending.get('conflict_retry'):
                return self.service.begin_turn(command, token=self.token, on_begin=self._confirm_conflict)
            return self.service.begin_turn(command, token=self.token)
        owners = [entry['owner'] for entry in pending['knowledge_changes']]
        needs_archive = any(entry['kind'] == 'progress' for entry in pending['knowledge_changes'])
        locations = self.library.locations
        with locations.guard:
            task = self.service.read_task(task_id, token=self.token)
            active = {item['identity'] for item in locations.active_pedias(task.get('workspace'))}
            if pending.get('maintenance_owner'):
                active = {item['identity'] for item in locations.catalog()
                          if item['identity'] == pending['maintenance_owner']}
            current_owners = [owner for owner in owners if owner in active]
            try:
                with self._transaction(current_owners, archive=needs_archive, permit_unavailable=True) as (db, aliases):
                    return self.service.begin_turn(command, token=self.token, connection=db,
                        on_begin=lambda db, turn: self._commit_changes(db, turn, aliases))
            except (OSError, sqlite3.Error) as error:
                raise CommandError('knowledge_write_failed', 'Knowledge transaction could not be completed') from error

    @staticmethod
    def _ask_conflict(task, identity):
        result = change_round(task, 'start', {'id':identity,'questions':[
            {'text':CONFLICT_PROMPT, 'kind':'single', 'options':['已停止', '仍在修改']}]})
        result['conflict_retry'] = True
        return result

    def _commit_changes(self, db, turn, aliases):
        task = self.service.read_task_in_transaction(db, turn['task_id'])
        round_data = task['question_round_history'][-1]
        if 'knowledge_changes' not in round_data:
            raise CommandError('invalid_questions', 'Question round changed')
        entries = round_data['knowledge_changes']
        approval = {index for index, answer in enumerate(round_data['answers'])
                    if answer.get('selected') == [0]}
        approved = [entry for index, entry in enumerate(entries)
                    if approval.issuperset(entry.get('requires_approval', [index]))]
        db.execute('SAVEPOINT authorization')
        try:
            applied = self._apply_validated(db, approved, aliases)
        except (CommandError, sqlite3.IntegrityError) as error:
            db.execute('ROLLBACK TO authorization')
            task['knowledge_conflict'] = True
            self._ask_conflict(task, f"{round_data['id']}:conflict")
            turn['knowledge_resolution'] = {'status':'conflict','message':str(error)}
        else:
            round_data['applied_knowledge_changes'] = applied
            feedback = [answer['custom'] for answer in round_data['answers'] if answer.get('custom')]
            turn['knowledge_resolution'] = {'status':'answered', 'applied':len(applied), 'revise':bool(feedback)}
        db.execute('RELEASE authorization')
        self._save(db, task)

    def _apply_validated(self, db, approved, aliases):
        applied = []
        for entry in approved:
            owner, kind, identity = (entry[key] for key in ('owner','kind','id'))
            if owner not in aliases:
                raise CommandError('knowledge_conflict', 'Knowledge collection is no longer active')
            self._target(db, aliases, owner)
            current = self._read(db, kind, identity)
            if entry['before'] != current or not self._progress_parent_matches(db, entry):
                raise CommandError('knowledge_conflict', f'Knowledge entry changed: {identity}')
            if kind != 'progress' and current is None and pedia_execute(db, 'SELECT 1 FROM {pedia}.hpedia_identities WHERE body=?',
                                                  (identity[2:],)).fetchone():
                raise CommandError('knowledge_conflict', f'Knowledge entry identity was used: {identity}')
        for entry in approved:
            self._target(db, aliases, entry['owner'])
            after = self._apply(db, entry)
            if comparable(after) != comparable(entry['after']):
                raise CommandError('knowledge_conflict', 'The approved Knowledge preview changed')
            applied.append({key:entry[key] for key in ('owner','kind','id','before')} | {'after':after})
        return applied

    def _confirm_conflict(self, db, turn):
        task = self.service.read_task_in_transaction(db, turn['task_id'])
        result = task['question_round_history'][-1]
        stopped = result['answers'][0].get('selected') == [0]
        if stopped:
            task.pop('knowledge_conflict', None)
        else:
            self._ask_conflict(task, f"{result['id']}:retry")
        self._save(db, task)
        turn['knowledge_resolution'] = {'status':'ready_to_reread' if stopped else 'waiting_for_stop'}
