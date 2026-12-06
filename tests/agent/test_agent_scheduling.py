from hostrun.agent_service import AgentService, CommandError
from automation.agent_scheduling import command, list_schedules
import pytest


def test_schedule_public_create_edit_pause_replay_and_restart(tmp_path):
    service=AgentService(tmp_path,token='s')
    create={'schema_version':1,'operation_id':'create','title':'Plan','scope':'bounded topic','interval_seconds':60,'start_at':100,'next_at':160}
    plan=command(service,create,token='s')
    assert command(service,create,token='s')==plan
    assert plan['scope_kind']=='development_explicit'
    updated=command(service,{'schema_version':1,'operation_id':'edit','schedule_id':plan['schedule_id'],'expected_version':1,'scope':'changed topic'},token='s')
    paused=command(service,{'schema_version':1,'operation_id':'pause','schedule_id':plan['schedule_id'],'expected_version':2,'action':'pause'},token='s')
    assert paused['status']=='paused'
    assert list_schedules(AgentService(tmp_path,token='s'),token='s')==[paused]
    with pytest.raises(CommandError,match='Schedule changed'):
        command(service,{'schema_version':1,'operation_id':'stale','schedule_id':plan['schedule_id'],'expected_version':1,'action':'resume'},token='s')

def test_retired_abandon_command_preserves_legacy_coverage_claim(tmp_path):
    from automation.agent_scheduling import hold_coverage, tick

    service = AgentService(tmp_path, token='s')
    plan = service.schedule_command({
        'schema_version': 1, 'operation_id': 'create', 'title': 'Legacy plan', 'scope': 'topic',
        'interval_seconds': 60, 'start_at': 100, 'next_at': 160,
    }, token='s')
    run = tick(service, now=160, token='s')[0]
    hold_coverage(service, run['run_id'], token='s')
    held = service.list_schedules(token='s')[0]
    with pytest.raises(CommandError) as rejected:
        service.schedule_command({
            'schema_version': 1, 'operation_id': 'stale-client', 'action': 'abandon_run',
            'schedule_id': plan['schedule_id'], 'expected_version': held['version'],
        }, token='s')
    assert rejected.value.code == 'invalid_command'
    assert AgentService(tmp_path, token='s').list_schedules(token='s') == [held]


def test_restart_does_not_bind_held_legacy_claim(tmp_path, monkeypatch):
    from automation.agent_scheduling import hold_coverage, tick
    from automation.schedule_runtime import ScheduleRuntime

    service = AgentService(tmp_path, token='s')
    service.schedule_command({
        'schema_version': 1, 'operation_id': 'create', 'title': 'Legacy plan', 'scope': 'topic',
        'interval_seconds': 60, 'start_at': 100, 'next_at': 160,
    }, token='s')
    run = tick(service, now=160, token='s')[0]
    hold_coverage(service, run['run_id'], token='s')
    restarted = AgentService(tmp_path, token='s')
    runtime = ScheduleRuntime(restarted, 's', {}, lambda: {})

    def unexpected_worker(*_):
        pytest.fail('A held legacy claim started another worker')

    monkeypatch.setattr(runtime, '_start_worker', unexpected_worker)
    runtime.step(now=420)
    saved = restarted.list_schedules(token='s')[0]
    assert restarted.list_turns(token='s') == []
    assert saved['covered_until'] == 100
    assert saved['active_run'] == {**run, 'status': 'coverage_pending'}
    assert saved['pending_until'] == 400


def test_offline_triggers_merge_and_resume_uncovered_range(tmp_path):
    from automation.agent_scheduling import tick, finish_run
    from hostrun.agent_service import AgentService
    service=AgentService(tmp_path,token='s')
    plan=command(service,{'schema_version':1,'operation_id':'create','title':'Plan','scope':'bounded topic','interval_seconds':60,'start_at':100,'next_at':160},token='s')
    run=tick(service,now=350,token='s')[0]
    assert (run['from_at'],run['until_at'])==(100,340)
    assert tick(service,now=470,token='s')==[]
    finish_run(service,run['run_id'],covered_until=280,token='s')
    next_run=tick(AgentService(tmp_path,token='s'),now=470,token='s')[0]
    assert (next_run['from_at'],next_run['until_at'])==(280,460)

def test_all_due_plans_are_claimed_together(tmp_path):
    from hostrun.agent_service import AgentService
    from automation.agent_scheduling import tick
    service=AgentService(tmp_path,token='s')
    for index in range(3):
        command(service,{'schema_version':1,'operation_id':str(index),'title':str(index),'scope':'topic','interval_seconds':60,'start_at':100,'next_at':160},token='s')
    assert len(tick(service,now=160,token='s'))==3
    assert tick(service,now=160,token='s')==[]

def test_claim_binding_survives_retry_without_duplicate_input(tmp_path):
    from hostrun.agent_service import AgentService
    from automation.agent_scheduling import tick, bind_run
    service=AgentService(tmp_path,token='s')
    command(service,{'schema_version':1,'operation_id':'create','title':'Plan','scope':'topic','interval_seconds':60,'start_at':100,'next_at':160},token='s')
    run=tick(service,now=160,token='s')[0]
    first=bind_run(service,run,token='s')
    assert bind_run(AgentService(tmp_path,token='s'),run,token='s')==first
    assert len(service.list_tasks(token='s'))==1
    assert len(service.list_tasks(token='s')[0]['messages'])==1

@pytest.mark.parametrize('coverage_mode',['complete','partial','malformed'])
def test_real_concurrent_schedule_workers_keep_separate_results(tmp_path,coverage_mode):
    import json, time, threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from pathlib import Path
    from hostrun import embedded_agent
    from automation.schedule_runtime import ScheduleRuntime
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            result='alpha-result' if 'alpha' in json.dumps(request['messages']) else 'beta-result'
            content=result if coverage_mode=='malformed' else json.dumps({'schema_version':1,'result':result,'coverage':{'from_at':100,'until_at':160,'covered_until':160 if coverage_mode=='complete' else 140,'status':coverage_mode}})
            self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
            for delta,finish in [({'role':'assistant','content':content},None),({},'stop')]:
                chunk={'id':'test','object':'chat.completion.chunk','created':1,'model':'test-model','choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
                self.wfile.write(('data: '+json.dumps(chunk)+'\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    service=AgentService(tmp_path,token='s')
    embedded_agent.configure(tmp_path,provider='horizon-test',model='test-model',api_key='local-only',base_url=f'http://127.0.0.1:{server.server_port}/v1')
    runtime=ScheduleRuntime(service,'s',{'code':str(Path(__file__).resolve().parents[2])},lambda:{})
    try:
        for scope in ('alpha','beta'):
            command(service,{'schema_version':1,'operation_id':scope,'title':scope,'scope':scope,'interval_seconds':60,'start_at':100,'next_at':160},token='s')
        runtime.step(now=160)
        assert len(runtime.workers)==2
        deadline=time.monotonic()+25
        while runtime.workers and time.monotonic()<deadline:
            time.sleep(.05);runtime.step(now=160)
        assert not runtime.workers
        turns=service.list_turns(token='s')
        assert {t['result'] if coverage_mode=='malformed' else json.loads(t['result'])['result'] for t in turns}=={'alpha-result','beta-result'}
        plans=list_schedules(service,token='s')
        assert {p['covered_until'] for p in plans}=={100 if coverage_mode=='malformed' else 160 if coverage_mode=='complete' else 140}
        if coverage_mode=='malformed':assert all(p['active_run']['status']=='coverage_pending' for p in plans)
        assert all(t['status']=='completed' for t in turns)
    finally:
        runtime.stop();server.shutdown();server.server_close();thread.join()

def test_paused_run_keeps_its_claim_without_duplicating_other_plans(tmp_path):
    from automation.agent_scheduling import tick,bind_run
    service=AgentService(tmp_path,token='s')
    for name in ('first','second','third'):
        command(service,{'schema_version':1,'operation_id':name,'title':name,'scope':name,'interval_seconds':60,'start_at':100,'next_at':160},token='s')
    runs=tick(service,now=160,token='s')
    turn=bind_run(service,runs[0],token='s')
    service.transition_turn({'schema_version':1,'operation_id':'pause','turn_id':turn['turn_id'],'expected_version':1,'action':'pause'},token='s')
    new=tick(service,now=220,token='s')
    assert len(runs)==3 and new==[]
    plans=list_schedules(service,token='s')
    assert next(p for p in plans if p['schedule_id']==runs[0]['schedule_id'])['active_run']['run_id']==runs[0]['run_id']


def test_schedule_edit_is_stale_after_atomic_trigger(tmp_path):
    from automation.agent_scheduling import tick
    service=AgentService(tmp_path,token='s')
    plan=command(service,{'schema_version':1,'operation_id':'create','title':'Plan','scope':'topic','interval_seconds':60,'start_at':100,'next_at':160},token='s')
    tick(service,now=160,token='s')
    with pytest.raises(CommandError,match='Schedule changed'):
        command(service,{'schema_version':1,'operation_id':'edit','schedule_id':plan['schedule_id'],'expected_version':1,'scope':'new'},token='s')

def test_tick_and_finish_publish_events_with_coverage(tmp_path):
    import json
    from automation.agent_scheduling import tick,finish_run
    service=AgentService(tmp_path,token='s')
    command(service,{'schema_version':1,'operation_id':'create','title':'Plan','scope':'topic','interval_seconds':60,'start_at':100,'next_at':160},token='s')
    run=tick(service,now=160,token='s')[0]
    finish_run(service,run['run_id'],covered_until=150,token='s')
    with service._connect() as db:events=[json.loads(r[0])['type'] for r in db.execute('SELECT event FROM agent_events')]
    assert events==['agent.schedule_changed','agent.schedule_triggered','agent.schedule_covered']

def test_cancelled_child_does_not_enter_delegation():
    import threading
    from types import SimpleNamespace
    from hostrun.desktop_worker import DesktopWorker
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(RuntimeError, match="cancelled"):
        DesktopWorker.delegate(SimpleNamespace(_children_cancelled=cancelled), {})


def test_execution_coverage_declaration_is_strict_and_bounded():
    from automation.agent_scheduling import execution_coverage
    run={'from_at':100,'until_at':160}
    assert execution_coverage(run,'ordinary prose') is None
    assert execution_coverage(run,'{"schema_version":1,"coverage":{"from_at":100,"until_at":160,"covered_until":130,"status":"partial"}}')==130
    assert execution_coverage(run,'{"schema_version":1,"coverage":{"from_at":100,"until_at":160,"covered_until":200,"status":"complete"}}') is None

def test_cancelled_schedule_notifies_coverage_review_once(tmp_path):
    from automation.agent_scheduling import tick,bind_run
    from automation.schedule_runtime import ScheduleRuntime
    service=AgentService(tmp_path,token='s')
    command(service,{'schema_version':1,'operation_id':'create','title':'Plan','scope':'topic','interval_seconds':60,'start_at':100,'next_at':160},token='s')
    run=tick(service,now=160,token='s')[0];turn=bind_run(service,run,token='s')
    service.transition_turn({'schema_version':1,'operation_id':'cancel','turn_id':turn['turn_id'],'expected_version':turn['version'],'action':'cancel'},token='s')
    runtime=ScheduleRuntime(service,'s',{},lambda:{})
    assert runtime.step(now=160)
    assert not runtime.step(now=160)

def test_initial_empty_boundary_does_not_create_or_hold_run(tmp_path):
    from automation.agent_scheduling import tick
    service=AgentService(tmp_path,token='s')
    command(service,{'schema_version':1,'operation_id':'create','title':'Plan','scope':'topic','interval_seconds':60,'start_at':100,'next_at':100},token='s')
    assert tick(service,now=100,token='s')==[]
    assert list_schedules(service,token='s')[0]['active_run'] is None
    run=tick(service,now=160,token='s')[0]
    assert (run['from_at'],run['until_at'])==(100,160)

def test_each_timer_occurrence_runs_the_requested_prompt_in_a_new_main_session(tmp_path):
    from automation.agent_scheduling import bind_run, tick
    from automation.schedule_runtime import ScheduleRuntime
    service = AgentService(tmp_path, token='s')
    plan = command(service, {'schema_version':1,'operation_id':'timer','scope_kind':'main_task',
                   'title':'Updates','scope':'Summarize new reports','interval_seconds':60,'precision':'strict',
                   'start_at':100,'next_at':160}, token='s')
    runtime = ScheduleRuntime(service, 's', {}, lambda:{})
    runtime.stopped = True
    sessions = []
    for expected in (160, 220):
        run, = tick(service, now=220, token='s')
        assert run['until_at'] == expected
        turn = bind_run(service, run, token='s')
        assert turn['precision'] == 'strict'
        assert turn['text'] == 'Summarize new reports'
        assert turn['trigger'] == {'kind':'schedule','schedule_id':plan['schedule_id'],'at':expected}
        sessions.append(turn['session_id'])
        service.commit_turn({'schema_version':1,'operation_id':'done-'+str(expected),'turn_id':turn['turn_id'],
                             'expected_version':1,'status':'completed','result':'Finished.','error':''}, token='s')
        runtime.step(now=220)
    assert len(set(sessions)) == 2
    assert not tick(service, now=220, token='s')

def test_next_timer_session_can_start_while_previous_is_running(tmp_path):
    from automation.agent_scheduling import bind_run, tick
    service = AgentService(tmp_path, token='s')
    command(service, {'schema_version':1,'operation_id':'timer','scope_kind':'main_task',
            'title':'Each minute','scope':'Review changes','interval_seconds':60,
            'start_at':0,'next_at':60}, token='s')
    first = bind_run(service, tick(service, now=60, token='s')[0], token='s')
    second = bind_run(service, tick(service, now=120, token='s')[0], token='s')
    assert first['session_id'] != second['session_id']
    third = bind_run(service, tick(service, now=180, token='s')[0], token='s')
    assert len({first['session_id'],second['session_id'],third['session_id']})==3

def test_resuming_timer_skips_occurrences_while_paused(tmp_path):
    import time
    from automation.agent_scheduling import tick
    service = AgentService(tmp_path, token='s')
    now = int(time.time())
    plan = command(service, {'schema_version':1,'operation_id':'create','scope_kind':'main_task',
                   'title':'Timer','scope':'Task','next_at':now-300,'interval_seconds':60}, token='s')
    update = {'schema_version':1, 'schedule_id':plan['schedule_id']}
    paused = command(service, {**update,'operation_id':'pause','action':'pause','expected_version':1}, token='s')
    resumed = command(service, {**update,'operation_id':'resume','action':'resume','expected_version':paused['version']}, token='s')
    assert resumed['next_at'] >= now
    assert tick(service, now=now-1, token='s') == []

def test_claim_keeps_workspace_even_after_plan_moves(tmp_path):
    from automation.agent_scheduling import tick, bind_run
    from cache.task_cache import TaskCache
    first, second = tmp_path / 'first', tmp_path / 'second'
    first.mkdir()
    second.mkdir()
    service = AgentService(tmp_path / 'profile', token='s')
    plan = command(service, dict(schema_version=1, operation_id='create', scope_kind='main_task',
        title='Observation', scope='Check tides', interval_seconds=60, next_at=160,
        workspace=str(first)), token='s')
    claim, = tick(service, now=160, token='s')
    updated = command(service, dict(schema_version=1, operation_id='move', schedule_id=plan['schedule_id'],
        expected_version=list_schedules(service, token='s')[0]['version'], workspace=str(second)), token='s')
    assert updated['workspace'] == str(second)
    turn = bind_run(service, claim, token='s')
    assert turn['workspace'] == service.read_task(turn['task_id'], token='s')['workspace'] == str(first)
    receipt = TaskCache(service.home, task=turn).put(b'original', 'text/plain')
    from pathlib import Path
    assert Path(receipt['file_path']).is_relative_to(first / '.horizon-agent')

def test_missing_schedule_workspace_leaves_claim_recoverable(tmp_path):
    from automation.schedule_runtime import ScheduleRuntime
    directory = tmp_path / 'project'
    directory.mkdir()
    service = AgentService(tmp_path / 'profile', token='s')
    plan = command(service, dict(schema_version=1, operation_id='create', scope_kind='main_task',
        title='Tides', scope='Read tides', interval_seconds=60, next_at=160,
        workspace=str(directory)), token='s')
    directory.rename(tmp_path / 'offline')
    runtime = ScheduleRuntime(service, 's', {}, None)
    runtime.step(now=160)
    assert list_schedules(service, token='s')[0]['schedule_id'] == plan['schedule_id']
    assert service.list_tasks(token='s') == []
    (tmp_path / 'offline').rename(directory)
    launched = []
    runtime._start_worker = lambda identity, turn: launched.append(turn)
    runtime.step(now=160)
    assert [turn['workspace'] for turn in launched] == [str(directory)]

def test_workspace_schedule_claim_and_conversation_reopen_together(tmp_path):
    from automation.agent_scheduling import bind_run, tick
    from hostrun.agent.workspace_agent_service import WorkspaceAgentService

    home = tmp_path / "profile"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    application = AgentService(home, token="s")
    conversations = WorkspaceAgentService(application, lambda: [workspace])
    application.schedule_command({
        "schema_version": 1, "operation_id": "create", "title": "Workspace plan",
        "scope": "bounded topic", "interval_seconds": 60, "start_at": 100,
        "next_at": 160, "workspace": str(workspace),
    }, token="s")
    [run] = tick(application, now=160, token="s")

    first = bind_run(application, run, token="s", conversations=conversations)

    reopened_application = AgentService(home, token="s")
    reopened = WorkspaceAgentService(reopened_application, lambda: [workspace])
    assert bind_run(reopened_application, run, token="s", conversations=reopened) == first
    assert not reopened_application.list_tasks(token="s")
    assert AgentService(workspace / ".horizon", token="s").list_turns(token="s") == [first]
