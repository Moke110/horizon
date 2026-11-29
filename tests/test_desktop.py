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
    monkeypatch.setenv('HORIZON_DATA_HOME', str(home))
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
    monkeypatch.setenv('HORIZON_DATA_HOME', str(tmp_path))
    monkeypatch.setattr(bridge.desktop_runtime, 'executable', lambda code: Path('electron'))
    monkeypatch.setattr(bridge.embedded_agent, 'runtime', lambda *a, **k: {'model': 'test', 'provider': 'test', 'configured': True})
    def hard_exit(code):
        events = [json.loads(line) for line in (tmp_path / 'diagnostics/events.jsonl').read_text(encoding='utf-8').splitlines()]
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
                    during = wait_state(lambda state: bool(state['chats']))
                    assert during['configuring']
                    assert len(query_calls) == 1
                    query_release.set()
                    wait_state(lambda state: not state['configuring'])
                    for invalid in ({'action': 'send', 'text': 'Rejected'}, {'action': 'send', 'operation_id': 'stale', 'expected_version': 0, 'text': 'Rejected'}):
                        send(invalid)
                        refreshed = wait_state(lambda state: True)
                        assert refreshed['chats'][0]['messages'] == []
                        error = json.loads(incoming.readline())
                        assert error['kind'] == 'command_error'
                        assert error['data']['code'] in ('invalid_command', 'version_conflict')
                    command = {'action': 'send', 'operation_id': 'send', 'expected_version': 1, 'text': 'Hello'}
                    send(command)
                    wait_state(lambda state: not state['busy'] and len(state['chats'][0]['messages']) == 2)
                    send(command)
                    wait_state(lambda state: not state['busy'])
                    send({'action': 'send', 'operation_id': 'followup', 'expected_version': 3, 'text': 'Continue'})
                    wait_state(lambda state: not state['busy'] and len(state['chats'][0]['messages']) == 4)
                    original_id = refreshed['chats'][0]['task_id']
                    send({'action': 'new', 'operation_id': 'create-second'})
                    second = wait_state(lambda state: len(state['chats']) == 2)
                    assert second['chats'][second['current']]['task_id'] != original_id
                    send({'action': 'new', 'operation_id': 'create'})
                    replayed = wait_state(lambda state: True)
                    assert len(replayed['chats']) == 2
                    assert replayed['chats'][replayed['current']]['task_id'] == original_id
                    owner=AgentService(tmp_path,token='test-control')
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
    reopened = AgentService(tmp_path, token='new-launch')
    assert sorted(len(task['messages']) for task in reopened.list_tasks(token='new-launch')) == [0, 1, 6 if complete_during_exit else 5]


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
    first = app.delegate({'requestId':'one','role':'development_reader','input':'Read contract'})
    assert first['status'] == 'succeeded' and first['result'] == 'verified'
    assert first['artifact_ref'].startswith('agent-child:')
    def fail(*a, **kw): raise RuntimeError('spawn failed')
    monkeypatch.setattr(module.subprocess, 'Popen', fail)
    second = app.delegate({'requestId':'two','role':'development_summarizer','input':'Summarize'})
    assert second['status'] == 'failed'
    assert app.delegate({'requestId':'one','role':'development_reader','input':'Read contract'}) == first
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
    result = app.delegate({'requestId':'empty','role':'development_reader','input':'read'})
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
    event = {'requestId':'call_0','role':'development_reader','input':'read'}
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
    first_call = {'requestId':'entry-1:call-0','role':'development_reader','input':'first'}
    second_call = {'requestId':'entry-2:call-0','role':'development_reader','input':'second'}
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
    app.resolved['code'] = str(Path(__file__).resolve().parents[1])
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


def test_editor_handoff_persists_report_after_the_child_reads_its_evidence(tmp_path, monkeypatch):
    import json
    from hostrun.agent_service import AgentService
    from hostrun.editor_reports import ReportService
    from hostrun.editor_preferences import PreferenceService
    from hostrun.frontier import FrontierService
    from hostrun.voyager_materials import MaterialsService
    from hostrun import desktop_worker as module

    app = worker(tmp_path)
    token = "launch"
    app.service = AgentService(tmp_path, token=token)
    app.service_token = token
    task = app.service.create_task({"schema_version": 1, "operation_id": "parent",
                                    "title": "Editor test"}, token=token)
    app.task_id, app.input_version = task["task_id"], task["version"]
    frontier = FrontierService(tmp_path, token=token).create(
        {"schema_version": 1, "operation_id": "frontier", "question": "Observations?",
         "scope": {"text": "Observations", "sources": ["arxiv"]}, "hard_constraints": {}}, token=token)
    frontier_id = frontier["frontier_id"]
    prefs = PreferenceService(tmp_path, token=token)
    prefs.change({"action": "save", "key": "length", "value": "detailed", "frontier_id": frontier_id,
                  "expected_version": 0, "operation_id": "scope-style"}, token=token)
    prefs.change({"action": "save", "key": "length", "value": "concise",
                  "expected_version": 0, "operation_id": "global-style"}, token=token)
    body = "The original source recorded twelve observations."
    material = MaterialsService(tmp_path, token=token).register_text(
        {"schema_version": 1, "operation_id": "source", "title": "Observations",
         "source_label": "Field notes", "text": body}, token=token)
    monkeypatch.setattr(module.embedded_agent, "argv", lambda *a, **kw: ["node", "child"])

    class OwnerInput(io.StringIO):
        def close(self):
            assert json.loads(self.getvalue())["source"]["locators"] == [{"locator": "p1", "text": body}]
            super().close()

    class Process:
        def __init__(self, read):
            answer = {"claims": [{"kind": "source", "text": "记录包含十二条观察。",
                                  "citations": [{"locator": "p1", "excerpt": body}]}]}
            self.stdin = OwnerInput()
            self.stderr = io.StringIO()
            events = [{"type": "tool_result", "name": "editor_context"}] if read else []
            events.append({"type": "final", "text": "```json\n" + json.dumps(answer) + "\n```"})
            self.stdout = io.StringIO("".join(json.dumps(event) + "\n" for event in events))

        def wait(self):
            return 0

        def poll(self):
            return 0

    children = iter([Process(False), Process(True)])
    monkeypatch.setattr(module.subprocess, "Popen", lambda *a, **kw: next(children))
    request = {"role": "editor", "input": material["material_id"]}
    assert app.delegate({**request, "requestId": "unread"})["status"] == "failed"
    ask = {**request, "requestId": "read", "input": json.dumps(
        {"material_id": material["material_id"], "frontier_id": frontier_id})}
    saved = app.delegate(ask)
    assert saved["status"] == "succeeded"
    assert app.delegate(ask) == saved
    report_id = json.loads(saved["result"])["report_id"]
    assert ReportService(tmp_path, token=token).citation(report_id, task["task_id"], 0, 0, token=token)["segment"] == body
    reports = ReportService(tmp_path, token=token)
    base = {"report_id": report_id, "base_version": 1, "question": "Count the observations."}
    with pytest.raises(ValueError, match="Invalid Editor input"):
        app.delegate({**request, "requestId": "rewrite", "input": json.dumps(base)})
    latest = reports.get(report_id, app.task_id, token=token)
    assert latest["version"] == 1
    assert latest["context_versions"]["preferences"][0]["value"] == "detailed"
    assert reports.get(report_id, app.task_id, token=token, version=1)["context_versions"]["writing_frontier_id"] == frontier_id


def test_old_late_fulltext_turn_resumes_through_newsroom_instead_of_editor(tmp_path, monkeypatch):
    import json
    from hostrun import desktop_worker as module
    from hostrun.agent_service import AgentService

    app = worker(tmp_path)
    app.service = AgentService(tmp_path, token='s')
    app.service_token = 's'
    task = app.service.create_task({'schema_version':1,'operation_id':'task','title':'Late PDF'}, token='s')
    app.task_id = task['task_id']
    turn = app.service.begin_turn({'schema_version':1,'operation_id':'late','task_id':app.task_id,
        'expected_version':1,'text':'A queued follow-up'}, token='s')
    app.turn = {**turn, 'late_editor_input': 'captured-material-id'}
    app.input_version = turn['input_version']
    app.version_provider = lambda: {}
    def agent_argv(home, prompt, **kwargs):
        return ["node", prompt]

    class Process:
        stdin = io.StringIO()
        stdout = io.StringIO(json.dumps({"type": "final", "text": "Awaiting Explorer review"}) + "\n")
        stderr = io.StringIO()

        def wait(self):
            return 0

    prompts = []

    def launch(argv, **kwargs):
        prompts.append(argv[1])
        return Process()

    monkeypatch.setattr(module.embedded_agent, 'argv', agent_argv)
    monkeypatch.setattr(module.subprocess, 'Popen', launch)
    monkeypatch.setattr(app, 'delegate', lambda event: pytest.fail('Delegated to legacy Editor'))
    app.run_agent(turn['text'], turn['session_id'])
    prompt, = prompts
    assert all(word in prompt for word in ("Newsroom", "late_fulltext", "archive_report", "captured-material-id"))
    committed, = app.service.list_turns(app.task_id, token='s')
    assert committed['status'] == 'completed'
    assert committed['result'] == 'Awaiting Explorer review'

def test_desktop_turn_exposes_retriever_catalog_without_configuration(tmp_path, monkeypatch):
    import json
    from hostrun import desktop_worker as module
    from retriever.registry import configure_source, toggle_source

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
    received_source_key = "BRAVE_API_KEY" in environments[0]
    assert not received_source_key
    raw = environments[0]["HORIZON_RETRIEVER_SOURCES"]
    assert "test-secret" not in raw
    sources = {source["id"]: source for source in json.loads(raw)}
    assert sources["openalex"] == {"id": "openalex", "name": "OpenAlex", "enabled": True}
    assert all(set(source) == {"id", "name", "enabled"} for source in sources.values())

@pytest.mark.parametrize("role", ["char-main","char-writer","char-reviewer","char-retriever","char-editor","char-librarian"])
def test_role_library_permissions_are_bound_by_owner(tmp_path, role):
    from hostrun.agent_service import CommandError
    app = worker(tmp_path)
    app.service_token = "s"
    app.task_id = "test"
    for request in ("term_request","source_request","report_request","writer_reference_request"):
        assert app._role_request(role, {"type":request,"action":"list"}) is not None
        event = {"type":request,"role":"char-librarian","action":"create","fields":{},"requestId":"test"}
        with pytest.raises(CommandError) as denied:
            app._role_request(role, event)
        assert (denied.value.code == "role_forbidden") == (role != "char-librarian")
    ref = app._role_request(role, {"type":"task_cache_request","action":"write","text":"draft","mediaType":"text/plain",
                                  "requestId":"write"})["cache_ref"]
    assert app._role_request(role, {"type":"task_cache_request","action":"read","cacheRef":ref})["text"] == "draft"

def test_replaying_cache_clear_keeps_new_work(tmp_path):
    app = worker(tmp_path)
    reset = {"type":"task_cache_request", "action":"clear", "requestId":"clear-once"}
    assert app._role_request("char-main", reset) == {"cleared":0}
    ref = app._role_request("char-writer", {"type":"task_cache_request", "action":"write","requestId":"later",
                            "text":"new draft","mediaType":"text/plain"})["cache_ref"]
    assert app._role_request("char-main", reset) == {"cleared":0}
    assert app._role_request("char-editor", {"type":"task_cache_request","action":"read","cacheRef":ref})["text"] == "new draft"

def test_librarian_writes_each_module_and_reviewers_read_results(tmp_path):
    from hostrun.knowledge_cards import KnowledgeCardService
    from hostrun.librarian import Librarian
    app = worker(tmp_path)
    app.service_token, app.task_id = "desktop", "role-test"
    owner = Librarian(KnowledgeCardService(tmp_path,token=app.service_token), token=app.service_token)
    def call(role, kind, action, **args):
        return app._role_request(role, {"type":kind, "action":action, **args})

    ref = call("char-retriever", "task_cache_request", "write", mediaType="text/html",
               text="<p>Shared source</p>", requestId="temporary")["cache_ref"]
    for kind, key, fields in [
        ("term_request", "term", {"title":"Sample term", "content":"Definition"}),
        ("source_request", "source", {"title":"Sample source", "summary":"Summary", "cache_ref":ref}),
    ]:
        assert call("char-librarian", kind, "create", requestId=key, fields=fields)["status"] == "pending"
        owner.decide(key, "confirm", token=app.service_token, origin="agent:role-test")
        assert len(call("char-reviewer", kind, "list")) == 1
    call("char-librarian", "writer_reference_request", "save", requestId="pref",
         fields={"key":"length","value":"concise","expected_version":0})
    result = call("char-reviewer", "writer_reference_request", "list")
    assert result["preferences"][0]["value"] == "concise"

def test_only_main_can_maintain_timers_and_every_role_can_read_them(tmp_path):
    from hostrun.agent_service import AgentService, CommandError
    worker_instance = worker(tmp_path)
    worker_instance.service_token = 's'
    worker_instance.service = AgentService(tmp_path, token='s')
    event = {'type':'schedule_request','action':'create','requestId':'timer','fields':{
        'title':'Check updates','scope':'Summarize reports','interval_seconds':600,'next_at':3000}}
    for role in ('char-writer','char-librarian','char-reviewer','char-editor','char-retriever'):
        with pytest.raises(CommandError) as denied:
            worker_instance._role_request(role, {**event, 'role':'char-main'})
        assert denied.value.code == 'role_forbidden'
    plan = worker_instance._role_request('char-main', event)
    assert plan['scope_kind'] == 'main_task'
    assert worker_instance._role_request('char-editor', {'type':'workspace_view_request','module':'schedules'}) == [plan]
    edit = {**event, 'action':'edit','requestId':'edit','fields':{'schedule_id':plan['schedule_id'],
            'expected_version':plan['version'], 'scope':'Review new sources','next_at':4000}}
    changed = worker_instance._role_request('char-main', edit)
    assert (changed['scope'], changed['next_at']) == ('Review new sources', 4000)

def test_same_original_is_independent_writing_example_for_writer_and_reviewer(tmp_path):
    from pathlib import Path
    from hostrun.knowledge_cards import KnowledgeCardService
    from hostrun.librarian import Librarian
    app = worker(tmp_path)
    app.service_token, app.task_id = "desktop", "sample"
    owner = Librarian(KnowledgeCardService(tmp_path,token="desktop"), token="desktop")
    def call(role, kind, action, **args):
        return app._role_request(role, {"type":kind, "action":action, **args})

    ref = call("char-writer","task_cache_request","write",requestId="original",
               text="First edition",mediaType="text/html")["cache_ref"]
    call("char-librarian","source_request","create",requestId="evidence",
         fields={"title":"Evidence","summary":"First","cache_ref":ref})
    source = owner.decide("evidence","confirm",token="desktop",origin="agent:sample")["results"][0]
    fields = {"title":"Style example","cache_ref":ref}
    example = call("char-librarian","writer_reference_request","add_example",requestId="example",fields=fields)
    call("char-librarian", "writer_reference_request", "save", requestId="style",
         fields={"key":"length","value":"concise","expected_version":0})
    Path(source["file_path"]).write_text("Updated original", encoding="utf-8")
    call("char-main","task_cache_request","clear",requestId="clear")
    assert call("char-librarian","writer_reference_request","add_example",requestId="example",fields=fields) == example
    for role in ("char-writer","char-reviewer"):
        listed = call(role,"writer_reference_request","list")
        assert listed["examples"] == [example]
        assert listed["preferences"][0]["value"] == "concise"
        opened = call(role,"writer_reference_request","open_example",fields={"reference_id":example["reference_id"]})
        assert opened["text"] == "First edition"
    assert example["reference_id"] != source["source_id"]
    from hostrun.agent_service import CommandError
    with pytest.raises(CommandError) as denied:
        call("char-writer","writer_reference_request","add_example",requestId="denied",fields=fields)
    assert denied.value.code == "role_forbidden"
    from reviewed_draft import review_draft
    review_draft(tmp_path, "<p>Report.</p>", [source["source_id"]])
    draft = owner.stage_report("<p>Report.</p>", token="desktop", origin="agent:sample")
    record = {"draft_id":draft["draft_id"],"title":"Report","summary":"Summary"}
    with pytest.raises(CommandError) as invalid:
        owner.request_report("create", {**record,"operation_id":"invalid",
            "covered_docs":[example["reference_id"]]},token="desktop",origin="agent:sample")
    assert invalid.value.code == "invalid_report"
    owner.request_report("create", {**record,"operation_id":"valid",
        "covered_docs":[source["source_id"]]},token="desktop",origin="agent:sample")
    report = owner.decide("valid","confirm",token="desktop",origin="agent:sample")["results"][0]
    assert report["covered_docs"] == [source["source_id"]]

def test_bound_librarian_cannot_open_other_reports_or_mutate_hpedia(tmp_path):
    from hostrun.role_communication import bind_context
    app = worker(tmp_path)
    app.service_token = 's'
    context = bind_context(tmp_path, 's', 'char-librarian', {'instances':[
        {'type':'report-reconciliation-request','value':{'report_id':'r-'+'0'*32}}]})
    for event in [{'type':'term_request','action':'create'}, {'type':'report_request','action':'open'},
                  {'type':'writer_reference_request','action':'save'}]:
        result = app._role_result('char-librarian', event, context=context)
        assert result['error_code'] == 'role_forbidden'
    assert app._role_result('char-librarian', {'type':'assignment_context_request'}, context=context)['status'] == 'returned'
