"""Agent-owned persistent commands and queries for authenticated desktop clients."""
import hmac
import json
import sqlite3
import os
import time
import uuid
from hostrun import role_communication
from contextlib import contextmanager
from pathlib import Path


class CommandError(ValueError):
    """Stable application error code; message is diagnostic text."""
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def validate_precision(value):
    if value not in ('casual', 'serious', 'strict'):
        raise CommandError('invalid_command', '会话精准度无效。')
    return value


def saved_precision(record, default='serious'):
    if 'precision' in record:
        return record['precision']
    if type(record.get('serious_mode')) is bool:
        return 'strict' if record['serious_mode'] else 'casual'
    return default


def workspace_fields(directory, first_message, session_id):
    import re
    workspace = Path(directory).resolve()
    if not workspace.is_dir():
        raise CommandError('invalid_workspace', '请选择工作区目录。')
    title = re.sub(r'[^\w-]+', '-', first_message[:32]).strip('-_') or 'session'
    return {'workspace': str(workspace), 'cache_directory': title + '-' + session_id[:8]}


def prepare_session_cache(task):
    if not task.get('workspace'):
        return
    if saved_precision(task) == 'strict':
        from cache.task_cache import strict_staging_root
        directory = strict_staging_root(task['workspace'], task.get('storage_task_id', task['task_id'])) / 'cache'
    else:
        base = Path(task['workspace'])
        root = base / '.horizon' / 'cache' if task.get('workspace_storage') else base / '.horizon-agent'
        directory = root / task['cache_directory']
    if directory.resolve() != directory:
        raise CommandError('invalid_cache_path', '工作区缓存路径不可用。')
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise CommandError('invalid_cache_path', '无法创建工作区会话缓存。') from error


def desktop_home():
    from common import application_home

    return application_home()


class AgentService:
    def __init__(self, home, *, token, transaction_observer=None):
        if not isinstance(token, str) or not token:
            raise ValueError('A launch token is required')
        self._token = token
        self._transaction_observer = transaction_observer or (lambda phase: None)
        self.home = Path(home)
        self._database = self.home / 'horizon.sqlite3'
        with self._connect() as db:
            self.initialize_database(db)

    @staticmethod
    def initialize_database(db):
        """Initialize/migrate schema on the caller's already-owned connection."""
        db.executescript('''
                CREATE TABLE IF NOT EXISTS agent_tasks (
                    task_id TEXT PRIMARY KEY, result TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS agent_turns (turn_id TEXT PRIMARY KEY, task_id TEXT NOT NULL, result TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS agent_trace (
                    sequence INTEGER PRIMARY KEY, turn_id TEXT NOT NULL, event TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS agent_trace_turn ON agent_trace(turn_id);
                CREATE TABLE IF NOT EXISTS agent_children (
                    child_id TEXT PRIMARY KEY, task_id TEXT NOT NULL, result TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS agent_operations (
                    operation_id TEXT PRIMARY KEY, request TEXT NOT NULL, result TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS agent_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    operation_id TEXT UNIQUE NOT NULL, event TEXT NOT NULL);
            ''')

        from automation.agent_scheduling import initialize as initialize_scheduling
        initialize_scheduling(db)

        from library.pedia.hpedia import migrate_legacy_themes
        db.execute('BEGIN IMMEDIATE')
        migrate_legacy_themes(db)
        precisions = {}
        for task_id, encoded in db.execute('SELECT task_id,result FROM agent_tasks').fetchall():
            task = json.loads(encoded)
            precisions[task_id] = saved_precision(task, "casual")
            if 'session_id' not in task or 'precision' not in task:
                task.setdefault('session_id', str(uuid.uuid4()))
                task['precision'] = precisions[task_id]
                task.pop('serious_mode', None)
                db.execute('UPDATE agent_tasks SET result=? WHERE task_id=?', (json.dumps(task), task_id))
        for turn_id, task_id, encoded in db.execute(
                "SELECT turn_id,task_id,result FROM agent_turns WHERE json_type(result,'$.precision') IS NULL"):
            turn = json.loads(encoded)
            turn['precision'] = saved_precision(turn, precisions.get(task_id, 'serious'))
            db.execute('UPDATE agent_turns SET result=? WHERE turn_id=?', (json.dumps(turn), turn_id))

    @contextmanager
    def _connect(self):
        from hostrun.managed_database import database_connection
        with database_connection(self.home) as db:
            with db:
                yield db

    def _authorize(self, token):
        if not isinstance(token, str) or not hmac.compare_digest(token, self._token):
            raise PermissionError('Unauthorized desktop command')

    def create_task(self, command, *, token):
        self._authorize(token)
        if not isinstance(command, dict):
            raise CommandError('invalid_command', 'Command must be an object')
        if type(command.get('schema_version')) is not int or command['schema_version'] != 1:
            raise CommandError('unsupported_schema', 'Unsupported schema_version')
        operation = command.get('operation_id')
        title = command.get('title')
        if not isinstance(operation, str) or not operation.strip():
            raise CommandError('invalid_command', 'operation_id is required')
        if not isinstance(title, str) or not title.strip():
            raise CommandError('invalid_command', 'title is required')
        request = json.dumps(command, sort_keys=True)
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT request, result FROM agent_operations WHERE operation_id=?', (operation,)).fetchone()
            if existing:
                if existing[0] != request:
                    raise CommandError('operation_conflict', 'operation_id conflicts with a previous command')
                return json.loads(existing[1])
            result = self._insert_task(db, operation, title)
            db.execute('INSERT INTO agent_operations VALUES (?, ?, ?)', (operation, request, json.dumps(result)))
            self._transaction_observer('before_commit')
        self._transaction_observer('after_commit')
        return result

    @staticmethod
    def _insert_task(db, operation, title, precision='serious'):
        task_id = str(uuid.uuid4())
        result = {'schema_version': 1, 'operation_id': operation, 'task_id': task_id,
                  'entity_id': task_id, 'session_id': str(uuid.uuid4()), 'version': 1, 'title': title, 'messages': [], 'precision': precision}
        encoded = json.dumps(result)
        db.execute('INSERT INTO agent_tasks VALUES (?, ?)', (task_id, encoded))
        event = {'schema_version': 1, 'type': 'agent.task_created', 'task_id': task_id, 'operation_id': operation}
        db.execute('INSERT INTO agent_events(operation_id,event) VALUES (?, ?)', (operation, json.dumps(event)))
        return result

    def schedule_command(self, command, *, token):
        from automation.agent_scheduling import command as execute
        return execute(self, command, token=token)

    def list_schedules(self, *, token):
        from automation.agent_scheduling import list_schedules
        return list_schedules(self, token=token)

    def list_tasks(self, *, token):
        self._authorize(token)
        with self._connect() as db:
            tasks = [json.loads(row[0]) for row in db.execute('SELECT result FROM agent_tasks ORDER BY rowid DESC')]
            for task in tasks:
                task['precision'] = saved_precision(task)
                self._project_todos(task)
            return tasks

    def _project_todos(self, task):
        todos = self._session_todos(task)
        if todos is not None:
            task['todos'] = todos
        return task

    def _session_todos(self, task):
        path = self.home / 'agent' / 'pi' / 'todos.sqlite'
        if path.is_file():
            from contextlib import closing
            with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='plan'").fetchone():
                    row = db.execute('SELECT items FROM plan WHERE session=?', (task['session_id'],)).fetchone()
                    if row:
                        return json.loads(row[0])
        return task.get('todos')

    def set_archived(self, task_id, workspace, archived, *, stop=False, token):
        self._authorize(token)
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            task = self.read_task_in_transaction(db, task_id)
            if not workspace or task.get('workspace') != workspace:
                raise CommandError('wrong_workspace', '会话属于其他工作区')
            turns = [json.loads(row[0]) for row in db.execute(
                'SELECT result FROM agent_turns WHERE task_id=?', (task_id,))]
            active = [turn for turn in turns if turn['status'] == 'running']
            reviewing = any(item.get('review_id') and item['status'] != 'done' for item in (self._session_todos(task) or []))
            if archived and (active or reviewing) and not stop:
                raise CommandError('archive_confirmation', '请确认停止并归档，或继续运行。')
            if archived:
                for turn in active:
                    turn.update(status='cancelled', version=turn['version'] + 1)
                    db.execute('UPDATE agent_turns SET result=? WHERE turn_id=?', (json.dumps(turn), turn['turn_id']))
                for child_id, encoded in db.execute('SELECT child_id,result FROM agent_children WHERE task_id=?', (task_id,)).fetchall():
                    child = json.loads(encoded)
                    if child['status'] == 'running':
                        child.update(status='cancelled', version=child['version'] + 1)
                        db.execute('UPDATE agent_children SET result=? WHERE child_id=?', (json.dumps(child), child_id))
            task['archived'] = archived
            db.execute('UPDATE agent_tasks SET result=? WHERE task_id=?', (json.dumps(task), task_id))

    def set_precision(self, task_id, precision, *, token):
        self._authorize(token)
        validate_precision(precision)
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            task = self.read_task_in_transaction(db, task_id)
            task['precision'] = precision
            task.pop('serious_mode', None)
            # A presentation setting does not advance the conversation input version.
            db.execute('UPDATE agent_tasks SET result=? WHERE task_id=?', (json.dumps(task), task_id))

    @classmethod
    def read_task_in_transaction(cls, db, task_id):
        """Read one committed task on a caller's open transaction."""
        if not isinstance(task_id, str) or not task_id.strip():
            raise CommandError('not_found', 'Unknown task_id')
        # A caller can open the shared database before Agent initializes it.
        if db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='agent_tasks'").fetchone() is None:
            raise CommandError('not_found', 'Unknown task_id')
        row = db.execute('SELECT result FROM agent_tasks WHERE task_id=?', (task_id,)).fetchone()
        if row is None:
            raise CommandError('not_found', 'Unknown task_id')
        return json.loads(row[0])

    @classmethod
    def read_turn_in_transaction(cls, db, turn_id):
        """Read one committed turn on a caller's open transaction."""
        if not isinstance(turn_id, str) or not turn_id.strip():
            raise CommandError('not_found', 'Unknown turn_id')
        row = db.execute('SELECT result FROM agent_turns WHERE turn_id=?', (turn_id,)).fetchone()
        if row is None:
            raise CommandError('not_found', 'Unknown turn_id')
        return json.loads(row[0])

    def read_task(self, task_id, *, token):
        """Read one committed task without exposing another task's messages."""
        self._authorize(token)
        with self._connect() as db:
            task = self.read_task_in_transaction(db, task_id)
            return self._project_todos(task)

    def read_turn(self, turn_id, *, token):
        """Read one committed turn; callers project only the fields they own."""
        self._authorize(token)
        with self._connect() as db:
            return self.read_turn_in_transaction(db, turn_id)

    def events(self, *, token):
        self._authorize(token)
        with self._connect() as db:
            return [json.loads(row[0]) for row in db.execute('SELECT event FROM agent_events ORDER BY sequence')]

    def append_message(self, command, *, token):
        self._authorize(token)
        if not isinstance(command, dict):
            raise CommandError('invalid_command', 'Command must be an object')
        if type(command.get('schema_version')) is not int or command['schema_version'] != 1:
            raise CommandError('unsupported_schema', 'Unsupported schema_version')
        operation = command.get('operation_id')
        if not isinstance(operation, str) or not operation.strip():
            raise CommandError('invalid_command', 'operation_id is required')
        if not isinstance(command.get('task_id'), str) or not command['task_id'].strip():
            raise CommandError('invalid_command', 'task_id is required')
        if command.get('role') not in ('You', 'Horizon') or not isinstance(command.get('text'), str):
            raise CommandError('invalid_command', 'Invalid message')
        request = json.dumps(command, sort_keys=True)
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT request,result FROM agent_operations WHERE operation_id=?', (operation,)).fetchone()
            if existing:
                if existing[0] != request:
                    raise CommandError('operation_conflict', 'operation_id conflicts with a previous command')
                return json.loads(existing[1])
            row = db.execute('SELECT result FROM agent_tasks WHERE task_id=?', (command.get('task_id'),)).fetchone()
            if row is None:
                raise CommandError('not_found', 'Unknown task_id')
            result = json.loads(row[0])
            expected = command.get('expected_version')
            if type(expected) is not int or expected != result['version']:
                raise CommandError('version_conflict', 'expected_version conflicts with current task version')
            if not result['messages'] and command['role'] == 'You':
                result['title'] = command['text'][:24]
            result['last_activity'] = time.time_ns() // 1_000_000
            result['messages'].append({'role': command['role'], 'text': command['text']})
            result['version'] += 1
            result['operation_id'] = operation
            encoded = json.dumps(result)
            db.execute('UPDATE agent_tasks SET result=? WHERE task_id=?', (encoded, result['task_id']))
            db.execute('INSERT INTO agent_operations VALUES (?,?,?)', (operation, request, encoded))
            event = {'schema_version': 1, 'type': 'agent.message_added', 'task_id': result['task_id'], 'operation_id': operation}
            db.execute('INSERT INTO agent_events(operation_id,event) VALUES (?,?)', (operation, json.dumps(event)))
            self._transaction_observer('before_commit')
        self._transaction_observer('after_commit')
        return result

    def list_children(self, task_id, *, token):
        self._authorize(token)
        if not isinstance(task_id, str):
            raise CommandError('invalid_command', 'task_id is required')
        with self._connect() as db:
            return [json.loads(row[0]) for row in db.execute('SELECT result FROM agent_children WHERE task_id=? ORDER BY rowid', (task_id,))]

    def start_child(self, command, *, token):
        return self._child_command(command, token=token, finishing=False)

    def attempt_child(self, command, *, token):
        return self._child_command(command, token=token, finishing=True, attempting=True)

    def finish_child(self, command, *, token):
        return self._child_command(command, token=token, finishing=True)

    def _child_command(self, command, *, token, finishing, attempting=False):
        self._authorize(token)
        if not isinstance(command, dict):
            raise CommandError('invalid_command', 'Command must be an object')
        if type(command.get('schema_version')) is not int or command['schema_version'] != 1:
            raise CommandError('unsupported_schema', 'Unsupported schema_version')
        operation = command.get('operation_id')
        if not isinstance(operation, str) or not operation.strip():
            raise CommandError('invalid_command', 'operation_id is required')
        identity = command.get('child_id' if finishing else 'task_id')
        if not isinstance(identity, str) or not identity:
            raise CommandError('invalid_command', 'Entity identity is required')
        if attempting:
            if not isinstance(command.get('snapshots'), dict):
                raise CommandError('invalid_command', 'snapshots required')
        elif finishing:
            if command.get('status') not in ('succeeded', 'failed'):
                raise CommandError('invalid_command', 'Invalid child status')
            if 'candidate' in command and type(command['candidate']) is not bool:
                raise CommandError('invalid_command', 'Invalid candidate flag')
            for field in ('result', 'error'):
                value = command.get(field, '')
                if not isinstance(value, str) or len(value) > 100000:
                    raise CommandError('invalid_command', 'Child result exceeds bounded context')
        else:
            roles = self._business_children()
            if command.get('role') not in roles:
                raise CommandError('invalid_command', 'Unsupported child role')
            text = command.get('input_text')
            if not isinstance(text, str) or not text.strip() or len(text) > 16000:
                raise CommandError('invalid_command', 'Child input must be bounded text')
            if command['role'] in self._business_children():
                envelope = role_communication.assignment(text)
                role_communication.validate_assignment(command['role'], envelope)
        request = json.dumps({'action':'attempt_child' if attempting else 'finish_child' if finishing else 'start_child','command':command},sort_keys=True)
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            previous = db.execute('SELECT request,result FROM agent_operations WHERE operation_id=?',(operation,)).fetchone()
            if previous:
                if previous[0] != request:
                    raise CommandError('operation_conflict', 'operation_id conflicts with a previous command')
                return json.loads(previous[1])
            if finishing:
                row = db.execute('SELECT result FROM agent_children WHERE child_id=?',(identity,)).fetchone()
                if not row:
                    raise CommandError('not_found', 'Unknown child_id')
                result = json.loads(row[0])
                parent_turns = [json.loads(r[0]) for r in db.execute('SELECT result FROM agent_turns WHERE task_id=?',(result['task_id'],))]
                if result['role'] not in self._business_children():
                    raise CommandError('invalid_command', 'Retired role cannot execute or deliver')
                if any(t['input_version'] == result['input_version'] and t['status'] != 'running' for t in parent_turns):
                    raise CommandError('version_conflict','Parent execution is not running')
                if type(command.get('expected_version')) is not int or command['expected_version'] != result['version']:
                    raise CommandError('version_conflict', 'expected_version conflicts with child version')
                if result['status'] != 'running':
                    raise CommandError('version_conflict', 'Child already completed')
                if attempting:
                    result.setdefault('attempts', []).append({'operation_id':operation,'snapshots':command['snapshots']})
                    result['snapshots'] = command['snapshots']
                    result['operation_id'] = operation
                    event_type = 'agent.child_attempted'
                else:
                    result.update(status=command['status'], result=command.get('result',''), error=command.get('error',''),failure=command.get('failure'),version=result['version']+1,operation_id=operation)
                    if result['role'] in self._business_children() and command['status'] == 'succeeded':
                        envelope = role_communication.assignment(result['input_text'])
                        role_communication.validate_child_delivery(result['role'], envelope, command.get('instances', []))
                        role_communication.record_child_delivery(db, result['role'], envelope, command.get('instances', []), identity)
                    if 'candidate' in command:
                        if command['candidate'] and result['role'] != 'char-executor':
                            raise CommandError('invalid_command', 'Only Executor may submit a candidate')
                        result['candidate'] = command['candidate']
                    for field in ('task_acceptance', 'context_percent'):
                        if field in command and result['role'] == 'char-executor':
                            result[field] = command[field]
                    if 'instances' in command:
                        result['instances'] = command['instances']
                    event_type = 'agent.child_finished'
            else:
                row = db.execute('SELECT result FROM agent_tasks WHERE task_id=?',(identity,)).fetchone()
                if not row:
                    raise CommandError('not_found', 'Unknown task_id')
                parent = json.loads(row[0])
                if type(command.get('input_version')) is not int or command['input_version'] != parent['version']:
                    raise CommandError('version_conflict', 'input_version conflicts with current task version')
                if any(json.loads(r[0])['status'] != 'running' for r in db.execute('SELECT result FROM agent_turns WHERE task_id=?',(identity,)) if json.loads(r[0])['input_version'] == command['input_version']):
                    raise CommandError('version_conflict','Parent execution is not running')
                child_id = str(uuid.uuid4())
                result = {'schema_version':1,'operation_id':operation,'entity_id':child_id,'child_id':child_id,
                          'task_id':identity,'session_id':str(uuid.uuid4()),'parent_session_id':parent['session_id'],
                          'start_operation_id':operation,'role':command['role'],'input_text':command['input_text'],'input_version':command['input_version'],'snapshots':command.get('snapshots',{}),
                          'status':'running','result':'','error':'','artifact_ref':'agent-child:'+child_id,'version':1}
                event_type = 'agent.child_started'
            encoded = json.dumps(result)
            db.execute('INSERT INTO agent_children VALUES(?,?,?) ON CONFLICT(child_id) DO UPDATE SET result=excluded.result', (result['child_id'],result['task_id'],encoded))
            db.execute('INSERT INTO agent_operations VALUES(?,?,?)',(operation,request,encoded))
            event = {'schema_version':1,'type':event_type,'operation_id':operation,'task_id':result['task_id'],'child_id':result['child_id']}
            db.execute('INSERT INTO agent_events(operation_id,event) VALUES(?,?)',(operation,json.dumps(event)))
            self._transaction_observer('before_commit')
        self._transaction_observer('after_commit')
        return result


    @staticmethod
    def _business_children():
        return role_communication.contract()['roles'].keys() - {'char-main'}

    def list_turns(self, task_id=None, *, token):
        self._authorize(token)
        with self._connect() as db:
            rows = db.execute('SELECT result FROM agent_turns ORDER BY rowid') if task_id is None else db.execute('SELECT result FROM agent_turns WHERE task_id=? ORDER BY rowid',(task_id,))
            return [json.loads(row[0]) for row in rows]

    def append_trace(self, turn_id, event, *, parent=None, token):
        self._authorize(token)
        fields = ('type', 'toolCallId', 'name', 'input', 'output', 'isError')
        record = {key: event[key] for key in fields if key in event}
        record.update(turn_id=turn_id, parent=parent, at=time.time_ns() // 1_000_000)
        with self._connect() as db:
            row = db.execute('INSERT INTO agent_trace(turn_id,event) VALUES(?,?)',
                             (turn_id, json.dumps(record, ensure_ascii=False)))
            return {**record, 'sequence': row.lastrowid}

    def list_trace(self, task_id, *, token):
        self._authorize(token)
        with self._connect() as db:
            rows = db.execute('SELECT e.sequence,e.event FROM agent_trace e JOIN agent_turns t '
                              'ON t.turn_id=e.turn_id WHERE t.task_id=? ORDER BY e.sequence', (task_id,))
            return [{**json.loads(event), 'sequence': seq} for seq, event in rows]

    def recoverable_turns(self, *, token):
        return [turn for turn in self.list_turns(token=token) if turn['status'] == 'running']

    def question_round(self, task_id, *, token):
        self._authorize(token)
        with self._connect() as db:
            return self.read_task_in_transaction(db, task_id).get('question_round')

    def change_questions(self, task_id, action, fields, *, token):
        self._authorize(token)
        from .conversation_questions import change_round

        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            task = self.read_task_in_transaction(db, task_id)
            result = change_round(task, action, fields)
            db.execute('UPDATE agent_tasks SET result=? WHERE task_id=?',
                       (json.dumps(task), task_id))
            return result

    def begin_turn(self, command, *, token, connection=None, on_begin=None):
        return self._turn_command(command, token=token, action='begin', connection=connection, on_begin=on_begin)

    def commit_turn(self, command, *, token):
        return self._turn_command(command, token=token, action='commit')

    def transition_turn(self, command, *, token):
        return self._turn_command(command, token=token, action='transition')

    def attempt_turn(self, command, *, token):
        return self._turn_command(command, token=token, action='attempt')

    @contextmanager
    def while_turn_running(self, turn_id, expected_version, *, token):
        """Serialize a short owner-side publication with durable turn transitions."""
        self._authorize(token)
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            current = self.read_turn_in_transaction(db, turn_id)
            if current['status'] != 'running' or current['version'] != expected_version:
                raise CommandError('turn_stopped', '本轮已停止，未交付工作区文件。')
            yield

    def _turn_command(self, command, *, token, action, connection=None, on_begin=None):
        from contextlib import nullcontext

        self._authorize(token)
        if not isinstance(command, dict) or type(command.get('schema_version')) is not int or command['schema_version'] != 1:
            raise CommandError('invalid_command', 'Invalid command schema')
        operation = command.get('operation_id')
        if not isinstance(operation, str) or not operation.strip():
            raise CommandError('invalid_command', 'operation_id is required')
        request = json.dumps({'action':action,'turn_command':command}, sort_keys=True)
        with (self._connect() if connection is None else nullcontext(connection)) as db:
            if connection is None:
                db.execute('BEGIN IMMEDIATE')
            previous = db.execute('SELECT request,result FROM agent_operations WHERE operation_id=?',(operation,)).fetchone()
            if previous:
                if previous[0] != request: raise CommandError('operation_conflict','operation_id conflicts')
                return json.loads(previous[1])
            if action == 'begin':
                turn = self._begin_turn(db, command, operation)
                if on_begin is not None:
                    on_begin(db, turn)
            else:
                row = db.execute('SELECT result FROM agent_turns WHERE turn_id=?',(command.get('turn_id'),)).fetchone()
                if not row: raise CommandError('not_found','Unknown turn')
                turn = json.loads(row[0])
                if action != 'transition' and turn['status'] != 'running': raise CommandError('version_conflict','Turn already finished')
                if action == 'transition':
                    if type(command.get('expected_version')) is not int or command['expected_version'] != turn['version']: raise CommandError('version_conflict','Turn version changed')
                    operation_action = command.get('action')
                    allowed = {'pause':('running',), 'resume':('paused','recovery_required','failed'), 'cancel':('running','paused','recovery_required','failed')}
                    if operation_action not in allowed or turn['status'] not in allowed[operation_action]: raise CommandError('version_conflict','Invalid lifecycle transition')
                    if operation_action == 'resume':
                        siblings = [json.loads(r[0]) for r in db.execute('SELECT result FROM agent_turns WHERE task_id=?',(turn['task_id'],))]
                        task = json.loads(db.execute('SELECT result FROM agent_tasks WHERE task_id=?',(turn['task_id'],)).fetchone()[0])
                        if task['version'] != turn['input_version'] or any(t['turn_id'] != turn['turn_id'] and (t['input_version'] > turn['input_version'] or t['status'] not in ('completed','cancelled')) for t in siblings):
                            raise CommandError('unfinished_turn','This turn cannot resume after a later or concurrent turn; abandon it instead')
                    turn['status'] = {'pause':'paused','resume':'running','cancel':'cancelled'}[operation_action]
                    turn['version'] += 1
                    if operation_action == 'resume':
                        for child_id, encoded_child in db.execute('SELECT child_id,result FROM agent_children WHERE task_id=?',(turn['task_id'],)).fetchall():
                            child = json.loads(encoded_child)
                            if child['input_version'] == turn['input_version'] and child['status'] == 'failed':
                                child.update(status='running',version=child['version']+1)
                                db.execute('UPDATE agent_children SET result=? WHERE child_id=?',(json.dumps(child),child_id))
                    if operation_action == 'cancel':
                        for child_id, encoded_child in db.execute('SELECT child_id,result FROM agent_children WHERE task_id=?',(turn['task_id'],)).fetchall():
                            child = json.loads(encoded_child)
                            if child['input_version'] == turn['input_version'] and child['status'] == 'running':
                                child.update(status='cancelled',version=child['version']+1)
                                db.execute('UPDATE agent_children SET result=? WHERE child_id=?',(json.dumps(child),child_id))
                elif action == 'attempt':
                    snapshots = command.get('snapshots')
                    if not isinstance(snapshots,dict): raise CommandError('invalid_command','snapshots required')
                    turn['attempts'].append({'operation_id':operation,'snapshots':snapshots})
                else:
                    if type(command.get('expected_version')) is not int or command['expected_version'] != turn['version']: raise CommandError('version_conflict','Turn version changed')
                    status = command.get('status')
                    if status not in ('completed','failed','recovery_required','cancelled'): raise CommandError('invalid_command','Invalid turn status')
                    result,error = command.get('result',''),command.get('error','')
                    if not isinstance(result,str) or not isinstance(error,str): raise CommandError('invalid_command','Invalid turn result')
                    failure = command.get('failure')
                    if failure is not None and (not isinstance(failure,dict) or failure.get('category') not in ('authentication','configuration','quota','transient','permanent','cancelled')):
                        raise CommandError('invalid_command','Invalid failure category')
                    turn.update(status=status,result=result,error=error,failure=failure,version=turn['version']+1)
                    if status == 'completed':
                        task = json.loads(db.execute('SELECT result FROM agent_tasks WHERE task_id=?',(turn['task_id'],)).fetchone()[0])
                        task['last_activity'] = time.time_ns() // 1_000_000
                        message = {'role':'Horizon','text':result,'turn_id':turn['turn_id']}
                        if 'pedia_updates' in command:
                            updates = command['pedia_updates']
                            if (turn.get('precision') != 'strict' or not isinstance(updates, list)
                                    or any(not isinstance(record, dict) for record in updates)):
                                raise CommandError('invalid_command', 'Invalid Pedia delivery records')
                            message['pedia_updates'] = updates
                        task['messages'].append(message)
                        task['version'] += 1
                        db.execute('UPDATE agent_tasks SET result=? WHERE task_id=?',(json.dumps(task),task['task_id']))
            self._persist_turn(db, turn, operation, request, action=action)
            self._transaction_observer('before_commit')
        self._transaction_observer('after_commit')
        return turn

    @staticmethod
    def _begin_turn(db, command, operation):
        text = command.get('text')
        if 'question_round_id' not in command and (not isinstance(text, str) or not text.strip()):
            raise CommandError('invalid_command', 'text is required')
        if command.get('draft') is True and command.get('task_id') is None and 'question_round_id' not in command:
            task = AgentService._insert_task(db, str(uuid.uuid4()), text[:24], validate_precision(saved_precision(command)))
            if 'workspace' in command:
                task.update(workspace_fields(command['workspace'], text, task['session_id']))
                if command.get('workspace_storage') is True:
                    task['workspace_storage'] = True
        else:
            row = db.execute('SELECT result FROM agent_tasks WHERE task_id=?',(command.get('task_id'),)).fetchone()
            if not row: raise CommandError('not_found','Unknown task')
            task = json.loads(row[0])
        if task.get('archived'): raise CommandError('archived', '请先恢复此会话。')
        if type(command.get('expected_version')) is not int or command['expected_version'] != task['version']: raise CommandError('version_conflict','Task version changed')
        active = [json.loads(r[0]) for r in db.execute('SELECT result FROM agent_turns WHERE task_id=?',(task['task_id'],))]
        if any(t['status'] not in ('completed','cancelled') for t in active): raise CommandError('unfinished_turn','Continue or abandon the unfinished turn before sending another message')
        if 'question_round_id' in command:
            from .conversation_questions import answer_round
            text = answer_round(task, command['question_round_id'])
        task['last_activity'] = time.time_ns() // 1_000_000
        if not task['messages']: task['title'] = text[:24]
        message = {'role':'You','text':text,'turn_id':operation}
        if 'question_round_id' in command:
            message['question_round_id'] = command['question_round_id']
        task['messages'].append(message)
        task['version'] += 1
        turn = {'schema_version':1,'turn_id':operation,'operation_id':operation,'entity_id':operation,'task_id':task['task_id'],'session_id':task['session_id'],'input_version':task['version'],'version':1,'status':'running','text':text,'precision':saved_precision(task),'started_at':time.time_ns() // 1_000_000,'result':'','error':'','attempts':[]}
        if task.get('workspace'):
            turn.update(workspace=task['workspace'], cache_directory=task['cache_directory'])
            if task.get('workspace_storage'):
                turn['workspace_storage'] = True
            if task.get('storage_task_id'):
                turn['storage_task_id'] = task['storage_task_id']
        if command.get('attachments'):
            import re
            digest = command['attachments']
            if not isinstance(digest,str) or not re.fullmatch('[a-f0-9]{64}',digest):
                raise CommandError('invalid_attachment','Invalid file manifest')
            turn['attachments'] = digest
        prepare_session_cache(task)
        db.execute('UPDATE agent_tasks SET result=? WHERE task_id=?',(json.dumps(task),task['task_id']))
        return turn

    @staticmethod
    def _persist_turn(db, turn, operation, request, *, action):
        turn['operation_id'] = operation
        turn['entity_id'] = turn['turn_id']
        encoded = json.dumps(turn)
        db.execute('INSERT INTO agent_turns VALUES(?,?,?) ON CONFLICT(turn_id) DO UPDATE SET result=excluded.result',(turn['turn_id'],turn['task_id'],encoded))
        db.execute('INSERT INTO agent_operations VALUES(?,?,?)',(operation,request,encoded))
        db.execute('INSERT INTO agent_events(operation_id,event) VALUES(?,?)',(operation,json.dumps({'schema_version':1,'type':'agent.turn_'+action,'task_id':turn['task_id'],'turn_id':turn['turn_id'],'operation_id':operation})))
