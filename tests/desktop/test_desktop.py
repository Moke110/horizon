import io
import queue
import threading
from pathlib import Path
import pytest
from hostrun.desktop_worker import DesktopWorker


def worker(tmp_path):
    app = DesktopWorker()
    app.home = tmp_path
    app.resolved = {'code': str(tmp_path)}
    app.events, app.answers = queue.Queue(), queue.Queue()
    app.closed = False
    app.cancelled = threading.Event()
    app.process = None
    return app


def test_console_answers_and_eof(tmp_path):
    app = worker(tmp_path)
    app.answers.put('yes')
    assert app.read('question') == 'yes'
    assert app.events.get() == ('prompt', 'question')
    app.answers.put(None)
    with pytest.raises(EOFError): app.read()
    app.closed = True
    with pytest.raises(EOFError): app.read()


def test_agent_stream_and_completion(tmp_path, monkeypatch):
    from hostrun import desktop_worker as module
    app = worker(tmp_path)
    monkeypatch.setattr(module.embedded_agent, 'argv', lambda *a, **kw: ['node', 'agent'])
    class Process:
        stdout = io.StringIO('invalid\n{"type":"text","text":"你好"}\n')
        stderr = io.StringIO('')
        def wait(self): return 0
    monkeypatch.setattr(module.subprocess, 'Popen', lambda *a, **kw: Process())
    app.run_agent('hello')
    assert app.events.get() == ('agent', {'type': 'text', 'text': '你好'})
    assert app.events.get() == ('done', None)
    assert app.process is None


def test_agent_failure_always_completes(tmp_path, monkeypatch):
    from hostrun import desktop_worker as module
    app = worker(tmp_path)
    def fail(*a, **kw): raise RuntimeError('missing model')
    monkeypatch.setattr(module.embedded_agent, 'argv', fail)
    app.run_agent('hello')
    assert app.events.get() == ('agent', {'type': 'error', 'message': 'missing model'})
    assert app.events.get() == ('done', None)


def test_cancel_stops_active_process(tmp_path):
    app = worker(tmp_path)
    class Process:
        stopped = False
        def poll(self): return None
        def terminate(self): self.stopped = True
    app.process = Process()
    app.stop()
    assert app.cancelled.is_set() and app.process.stopped


def test_desktop_boots_with_stable_home_without_legacy_install(tmp_path, monkeypatch):
    from hostrun import desktop
    import sys
    home = tmp_path / 'data'
    monkeypatch.setenv('HORIZON_HOME', str(home))
    monkeypatch.setattr(sys, 'argv', ['desktop', '--code', str(tmp_path / 'code'), '--archive', str(tmp_path / 'archive')])
    monkeypatch.setattr(desktop.desktop_processes, 'install', lambda: None)
    observed = []
    monkeypatch.setattr(desktop, 'serve', observed.append)
    def forbidden(*a, **kw):
        raise AssertionError('legacy install must not run')
    monkeypatch.setattr(desktop.console, 'install', forbidden)
    desktop.main()
    assert observed[0]['runtime'] == str(home)
    assert not (home / 'install').exists()


@pytest.mark.parametrize('supplied,authorized', [('wrong', False), ('launch-token', True)])
def test_bridge_socket_authentication_before_commands(supplied, authorized):
    import socket
    from hostrun.desktop_bridge import authenticate
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        with socket.create_connection(listener.getsockname()) as client:
            client.sendall((supplied + '\n{"action":"new"}\n').encode())
            connection, _ = listener.accept()
            with connection, connection.makefile('r', encoding='utf-8') as incoming:
                if authorized:
                    authenticate(incoming, 'launch-token')
                    assert incoming.readline() == '{"action":"new"}\n'
                else:
                    with pytest.raises(PermissionError):
                        authenticate(incoming, 'launch-token')


@pytest.mark.parametrize('complete_during_exit', [False, True])
def test_authenticated_bridge_replayed_send_runs_model_once(tmp_path, monkeypatch, complete_during_exit):
    import json
    import socket
    from hostrun import desktop_bridge as bridge
    from hostrun.agent_service import AgentService
    monkeypatch.setenv('HORIZON_HOME', str(tmp_path))
    monkeypatch.setattr(bridge.desktop_runtime, 'executable', lambda code: Path('electron'))
    monkeypatch.setattr(bridge.embedded_agent, 'runtime', lambda *a, **k: {'model': 'test', 'provider': 'test', 'configured': True})
    def hard_exit(code):
        events = [json.loads(line) for line in (tmp_path / 'diagnostics/events.jsonl').read_text(encoding='utf-8').splitlines()]
        if failures: raise failures[0]
        assert events[-1]['event'] == 'desktop_exit'
        assert events[-1]['status'] == 'explicit_exit'
        assert events[-1]['exit_code'] == code
    monkeypatch.setattr(bridge.os, '_exit', hard_exit)
    finished = threading.Event()
    failures = []
    calls = []
    workers = []
    stops = []
    monkeypatch.setattr(DesktopWorker, 'stop', lambda self: stops.append(True))
    transition = AgentService.transition_turn
    def racing_transition(self, command, **kwargs):
        if complete_during_exit and command.get('turn_id') == 'exit-pending' and command.get('action') == 'pause':
            self.commit_turn({'schema_version':1,'operation_id':'race-complete','turn_id':'exit-pending','expected_version':command['expected_version'],'status':'completed','result':'finished at exit'}, **kwargs)
        return transition(self, command, **kwargs)
    monkeypatch.setattr(AgentService, 'transition_turn', racing_transition)
    query_started, query_release = threading.Event(), threading.Event()
    query_calls = []
    def discover(*a, **kw):
        query_calls.append(kw)
        query_started.set()
        assert query_release.wait(3)
    monkeypatch.setattr(bridge.embedded_agent, 'discover_and_configure', discover)
    def run_model(self, task, session_id, history):
        workers.append(self)
        calls.append((task, session_id, history))
        self.events.put(('agent', {'type': 'text', 'text': 'Answer'}))
        self.events.put(('done', None))
    monkeypatch.setattr(DesktopWorker, 'run_agent', run_model)
    def client(env):
        try:
            with socket.create_connection(('127.0.0.1', int(env['HORIZON_DESKTOP_PORT'])), timeout=5) as sock:
                sock.sendall((env['HORIZON_DESKTOP_TOKEN'] + '\n').encode())
                with sock.makefile('r', encoding='utf-8') as incoming:
                    def send(command): sock.sendall((json.dumps(command) + '\n').encode())
                    def wait_state(predicate):
                        while True:
                            event = json.loads(incoming.readline())
                            if event['kind'] == 'state' and predicate(event['data']): return event['data']
                    wait_state(lambda state: True)
                    send({'action':'feishu_status'})
                    while True:
                        adapter = json.loads(incoming.readline())
                        if adapter['kind'] == 'feishu_adapter':
                            break
                    assert adapter['data']['installation']['status'] == 'missing'
                    assert adapter['data']['credentials'] == 'unconfigured'
                    assert adapter['data']['checks']['binding'] == 'pending'
                    send({'action':'feishu_configure', 'app_id':'wrong', 'secret':'redaction-marker'})
                    while True:
                        adapter_error = json.loads(incoming.readline())
                        if adapter_error['kind'] == 'feishu_adapter_error':
                            break
                    assert adapter_error['data']['code'] == 'lark_credential_input'
                    assert 'redaction-marker' not in json.dumps(adapter_error)
                    send({'action':'export_diagnostics'})
                    while True:
                        diagnostic_event=json.loads(incoming.readline())
                        if diagnostic_event['kind']=='notice':
                            assert '诊断报告已导出' in diagnostic_event['data']
                            assert list((tmp_path/'diagnostics'/'reports').glob('*/summary.md'))
                            break
                    send({'action': 'configure', 'provider': 'test', 'key': 'secret'})
                    assert query_started.wait(2)
                    send({'action': 'configure', 'provider': 'test', 'key': 'second'})
                    send({'action': 'new', 'operation_id': 'create'})
                    during = wait_state(lambda state: state['current'] == -1 and state['configuring'])
                    assert during['chats'] == []
                    assert during['configuring']
                    assert len(query_calls) == 1
                    query_release.set()
                    wait_state(lambda state: not state['configuring'])
                    send({'action': 'select_workspace', 'path': str(tmp_path)})
                    wait_state(lambda state: state.get('workspace') == str(tmp_path))
                    for invalid in ({'action': 'send', 'text': 'Rejected'}, {'action': 'send', 'operation_id': 'stale', 'expected_version': 0, 'text': 'Rejected'},
                                    {'action': 'send', 'operation_id': 'moved', 'expected_version': 1, 'workspace': str(tmp_path / 'other'), 'text': 'Rejected'}):
                        send(invalid)
                        refreshed = wait_state(lambda state: True)
                        assert refreshed['chats'] == []
                        error = json.loads(incoming.readline())
                        while error['kind'] != 'command_error':
                            error = json.loads(incoming.readline())
                        assert error['kind'] == 'command_error'
                        assert error['data']['code'] in ('invalid_command', 'version_conflict', 'session_changed')
                    command = {'action': 'send', 'operation_id': 'send', 'draft': True, 'workspace': str(tmp_path), 'task_id': None, 'expected_version': 1, 'text': 'Hello'}
                    send(command)
                    saved = wait_state(lambda state: not state['busy'] and state['chats'] and len(state['chats'][0]['messages']) == 2)
                    send(command)
                    wait_state(lambda state: not state['busy'])
                    send({'action': 'send', 'operation_id': 'followup', 'expected_version': 3, 'text': 'Continue'})
                    wait_state(lambda state: not state['busy'] and len(state['chats'][0]['messages']) == 4)
                    original_id = saved['chats'][0]['task_id']
                    send({'action': 'new', 'operation_id': 'create-second'})
                    second = wait_state(lambda state: state['current'] == -1)
                    assert len(second['chats']) == 1
                    send({'action': 'new', 'operation_id': 'create'})
                    replayed = wait_state(lambda state: state['current'] == -1)
                    assert [chat['task_id'] for chat in replayed['chats']] == [original_id]
                    other = tmp_path / 'second-workspace'
                    other.mkdir()
                    send({'action': 'select_workspace', 'path': str(other)})
                    grouped = wait_state(lambda state: state['workspace'] == str(other))
                    assert grouped['workspace_sessions'][str(tmp_path)][0]['task_id'] == original_id
                    assert grouped['workspace_sessions'][str(other)] == []
                    send({'action': 'archive_session', 'workspace': str(tmp_path), 'task_id': original_id})
                    wait_state(lambda s: s['workspace_sessions'][str(tmp_path)][0]['archived'])
                    send({'action': 'restore_session', 'workspace': str(tmp_path), 'task_id': original_id})
                    wait_state(lambda s: not s['workspace_sessions'][str(tmp_path)][0]['archived'])
                    send({'action': 'select', 'workspace': str(tmp_path), 'task_id': original_id})
                    wait_state(lambda s: s['workspace'] == str(tmp_path) and s['current'] == 0)
                    send({'action': 'new', 'workspace': str(other)})
                    wait_state(lambda s: s['workspace'] == str(other) and s['current'] == -1)
                    send({'action': 'remove_workspace', 'path': str(tmp_path)})
                    wait_state(lambda s: str(tmp_path) not in s['workspaces'])
                    send({'action': 'select_workspace', 'path': str(tmp_path)})
                    reopened = wait_state(lambda s: s['workspace'] == str(tmp_path))
                    assert reopened['chats'][0]['task_id'] == original_id
                    named = tmp_path / 'named-workspace'
                    named.mkdir()
                    send({'action': 'create_workspace', 'path': str(named), 'name': 'Research desk',
                          'active_pedia_ids': [], 'operation_id': 'new-workspace'})
                    created = wait_state(lambda s: s['workspace'] == str(named))
                    assert created['workspace_names'] == {str(named): 'Research desk'}
                    assert created['workspace_sessions'][str(named)] == []
                    send({'action': 'select_workspace', 'path': str(tmp_path)})
                    wait_state(lambda s: s['workspace'] == str(tmp_path))
                    owner=AgentService(tmp_path / '.horizon',token='test-control')
                    active=owner.list_tasks(token='test-control')[-1]
                    historical=owner.create_task({'schema_version':1,'operation_id':'historical','title':'old'},token='test-control')
                    old=owner.begin_turn({'schema_version':1,'operation_id':'old','task_id':historical['task_id'],'expected_version':1,'text':'old'},token='test-control')
                    owner.transition_turn({'schema_version':1,'operation_id':'pause-old','turn_id':'old','expected_version':1,'action':'pause'},token='test-control')
                    running=owner.begin_turn({'schema_version':1,'operation_id':'exit-pending','task_id':active['task_id'],'expected_version':active['version'],'text':'pending work'},token='test-control')
                    workers[-1].turn=running
                    workers[-1].busy=True
                    before=len(stops)
                    send({'action':'cancel_turn','turn_id':'old','operation_id':'cancel-old'})
                    wait_state(lambda state: True)
                    assert owner.list_turns(historical['task_id'],token='test-control')[0]['status']=='cancelled'
                    assert len(stops)==before
                    send({'action':'exit'})
                    while True:
                        event=json.loads(incoming.readline())
                        if event['kind']=='exit_ready': break
                    assert owner.list_turns(active['task_id'],token='test-control')[-1]['status']==('completed' if complete_during_exit else 'paused')
                    assert not owner.recoverable_turns(token='test-control')
        except BaseException as exc:
            failures.append(exc)
        finally:
            finished.set()
    class Gui:
        returncode = 0
        def __init__(self, *args, env, **kwargs):
            threading.Thread(target=client, args=(env,), daemon=True).start()
        def poll(self): return 0 if finished.is_set() else None
    monkeypatch.setattr(bridge.desktop_processes, 'GuiProcess', Gui)
    bridge.serve({'code': str(tmp_path), 'runtime': str(tmp_path)})
    assert not failures
    assert len(calls) == 2
    assert calls[0][0] == 'Hello'
    assert calls[0][1] == calls[1][1]
    assert calls[1][0] == 'Continue'
    assert calls[0][2] == []
    assert calls[1][2] == [{'role': 'You', 'text': 'Hello'}, {'role': 'Horizon', 'text': 'Answer'}]
    assert not AgentService(tmp_path, token='new-launch').list_tasks(token='new-launch')
    reopened = AgentService(tmp_path / '.horizon', token='new-launch')
    assert sorted(len(task['messages']) for task in reopened.list_tasks(token='new-launch')) == [1, 6 if complete_during_exit else 5]


def test_child_handoff_persists_success_and_failure(tmp_path, monkeypatch):
    from hostrun.agent_service import AgentService
    from hostrun import desktop_worker as module
    app = worker(tmp_path)
    app.service = AgentService(tmp_path, token='launch')
    app.service_token = 'launch'
    task = app.service.create_task({'schema_version':1,'operation_id':'parent','title':'parent'}, token='launch')
    app.task_id = task['task_id']
    app.input_version = task['version']
    monkeypatch.setattr(module.embedded_agent, 'argv', lambda *a, **kw: ['node', 'child'])
    class Process:
        stdout = io.StringIO('{"type":"final","text":"verified"}\n')
        stderr = io.StringIO('')
        def wait(self): return 0
        def poll(self): return 0
    monkeypatch.setattr(module.subprocess, 'Popen', lambda *a, **kw: Process())
    first = app.delegate({'requestId':'one','role':'char-executor','input':'Read contract'})
    assert first['status'] == 'succeeded' and first['result'] == 'verified'
    assert first['artifact_ref'].startswith('agent-child:')
    def fail(*a, **kw): raise RuntimeError('spawn failed')
    monkeypatch.setattr(module.subprocess, 'Popen', fail)
    second = app.delegate({'requestId':'two','role':'char-reviewer','input':'Summarize'})
    assert second['status'] == 'failed'
    assert app.delegate({'requestId':'one','role':'char-executor','input':'Read contract'}) == first
    restored = AgentService(tmp_path, token='new')
    assert len(restored.list_children(task['task_id'], token='new')) == 2


def test_child_empty_result_is_failed_and_retains_prior_results(tmp_path, monkeypatch):
    from hostrun.agent_service import AgentService
    from hostrun import desktop_worker as module
    app = worker(tmp_path)
    app.service = AgentService(tmp_path, token='launch'); app.service_token = 'launch'
    task = app.service.create_task({'schema_version':1,'operation_id':'parent','title':'parent'}, token='launch')
    app.task_id, app.input_version = task['task_id'], task['version']
    monkeypatch.setattr(module.embedded_agent, 'argv', lambda *a, **kw: ['node'])
    class Process:
        stdout = io.StringIO(''); stderr = io.StringIO('')
        def wait(self): return 0
        def poll(self): return 0
    monkeypatch.setattr(module.subprocess, 'Popen', lambda *a, **kw: Process())
    result = app.delegate({'requestId':'empty','role':'char-executor','input':'read'})
    assert result['status'] == 'failed'
    with pytest.raises(ValueError): app.delegate({'requestId':'bad','role':'keeper','input':'write'})
    assert len(app.service.list_children(app.task_id, token='launch')) == 1


def test_child_tool_ids_are_scoped_to_parent_turn(tmp_path, monkeypatch):
    from hostrun.agent_service import AgentService
    from hostrun import desktop_worker as module
    app = worker(tmp_path)
    app.service = AgentService(tmp_path, token='launch'); app.service_token = 'launch'
    task = app.service.create_task({'schema_version':1,'operation_id':'parent','title':'parent'}, token='launch')
    app.task_id, app.input_version = task['task_id'], task['version']
    monkeypatch.setattr(module.embedded_agent, 'argv', lambda *a, **kw: ['node'])
    class Process:
        def __init__(self):
            self.stdout = io.StringIO('{"type":"final","text":"result"}\n'); self.stderr = io.StringIO('')
        def wait(self): return 0
        def poll(self): return 0
    monkeypatch.setattr(module.subprocess, 'Popen', lambda *a, **kw: Process())
    event = {'requestId':'call_0','role':'char-executor','input':'read'}
    first = app.delegate(event)
    assert app.delegate(event) == first
    task = app.service.append_message({'schema_version':1,'operation_id':'next-turn','task_id':app.task_id,'expected_version':task['version'],'role':'You','text':'again'}, token='launch')
    app.input_version = task['version']
    second = app.delegate(event)
    assert second['child_id'] != first['child_id']
    assert app.delegate(event) == second
    assert len(app.service.list_children(app.task_id, token='launch')) == 2


def test_worker_always_reaps_process_when_turn_commit_fails(tmp_path, monkeypatch):
    import uuid
    from hostrun import desktop_worker as module
    app = worker(tmp_path)
    app.task_id = str(uuid.uuid4()); app.turn = {'turn_id':'t','version':1}
    app.service_token = 's'; app.version_provider = lambda: {}
    class Service:
        def attempt_turn(self,*a,**kw): pass
        def commit_turn(self,*a,**kw): raise OSError('database unavailable')
    app.service = Service()
    class BrokenStream:
        def __iter__(self): raise OSError('pipe failed')
    class Process:
        stdout = BrokenStream(); stderr = io.StringIO(''); stopped = False; waited = False
        def poll(self): return 0 if self.stopped else None
        def terminate(self): self.stopped = True
        def wait(self,timeout=None): self.waited = True; return 0
    process=Process()
    monkeypatch.setattr(module.embedded_agent,'argv',lambda *a,**kw:['node'])
    monkeypatch.setattr(module.subprocess,'Popen',lambda *a,**kw:process)
    app.run_agent('task')
    assert process.stopped and process.waited and app.process is None
    assert any(kind=='done' for kind,data in list(app.events.queue))


def test_model_failure_details_survive_restart_and_manual_continue(tmp_path, monkeypatch):
    import uuid,json
    from hostrun import desktop_worker as module
    from hostrun.agent_service import AgentService
    app=worker(tmp_path);app.service=AgentService(tmp_path,token='s');app.service_token='s'
    task=app.service.create_task({'schema_version':1,'operation_id':'p','title':'p'},token='s')
    app.turn=app.service.begin_turn({'schema_version':1,'operation_id':'t','task_id':task['task_id'],'expected_version':1,'text':'work'},token='s')
    app.task_id=task['task_id'];app.input_version=2;app.version_provider=lambda:{}
    monkeypatch.setattr(module.embedded_agent,'argv',lambda *a,**kw:['node'])
    class Process:
        def __init__(self,event,code): self.stdout=io.StringIO(json.dumps(event)+'\n');self.stderr=io.StringIO('');self.code=code
        def wait(self,timeout=None):return self.code
        def poll(self):return self.code
    monkeypatch.setattr(module.subprocess,'Popen',lambda *a,**kw:Process({'type':'error','category':'authentication','retryable':False,'attempts':1,'message':'Check API key'},1))
    app.run_agent('work',app.turn['session_id'])
    reopened=AgentService(tmp_path,token='new')
    failed=reopened.list_turns(token='new')[0]
    assert failed['status']=='recovery_required' and failed['failure']['category']=='authentication'
    assert len(reopened.list_tasks(token='new')[0]['messages'])==1
    app.turn=app.service.transition_turn({'schema_version':1,'operation_id':'resume','turn_id':'t','expected_version':failed['version'],'action':'resume'},token='s')
    monkeypatch.setattr(module.subprocess,'Popen',lambda *a,**kw:Process({'type':'final','text':'Recovered'},0))
    app.run_agent('work',app.turn['session_id'])
    assert reopened.list_turns(token='new')[0]['status']=='completed'
    assert len(reopened.list_tasks(token='new')[0]['messages'])==2


def test_manual_continue_replays_successful_child_and_retries_failed_child(tmp_path, monkeypatch):
    import json
    from hostrun import desktop_worker as module
    from hostrun.agent_service import AgentService
    app = worker(tmp_path)
    app.service = AgentService(tmp_path, token='s'); app.service_token = 's'
    task = app.service.create_task({'schema_version':1,'operation_id':'parent','title':'work'}, token='s')
    app.task_id = task['task_id']
    app.turn = app.service.begin_turn({'schema_version':1,'operation_id':'turn','task_id':app.task_id,'expected_version':1,'text':'two tasks'}, token='s')
    app.input_version = 2
    monkeypatch.setattr(module.embedded_agent, 'argv', lambda *a, **kw: ['node'])
    spawned = []
    class Process:
        def __init__(self, event, code):
            self.stdout = io.StringIO(json.dumps(event)+'\n'); self.stderr = io.StringIO(''); self.code = code
        def wait(self, timeout=None): return self.code
        def poll(self): return self.code
    responses = iter([({'type':'final','text':'first committed'},0),
                      ({'type':'error','category':'quota','message':'Quota exhausted','attempts':1,'retryable':False},1),
                      ({'type':'final','text':'second recovered'},0)])
    def spawn(*a, **kw):
        spawned.append(a)
        return Process(*next(responses))
    monkeypatch.setattr(module.subprocess, 'Popen', spawn)
    first_call = {'requestId':'entry-1:call-0','role':'char-executor','input':'first'}
    second_call = {'requestId':'entry-2:call-0','role':'char-executor','input':'second'}
    first = app.delegate(first_call)
    failed = app.delegate(second_call)
    assert failed['status'] == 'failed' and failed['failure']['category'] == 'quota'
    turn = app.service.commit_turn({'schema_version':1,'operation_id':'interrupted','turn_id':'turn','expected_version':app.turn['version'],'status':'recovery_required','result':'','error':'Quota exhausted'}, token='s')
    app.service = AgentService(tmp_path, token='s')
    app.turn = app.service.transition_turn({'schema_version':1,'operation_id':'continue','turn_id':'turn','expected_version':turn['version'],'action':'resume'}, token='s')
    assert app.delegate(first_call) == first
    recovered = app.delegate(second_call)
    assert recovered['child_id'] == failed['child_id'] and recovered['status'] == 'succeeded'
    assert len(spawned) == 3
    assert len(app.service.list_children(app.task_id, token='s')) == 2
    assert len(app.service.list_tasks(token='s')[0]['messages']) == 1

def test_missing_model_configuration_persists_failure_for_trace(tmp_path):
    from hostrun.agent_service import AgentService
    app = worker(tmp_path)
    app.resolved['code'] = str(Path(__file__).resolve().parents[2])
    app.service = AgentService(tmp_path, token='s')
    app.service_token = 's'
    task = app.service.create_task({'schema_version':1,'operation_id':'create','title':'missing config'},token='s')
    app.task_id = task['task_id']
    app.turn = app.service.begin_turn({'schema_version':1,'operation_id':'missing-turn','task_id':app.task_id,'expected_version':task['version'],'text':'missing config'},token='s')
    app.run_agent('missing config', app.turn['session_id'])
    saved = AgentService(tmp_path, token='s').list_turns(app.task_id,token='s')[-1]
    assert saved['status'] == 'recovery_required'
    assert saved['failure'] == {'category':'configuration','retryable':False,'attempts':0,'message':'请在 Horizon 初始化流程中配置模型 API Key'}

def test_selected_conversation_survives_background_schedule_insertion(tmp_path):
    from hostrun.agent_service import AgentService
    from hostrun.desktop_bridge import task_snapshot
    service=AgentService(tmp_path,token='s')
    old=service.create_task({'schema_version':1,'operation_id':'old','title':'Old run'},token='s')
    service.append_message({'schema_version':1,'operation_id':'result','task_id':old['task_id'],'expected_version':old['version'],'role':'Horizon','text':'old result'},token='s')
    service.create_task({'schema_version':1,'operation_id':'new','title':'New run'},token='s')
    chats,current=task_snapshot(service,old['task_id'],token='s')
    assert chats[current]['task_id']==old['task_id']
    assert chats[current]['messages'][-1]['text']=='old result'


@pytest.mark.parametrize('role', ['editor', 'keeper', 'development_reader', 'development_summarizer', 'char-main'])
def test_retired_roles_cannot_be_dispatched_from_desktop(tmp_path, role):
    app = worker(tmp_path)
    with pytest.raises(ValueError, match='Unsupported child role'):
        app._delegate({'requestId': 'retired', 'role': role, 'input': 'review'})


def test_desktop_turn_exposes_retriever_catalog_without_configuration(tmp_path, monkeypatch):
    import json
    from hostrun import desktop_worker as module
    from information_sources.registry import configure_source, toggle_source

    app = worker(tmp_path)
    app.turn = {"turn_id": "test-turn"}
    app._attempt = lambda turn: None
    monkeypatch.setenv("BRAVE_API_KEY", "environment-test-secret")
    configure_source(tmp_path, "openalex", "test-secret")
    toggle_source(tmp_path, "openalex", True)
    monkeypatch.setattr(module.embedded_agent, "argv", lambda *a, **kw: ["node", "agent"])
    environments = []

    class Process:
        stdin = io.StringIO()
        stdout = io.StringIO()
        stderr = io.StringIO()

        def wait(self):
            return 0

    def launch(*args, **kwargs):
        environments.append(kwargs["env"])
        return Process()

    monkeypatch.setattr(module.subprocess, "Popen", launch)
    app.run_agent("Search graph theory")
    assert environments[0]["HORIZON_HOME"] == str(app.home)
    assert environments[0]["HORIZON_RUNTIME"] == str(app.home)
    received_source_key = "BRAVE_API_KEY" in environments[0]
    assert not received_source_key
    raw = environments[0]["HORIZON_RETRIEVER_SOURCES"]
    assert "test-secret" not in raw
    sources = {source["id"]: source for source in json.loads(raw)}
    assert sources["openalex"] == {"id": "openalex", "name": "OpenAlex", "enabled": True}
    assert all(set(source) == {"id", "name", "enabled"} for source in sources.values())

@pytest.mark.parametrize("role", ["char-main","char-executor","char-reviewer"])
def test_role_library_permissions_are_bound_by_owner(tmp_path, role):
    from hostrun.agent_service import CommandError
    app = worker(tmp_path)
    app.service_token = "s"
    app.task_id = "test"
    for request in ("term_request","source_request","report_request"):
        assert app._role_request(role, {"type":request,"action":"list"}) is not None
        event = {"type":request,"role":"char-executor","action":"create","fields":{},"requestId":"test"}
        with pytest.raises(CommandError) as denied:
            app._role_request(role, event)
        assert (denied.value.code == "role_forbidden") == (role != "char-executor")
    write = {"type":"task_cache_request","action":"write","text":"draft","mediaType":"text/plain",
             "requestId":"write"}
    if role != "char-executor":
        with pytest.raises(CommandError, match="Executor"):
            app._role_request(role, write)
    ref = app._role_request("char-executor", write)["cache_ref"]
    assert app._role_request(role, {"type":"task_cache_request","action":"read","cacheRef":ref})["text"] == "draft"

def test_replaying_cache_clear_keeps_new_work(tmp_path):
    app = worker(tmp_path)
    reset = {"type":"task_cache_request", "action":"clear", "requestId":"clear-once"}
    assert app._role_request("char-executor", reset) == {"cleared":0}
    ref = app._role_request("char-executor", {"type":"task_cache_request", "action":"write","requestId":"later",
                            "text":"new draft","mediaType":"text/plain"})["cache_ref"]
    assert app._role_request("char-executor", reset) == {"cleared":0}
    assert app._role_request("char-executor", {"type":"task_cache_request","action":"read","cacheRef":ref})["text"] == "new draft"

def test_librarian_writes_each_module_and_reviewers_read_results(tmp_path):
    from library.pedia.knowledge_cards import KnowledgeCardService
    from tests.support.domain_fixture import DomainFixture
    app = worker(tmp_path)
    app.service_token, app.task_id = "desktop", "role-test"
    owner = DomainFixture(KnowledgeCardService(tmp_path,token=app.service_token), token=app.service_token)
    def call(role, kind, action, **args):
        return app._role_request(role, {"type":kind, "action":action, **args})

    original = call("char-executor", "task_cache_request", "write", mediaType="text/html",
               text="<p>Shared source</p>", requestId="temporary")["file_path"]
    for kind, key, fields in [
        ("term_request", "term", {"title":"Sample term", "content":"Definition"}),
        ("source_request", "source", {"title":"Sample source", "summary":"Summary", "file_path":original}),
    ]:
        assert call("char-executor", kind, "create", requestId=key, fields=fields)["status"] == "pending"
        owner.decide(key, "confirm", token=app.service_token, origin="agent:role-test")
        assert len(call("char-reviewer", kind, "list")) == 1
def test_only_main_can_maintain_timers_and_every_role_can_read_them(tmp_path):
    from hostrun.agent_service import AgentService, CommandError
    worker_instance = worker(tmp_path)
    worker_instance.service_token = 's'
    worker_instance.service = AgentService(tmp_path, token='s')
    event = {'type':'schedule_request','action':'create','requestId':'timer','fields':{
        'title':'Check updates','scope':'Summarize reports','interval_seconds':600,'next_at':3000}}
    for role in ('char-executor','char-reviewer'):
        with pytest.raises(CommandError) as denied:
            worker_instance._role_request(role, {**event, 'role':'char-main'})
        assert denied.value.code == 'role_forbidden'
    plan = worker_instance._role_request('char-main', event)
    assert plan['scope_kind'] == 'main_task'
    assert worker_instance._role_request('char-executor', {'type':'workspace_view_request','module':'schedules'}) == [plan]
    edit = {**event, 'action':'edit','requestId':'edit','fields':{'schedule_id':plan['schedule_id'],
            'expected_version':plan['version'], 'scope':'Review new sources','next_at':4000}}
    changed = worker_instance._role_request('char-main', edit)
    assert (changed['scope'], changed['next_at']) == ('Review new sources', 4000)


def test_bound_librarian_cannot_open_other_reports_or_mutate_hpedia(tmp_path):
    from hostrun.role_communication import bind_context
    app = worker(tmp_path)
    app.service_token = 's'
    context = bind_context(tmp_path, 's', 'char-executor', {'instances':[
        {'type':'report-reconciliation-request','value':{'report_id':'r-'+'0'*32}}]})
    for event in [{'type':'term_request','action':'create'}, {'type':'report_request','action':'open'},
                  {'type':'retired_request','action':'save'}]:
        result = app._role_result('char-executor', event, context=context)
        assert result['error_code'] == 'role_forbidden'
    assert app._role_result('char-executor', {'type':'assignment_context_request'}, context=context)['status'] == 'returned'

@pytest.mark.parametrize("case", ["missing", "changed", "outside", "url", "text", "json", "cache_ref"])
def test_librarian_requires_the_issued_local_original(tmp_path, case):
    from tests.support.domain_fixture import DomainFixture
    from library.pedia.knowledge_cards import KnowledgeCardService

    app = worker(tmp_path)
    app.service_token, app.task_id = "desktop", "handoff-test"
    cached = app._role_request("char-executor", {
        "type":"task_cache_request", "action":"write", "mediaType":"text/html",
        "text":"<p>Evidence</p>", "requestId":"fixture",
    })
    path = Path(cached["file_path"])
    fields = {"title":"Evidence", "summary":"Summary"}
    if case in ("missing", "changed", "outside"):
        fields["file_path"] = str(path)
        if case == "missing":
            path.unlink()
        elif case == "changed":
            path.write_bytes(b"<p>Different</p>")
        else:
            other = tmp_path / path.name
            other.write_bytes(path.read_bytes())
            fields["file_path"] = str(other)
    else:
        fields.update({"url":{"file_path":"https://example.com/source.html"}, "text":{"text":"body"},
                       "json":{}, "cache_ref":{"cache_ref":cached["cache_ref"]}}[case])
    result = app._role_result("char-executor", {"type":"source_request", "action":"create",
                                                "fields":fields, "requestId":"register"})
    assert result["status"] == "returned"
    owner = DomainFixture(KnowledgeCardService(tmp_path, token="desktop"), token="desktop")
    assert owner.confirmations(token="desktop", origin="agent:handoff-test") == []
    assert owner.list_sources(token="desktop") == []
    assert not list((tmp_path / "archive" / "originals").rglob("*.*"))

@pytest.mark.parametrize("choice", ["confirm", "reject"])
def test_agent_file_handoff_replays_its_original_receipt_after_cache_clear(tmp_path, choice):
    from hostrun.agent_service import CommandError
    from tests.support.domain_fixture import DomainFixture
    from library.pedia.knowledge_cards import KnowledgeCardService

    app = worker(tmp_path)
    app.service_token, app.task_id = "token", "task"
    file = app._role_request("char-executor", {"type":"task_cache_request", "action":"write",
                             "mediaType":"text/html", "text":"<p>source</p>", "requestId":"cache"})
    fields = {"title":"Original", "summary":"Evidence", "file_path":file["file_path"],
              "source_address":"https://example.org/evidence"}
    cmd = {"type":"source_request", "action":"create", "requestId":"add", "fields":fields}
    assert app._role_request("char-executor", cmd)["status"] == "pending"
    service = DomainFixture(KnowledgeCardService(tmp_path, token="token"), token="token")
    receipt = service.decide("add", choice, token="token", origin="agent:task")
    if choice == "confirm":
        assert service.list_sources(token="token")[0]["source_address"] == fields["source_address"]
    app._role_request("char-executor", {"type":"task_cache_request", "action":"clear", "requestId":"clear"})
    assert app._role_request("char-executor", cmd) == receipt
    for changed in ({"file_path":str(tmp_path/"different.html")}, {"summary":"Different metadata"}):
        with pytest.raises(CommandError) as error:
            app._role_request("char-executor", {**cmd, "fields":{**fields, **changed}})
        assert error.value.code == "operation_conflict"

def test_workspace_reference_excludes_cache_and_rejects_same_named_file_in_other_workspace(tmp_path):
    from hostrun.desktop_services.composer_references import file_candidates, referenced_files
    first, second = tmp_path / 'first', tmp_path / 'second'
    for directory in (first, second):
        directory.mkdir()
        (directory / 'data.txt').write_text(directory.name)
        (directory / '.horizon-agent').mkdir()
        (directory / '.horizon-agent' / 'data.txt').write_text('cache')
    candidates = list(file_candidates(str(first), 'dt'))
    assert [item['title'] for item in candidates] == ['data.txt']
    text = '阅读 [data.txt](' + candidates[0]['target'] + ')'
    import base64
    assert base64.b64decode(referenced_files(str(first), text)[0]['data']) == b'first'
    from hostrun.agent_service import CommandError
    with pytest.raises(CommandError):
        referenced_files(str(second), text)


@pytest.mark.parametrize(("precision", "lookup", "expected"), [
    ("casual", "none", "succeeded"), ("serious", "none", "failed"),
    ("strict", "failed", "failed"), ("strict", "committed", "succeeded"),
])
def test_executor_delivery_requires_observed_pedia_read(tmp_path, monkeypatch, precision, lookup, expected):
    import json
    from hostrun.agent_service import AgentService
    from hostrun import desktop_worker as module

    app = worker(tmp_path)
    app.service_token = "launch"
    app.service = AgentService(tmp_path, token=app.service_token)
    app.library_locations = None
    app.turn = app.service.begin_turn({"schema_version": 1, "operation_id": "turn", "draft": True,
                                       "expected_version": 1, "precision": precision, "text": "Write"},
                                      token=app.service_token)
    app.task_id, app.input_version = app.turn["task_id"], app.turn["input_version"]
    events = []
    if lookup != "none":
        events.append({"type":"term_request", "action":"list", "requestId":"read"})
    events.append({"type":"final", "text":"Result", "candidate":True})

    class Process:
        stdout = io.StringIO("".join(json.dumps(item) + "\n" for item in events))
        stderr = io.StringIO("")
        stdin = io.StringIO()
        def wait(self): return 0
        def poll(self): return 0

    if lookup == "failed":
        monkeypatch.setattr(app, "_role_result", lambda *a, **kw: {"error_code":"not_found"})
    monkeypatch.setattr(module.embedded_agent, "argv", lambda *a, **kw: ["node", "child"])
    monkeypatch.setattr(module.subprocess, "Popen", lambda *a, **kw: Process())
    child = app.delegate({"requestId":"draft", "role":"char-executor", "input":"Prepare final result"})
    assert child["status"] == expected


def test_identical_parallel_large_prompts_publish_one_complete_file(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from hostrun.desktop_services.desktop_worker import _stage_prompt

    task = "检查完整内容" * 10000
    def stage_and_read(_):
        path = _stage_prompt(tmp_path, task)
        return path, path.read_text(encoding="utf-8")

    with ThreadPoolExecutor(max_workers=8) as pool:
        receipts = list(pool.map(stage_and_read, range(16)))
    assert {text for _, text in receipts} == {task}
    path = receipts[0][0]
    assert {candidate for candidate, _ in receipts} == {path}
    assert list(path.parent.iterdir()) == [path]


def test_agent_pedia_scope_changes_while_same_worker_is_running(tmp_path, monkeypatch):
    from library.locations import PediaLocations

    app = worker(tmp_path / "data")
    app.service_token = "s"
    app.task_id = "test"
    workspace = str(tmp_path / "workspace")
    app.turn = {"workspace": workspace, "precision": "strict", "turn_id": "turn", "task_id": "test", "cache_directory": "test"}
    locations = app.library_locations = PediaLocations(tmp_path / "project", app.home)
    first = locations.create_pedia("First", str(tmp_path / "first"), "private")
    second = locations.create_pedia("Second", str(tmp_path / "second"), "private")
    from tests.support.domain_fixture import DomainFixture
    from library.pedia.knowledge_cards import KnowledgeCardService

    locations.current("archive")
    for pedia in (first, second):
        with locations.read_pedia(pedia["identity"]):
            owner = DomainFixture(KnowledgeCardService(app.home, token="s", locations=locations),
                              token="s", locations=locations)
            owner.request("create", {"schema_version": 1, "operation_id": pedia["identity"],
                                     "title": pedia["name"], "content": "Definition"}, token="s", origin="gui")
            owner.decide(pedia["identity"], "confirm", token="s", origin="gui")
    lookup = {"type": "term_request", "action": "list"}
    assert app._role_request("char-main", lookup) == []
    locations.set_pedia_active(workspace, first["identity"], True)
    assert [row["title"] for row in app._role_request("char-main", lookup)] == ["First"]
    locations.set_pedia_active(workspace, first["identity"], False)
    locations.set_pedia_active(workspace, second["identity"], True)
    assert [row["title"] for row in app._role_request("char-main", lookup)] == ["Second"]

    from hostrun.desktop_services import strict_delivery

    reviewed = []
    def review_scope(worker, request):
        reviewed.extend(item["title"] for item in request["items"])
        return {"findings": []}

    monkeypatch.setattr(strict_delivery, "_check", review_scope)
    delivery = strict_delivery.StrictDelivery(app, app.turn)
    delivery.stage({"child_id": "candidate", "role": "char-executor", "status": "succeeded",
                    "candidate": True, "input_text": '{"prompt":"Prepare"}', "result": "A passage"})
    assert delivery.review("candidate")["term_review"]["decision"] == "approved"
    assert reviewed == ["Second"]

    locations.set_pedia_active(workspace, first["identity"], True)
    assert delivery.review("candidate")["term_review"]["decision"] == "approved"
    assert sorted(reviewed) == ["First", "Second", "Second"]

    locations.set_pedia_active(workspace, first["identity"], False)
    locations.set_pedia_active(workspace, second["identity"], False)
    assert delivery.review("candidate")["term_review"]["decision"] == "approved"
    assert len(reviewed) == 3

def test_agent_progress_list_finds_frontier_in_second_active_pedia(tmp_path):
    import pytest

    from hostrun.agent_service import CommandError
    from tests.support.domain_fixture import DomainFixture
    from library.locations import PediaLocations
    from library.pedia.knowledge_cards import KnowledgeCardService

    app = worker(tmp_path / "data")
    app.service_token = "s"
    app.task_id = "test"
    workspace = str(tmp_path / "workspace")
    app.turn = {"workspace": workspace}
    locations = app.library_locations = PediaLocations(tmp_path / "project", app.home)
    locations.current("archive")
    for name in ("First", "Second"):
        pedia = locations.create_pedia(name, str(tmp_path / name), "private")
        locations.set_pedia_active(workspace, pedia["identity"], True)
    librarian = DomainFixture(KnowledgeCardService(app.home, token="s", locations=locations),
                          token="s", locations=locations)
    librarian.request_frontier("create", {"schema_version": 1, "operation_id": "frontier",
                                          "question": "Question", "description": "Why the question is still open."}, token="s", origin="gui")
    frontier = librarian.decide("frontier", "confirm", token="s", origin="gui")["results"][0]
    identity = frontier["frontier_id"]
    librarian.request_progress("create", {"schema_version": 1, "operation_id": "progress",
                                          "frontier_id": identity, "content": "Update"},
                               token="s", origin="gui")
    librarian.decide("progress", "confirm", token="s", origin="gui")
    request = {"type": "tracking_request", "action": "list", "entity": "progress", "frontierId": identity}
    rows = app._role_request("char-main", request)
    assert [(row["content"], row["pedia_identity"]) for row in rows] == [("Update", pedia["identity"])]
    with pytest.raises(CommandError) as missing:
        app._role_request("char-main", {**request, "frontierId": "unknown"})
    assert missing.value.code == "not_found"

def test_sample_cli_handoff_uses_sample_home_even_with_explicit_code(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    from hostrun import desktop, development_sample, layout
    from hostrun.desktop_services import workspace_upgrade

    monkeypatch.setenv("HORIZON_HOME", str(tmp_path / "real-profile"))
    monkeypatch.setattr(sys, "argv", ["desktop", "--code", str(tmp_path), "--sample"])
    monkeypatch.setattr(desktop.desktop_processes, "install", lambda: None)
    monkeypatch.setattr(development_sample, "prepare_sample", lambda path: None)
    monkeypatch.setattr(workspace_upgrade, "prepare_workspaces", lambda project, home: None)
    observed = []
    monkeypatch.setattr(desktop, "serve", lambda resolved: observed.append(
        layout.resolve_for_cli(SimpleNamespace(code=resolved["code"], archive=None))["runtime"]
    ))

    desktop.main()

    assert observed == [str(tmp_path / "tmp" / "development-sample" / "runtime")]
    assert not (tmp_path / "real-profile").exists()

def test_legacy_profile_preview_is_read_only_and_confirmed_offline_workspace_retries(tmp_path, monkeypatch):
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services.storage_upgrade import StorageUpgrade
    from common import read_json, write_json

    source, home = tmp_path / "Old app", tmp_path / "New app"
    workspace = tmp_path / "Workspace"
    workspace.mkdir()
    legacy = AgentService(source, token="test")
    turn = legacy.begin_turn({"schema_version": 1, "operation_id": "old", "draft": True,
                              "text": "History", "workspace": str(workspace), "expected_version": 1}, token="test")
    write_json(source / "workspaces.json", {"active": str(workspace), "views": {str(workspace): turn["task_id"]}})
    write_json(source / "agent/model.json", {"provider":"test","model":"kept"})
    import json
    import sqlite3
    with legacy._connect() as db:
        session = json.loads(db.execute("SELECT result FROM agent_tasks").fetchone()[0])["session_id"]
    plan_path = source / "agent/pi/todos.sqlite"
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(plan_path) as db:
        db.execute("CREATE TABLE summary(session TEXT, items TEXT NOT NULL)")
        db.executemany("INSERT INTO summary VALUES (?,?)", [(session, '["first"]'), (session, '["second"]')])
    parked = tmp_path / "Unplugged"
    workspace.rename(parked)
    before = (source / "horizon.sqlite3").read_bytes()
    monkeypatch.setenv("HORIZON_DATA_HOME", str(source))
    migration = StorageUpgrade(home, tmp_path / "checkout")

    preview = migration.preview()
    assert not home.exists()
    assert any(item["kind"] == "workspace" and item["status"] == "offline" for item in preview["items"])
    partial = migration.apply(preview["revision"])
    assert not partial["complete"]
    assert read_json(home / "agent/model.json")["model"] == "kept"
    assert read_json(home / "workspaces.json")["views"][str(workspace)] == turn["task_id"]
    assert not workspace.exists()
    assert (source / "horizon.sqlite3").read_bytes() == before

    parked.rename(workspace)
    final = migration.apply(migration.preview()["revision"])
    assert final["complete"]
    with sqlite3.connect(workspace / ".horizon/agent/pi/todos.sqlite") as db:
        assert db.execute("SELECT items FROM summary ORDER BY rowid").fetchall() == [('["first"]',), ('["second"]',)]
    local = AgentService(workspace / ".horizon", token="test")
    assert local.read_turn(turn["turn_id"], token="test")["status"] == "recovery_required"
    assert local.read_task(turn["task_id"], token="test")["messages"][0]["text"] == "History"
    assert (source / "horizon.sqlite3").read_bytes() == before

def test_upgrade_rejects_changed_preview_and_preserves_newer_target_configuration(tmp_path, monkeypatch):
    from common import read_json, write_json
    from hostrun.agent_service import AgentService, CommandError
    from hostrun.desktop_services.storage_upgrade import StorageUpgrade

    legacy, home = tmp_path / "old", tmp_path / "new"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    service = AgentService(legacy, token="s")
    turn = service.begin_turn({"schema_version": 1, "operation_id": "seed", "draft": True,
                               "workspace": str(workspace), "expected_version": 1, "text": "Portable"},
                              token="s")
    write_json(legacy / "agent/model.json", {"provider":"old"})
    write_json(home / "agent/model.json", {"provider":"current"})
    monkeypatch.setenv("HORIZON_DATA_HOME", str(legacy))
    migration = StorageUpgrade(home, tmp_path / "code")
    stale = migration.preview()["revision"]
    write_json(legacy / "agent/model.json", {"provider":"updated legacy"})
    with pytest.raises(CommandError, match="重新预览"):
        migration.apply(stale)
    assert not (workspace / ".horizon").exists()

    result = migration.apply(migration.preview()["revision"])
    assert any(item["id"]=="agent/model.json" and item["status"]=="failed" for item in result["items"])
    assert read_json(home / "agent/model.json") == {"provider":"current"}
    assert read_json(legacy / "agent/model.json") == {"provider":"updated legacy"}
    assert AgentService(workspace / ".horizon", token="s").read_turn(turn["turn_id"], token="s")["status"] == "recovery_required"

def test_upgrade_keeps_project_scoped_librarian_approvals_and_replay(tmp_path, monkeypatch):
    from hostrun.agent_service import CommandError
    from hostrun.desktop_services.storage_upgrade import StorageUpgrade
    from tests.support.domain_fixture import DomainFixture
    from library.locations import LibraryLocations, PediaLocations
    from library.pedia.knowledge_cards import KnowledgeCardService

    old_profile, new_profile, checkout = (tmp_path / part for part in ("old", "new", "checkout"))
    stored = LibraryLocations(checkout)
    stored.select("pedia", str(checkout / "pedia"), occupied=lambda:False)
    stored.select("archive", str(checkout / "archive"), occupied=lambda:False)
    monkeypatch.setenv("HORIZON_DATA_HOME", str(old_profile))
    old_profile.mkdir()
    gui = {"token":"s", "origin":"gui"}

    def librarian(home, locations):
        cards = KnowledgeCardService(home, token="s", locations=locations)
        return DomainFixture(cards, token="s", locations=locations)

    original = librarian(old_profile, stored)
    original.request("create", {"schema_version":1, "operation_id":"existing",
                               "title":"样例术语", "content":"旧释义。"}, **gui)
    previous = original.decide("existing", "confirm", **gui)
    current, = original.list(token="s")
    command = {"schema_version":1, "operation_id":"pending", "card_id":current["card_id"],
               "expected_version":current["version"], "content":"等待批准的新释义。"}
    original.request("update", command, **gui)
    old_db = checkout / ".horizon" / "library-confirmations.sqlite3"
    old_bytes = old_db.read_bytes()

    destination = librarian(new_profile, LibraryLocations(checkout, settings_home=new_profile))
    destination.request("create", {"schema_version":1, "operation_id":"newer",
                                  "title":"目标已有术语", "content":"不得覆盖。"}, **gui)
    migration = StorageUpgrade(new_profile, checkout)
    preview = migration.preview()
    assert any(item["source"] == str(old_db) and item["status"] == "ready" for item in preview["items"])
    assert old_db.read_bytes() == old_bytes
    assert migration.apply(preview["revision"])["complete"]

    restored = librarian(new_profile, PediaLocations(checkout,new_profile))
    assert restored.decide("existing", "confirm", **gui) == previous
    with pytest.raises(CommandError, match="锁|等待确认"):
        restored.request("update", {**command,"operation_id":"competing"}, **gui)
    assert restored.decide("pending", "confirm", **gui)["status"] == "confirmed"
    after = librarian(new_profile, PediaLocations(checkout,new_profile))
    receipt = after.decide("pending", "confirm", **gui)
    assert receipt["status"] == "confirmed"
    assert after.view(current["card_id"],token="s")["version"] == current["version"]+1
    assert after.decide("newer", "confirm", **gui)["status"] == "confirmed"
    assert old_db.read_bytes() == old_bytes


def test_invalid_legacy_confirmation_database_does_not_block_other_upgrade_items(tmp_path, monkeypatch):
    from common import read_json, write_json
    from hostrun.desktop_services.storage_upgrade import StorageUpgrade

    old_profile, new_profile, checkout = (tmp_path / part for part in ("old", "new", "checkout"))
    write_json(old_profile / "agent/model.json", {"provider": "retained"})
    monkeypatch.setenv("HORIZON_DATA_HOME", str(old_profile))
    old_database = checkout / ".horizon" / "library-confirmations.sqlite3"
    old_database.parent.mkdir(parents=True)
    old_database.write_bytes(b"invalid sqlite fixture")
    upgrade = StorageUpgrade(new_profile, checkout)

    result = upgrade.apply(upgrade.preview()["revision"])
    assert not result["complete"]
    failed = [item for item in result["items"] if item["status"] == "failed"]
    assert [item["kind"] for item in failed] == ["confirmations"]
    assert read_json(new_profile / "agent/model.json") == {"provider": "retained"}
    assert old_database.read_bytes() == b"invalid sqlite fixture"
    assert not (new_profile / old_database.name).exists()

    old_database.rename(old_database.with_suffix(".offline"))
    assert any(item["kind"] == "confirmations" and item["status"] == "offline"
               for item in upgrade.preview()["items"])


def test_upgrade_waits_for_archive_and_preserves_its_original_location(tmp_path, monkeypatch):
    from hostrun.desktop_services.storage_upgrade import StorageUpgrade
    from library.locations import LibraryLocations, PediaLocations

    legacy_code, new_code = tmp_path / "old checkout", tmp_path / "new checkout"
    legacy, home = tmp_path / "old profile", tmp_path / "new profile"
    old = LibraryLocations(legacy_code, settings_home=legacy)
    archive = old.select("archive", str(legacy_code / "original archive"), occupied=lambda:False)
    original = Path(archive["path"])
    parked = tmp_path / "unplugged archive"
    before = (original / "library.sqlite3").read_bytes()
    original.rename(parked)
    monkeypatch.setenv("HORIZON_DATA_HOME", str(legacy))
    upgrade = StorageUpgrade(home, new_code)
    preview = upgrade.preview()
    assert upgrade.offline_archive() == original
    assert any(item["status"]=="offline" and item.get("waiting_for")==str(original) for item in preview["items"])
    upgrade.apply(preview["revision"])
    locations = PediaLocations(new_code, home)
    locations.archive_unavailable = upgrade.unavailable_archive()
    assert locations.current("archive")["path"] != str(original)
    assert not original.exists()

    parked.rename(original)
    assert upgrade.apply(upgrade.preview()["revision"])["complete"]
    restored = PediaLocations(new_code, home).current("archive")
    assert restored == archive
    assert (original / "library.sqlite3").read_bytes() == before

    substitute = LibraryLocations(legacy_code, settings_home=tmp_path / "substitute profile")
    alternate = substitute.select("archive", str(legacy_code / "different archive"), occupied=lambda:False)
    original.rename(parked)
    Path(alternate["path"]).rename(original)
    wrong_disk = PediaLocations(new_code, home)
    assert wrong_disk.archive_unavailable == str(original)
    assert wrong_disk.current("archive")["identity"] != alternate["identity"]
    assert upgrade.unavailable_archive() == original

    original.rename(Path(alternate["path"]))
    parked.rename(original)
    reconnect = PediaLocations(new_code, home)
    assert reconnect.archive_unavailable is None
    assert reconnect.current("archive") == archive

    original.rename(parked)
    Path(alternate["path"]).rename(original)
    wrong_disk = PediaLocations(new_code, home)
    chosen = wrong_disk.select("archive", str(new_code / "chosen archive"), occupied=lambda:False)
    assert wrong_disk.archive_unavailable is None
    assert wrong_disk.current("archive") == chosen
    assert PediaLocations(new_code, home).current("archive") == chosen

@pytest.mark.parametrize("workspace_manifest", ["{", '{"views":{},"identities":[]}'])
def test_upgrade_reports_bad_manifests_without_blocking_other_items(tmp_path, monkeypatch, workspace_manifest):
    from common import read_json, write_json
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services.storage_upgrade import StorageUpgrade

    legacy, home, workspace = [tmp_path / part for part in ("legacy","home","workspace")]
    workspace.mkdir()
    old = AgentService(legacy,token="check")
    turn = old.begin_turn({"schema_version":1,"operation_id":"old","draft":True,"expected_version":1,
                           "workspace":str(workspace),"text":"Still readable"},token="check")
    (legacy / "workspaces.json").write_text(workspace_manifest,encoding="utf-8")
    write_json(legacy / "pedia-catalog.json", {"entries":{"bad":"shape"}})
    write_json(legacy / "agent/model.json",{"provider":"old"})
    monkeypatch.setenv("HORIZON_DATA_HOME",str(legacy))
    upgrade = StorageUpgrade(home,tmp_path / "code")
    preview = upgrade.preview()
    assert {item["id"] for item in preview["items"] if item["status"]=="failed"} == {"workspace-registry","pedia-registry"}
    result = upgrade.apply(preview["revision"])
    assert not result["complete"]
    assert read_json(home / "agent/model.json") == {"provider":"old"}
    assert AgentService(workspace / ".horizon",token="check").read_turn(turn["turn_id"],token="check")["status"] == "recovery_required"
    assert str(workspace) in read_json(home / "workspaces.json")["views"]
    assert (legacy / "workspaces.json").read_text(encoding="utf-8") == workspace_manifest
    assert not (home / "pedia-catalog.json").exists()


def test_upgrade_keeps_offline_single_pedia_and_old_profile_visible(tmp_path, monkeypatch):
    from common import write_json
    from hostrun.desktop_services.storage_upgrade import StorageUpgrade
    from library.locations import LibraryLocations, PediaLocations

    legacy, home, code = [tmp_path / part for part in ("legacy","home","code")]
    directory = code / "pre-catalog pedia"
    original = LibraryLocations(code).select("pedia",str(directory),occupied=lambda:False)
    parked = tmp_path / "parked"
    directory.rename(parked)
    write_json(code / ".horizon" / "install" / "config.json",{"host":{}})
    monkeypatch.setenv("HORIZON_DATA_HOME",str(legacy))
    upgrade = StorageUpgrade(home,code)
    preview = upgrade.preview()
    offline = {item["id"] for item in preview["items"] if item["status"]=="offline"}
    assert offline == {"legacy-profile", "legacy-pedia:" + str(directory)}
    assert not upgrade.apply(preview["revision"])["complete"]
    assert not directory.exists()

    legacy.mkdir()
    write_json(legacy / "pedia-catalog.json", {"entries": [], "selected": None})
    parked.rename(directory)
    assert upgrade.apply(upgrade.preview()["revision"])["complete"]
    migrated = PediaLocations(code,home).current("pedia")
    assert migrated["identity"] == original["identity"]
    assert migrated["path"] != str(directory)
    assert Path(migrated["path"],"library.sqlite3").read_bytes() == (directory / "library.sqlite3").read_bytes()


def test_missing_pedia_registration_can_be_forgotten_without_touching_files(tmp_path):
    from library.locations import PediaLocations
    locations = PediaLocations(tmp_path, tmp_path / "home")
    other = locations.create_pedia("Other")
    entry = locations.create_pedia("Missing")
    folder = Path(entry["path"])
    marker = folder / "keep.txt"
    marker.write_text("keep", encoding="utf8")
    for workspace in ("one", "two"):
        locations.set_pedia_active(workspace, entry["identity"], True)
    database = folder / "library.sqlite3"
    database.rename(folder / "saved.sqlite3")
    locations.forget_missing_pedia(entry["identity"])
    assert marker.read_text(encoding="utf8") == "keep"
    assert (folder / "saved.sqlite3").is_file()
    reopened = PediaLocations(tmp_path, tmp_path / "home")
    assert reopened.catalog() == [other]
    assert not reopened.active_pedias("one") and not reopened.active_pedias("two")


def test_existing_linked_pedia_is_not_missing(tmp_path):
    from library.locations import PediaLocations
    from hostrun.agent_service import CommandError
    locations = PediaLocations(tmp_path, tmp_path / "home")
    entry = locations.create_pedia("Linked")
    database = Path(entry["path"]) / "library.sqlite3"
    (tmp_path / "link.sqlite3").hardlink_to(database)
    assert locations.missing_pedia(entry["identity"]) is None
    with pytest.raises(CommandError):
        locations.forget_missing_pedia(entry["identity"])
    assert locations.catalog() == [entry]


@pytest.mark.parametrize("failure", [PermissionError, NotADirectoryError])
def test_uninspectable_pedia_registration_is_retained(tmp_path, monkeypatch, failure):
    from library.locations import PediaLocations
    locations = PediaLocations(tmp_path, tmp_path / "home")
    entry = locations.create_pedia("Unavailable")
    original_stat = Path.stat

    def stat(path, *args, **kwargs):
        if path == Path(entry["path"]):
            raise failure(str(path))
        return original_stat(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat)
    assert locations.missing_pedia() is None
    assert locations.catalog() == [entry]

def test_workspace_notices_follow_active_pedia_identities(tmp_path):
    from library.locations import PediaLocations

    app = worker(tmp_path / "data")
    workspace = str(tmp_path / "workspace")
    app.turn = {"workspace": workspace}
    locations = app.library_locations = PediaLocations(tmp_path / "project", app.home)
    pedia = locations.create_pedia("First", str(tmp_path / "first"), "private")

    def set_active(value):
        before = locations.active_pedias(workspace)
        locations.set_pedia_active(workspace, pedia["identity"], value)
        app.notify_pedia_scope(workspace, before)

    for value in (False, True, True, False, False):
        set_active(value)
    assert list(app.events.queue) == [
        ("notice", "工作区已激活百科发生变更：First。"),
        ("notice", "工作区已激活百科发生变更：没有已激活百科可供核对。"),
    ]


def test_maintenance_process_starts_without_activation_notice(tmp_path, monkeypatch):
    import sys
    from hostrun import desktop_worker as module
    from hostrun.agent_service import AgentService
    from library.locations import PediaLocations

    app = worker(tmp_path)
    app.resolved["code"] = str(Path(__file__).resolve().parents[2])
    app.service = AgentService(tmp_path, token="s")
    app.service_token = "s"
    app.version_provider = lambda: {}
    task = app.service.create_task({"schema_version": 1, "operation_id": "create", "title": "Terms"}, token="s")
    app.task_id = task["task_id"]
    app.turn = app.service.begin_turn({"schema_version": 1, "operation_id": "init", "task_id": app.task_id,
                                       "expected_version": task["version"], "text": "/init-term"}, token="s")
    app.turn["workspace"] = str(tmp_path / "workspace")
    app.library_locations = PediaLocations(tmp_path / "project", tmp_path)
    probe = """import os
assert os.environ['HORIZON_KNOWLEDGE_MAINTENANCE'] == '1'
print('{"type":"final","text":"done"}')
"""
    monkeypatch.setattr(module.embedded_agent, "argv", lambda *args, **kwargs: [sys.executable, "-c", probe])
    app.run_agent("/init-term")
    events = list(app.events.queue)
    assert ("agent", {"type": "final", "text": "done"}) in events
    assert not any(kind == "notice" for kind, _ in events)
