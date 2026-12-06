import pytest

from hostrun.agent_service import AgentService


def test_resume_rejects_turn_whose_task_history_has_advanced(tmp_path):
    from hostrun.agent_service import CommandError
    service = AgentService(tmp_path, token='s')
    task = service.create_task({'schema_version':1,'operation_id':'p','title':'p'}, token='s')
    service.begin_turn({'schema_version':1,'operation_id':'t','task_id':task['task_id'],'expected_version':1,'text':'old'}, token='s')
    turn = service.commit_turn({'schema_version':1,'operation_id':'fail','turn_id':'t','expected_version':1,'status':'recovery_required'}, token='s')
    service.append_message({'schema_version':1,'operation_id':'later','task_id':task['task_id'],'expected_version':2,'role':'You','text':'later history'}, token='s')
    with pytest.raises(CommandError, match='cannot resume'):
        service.transition_turn({'schema_version':1,'operation_id':'resume','turn_id':'t','expected_version':turn['version'],'action':'resume'}, token='s')
    assert service.list_turns(token='s')[0]['status'] == 'recovery_required'


@pytest.mark.parametrize('status', ['paused', 'recovery_required', 'failed'])
def test_unfinished_turn_requires_continue_or_abandon_before_new_input(tmp_path, status):
    from hostrun.agent_service import CommandError
    service = AgentService(tmp_path, token='s')
    task = service.create_task({'schema_version':1,'operation_id':'p','title':'p'}, token='s')
    turn = service.begin_turn({'schema_version':1,'operation_id':'t','task_id':task['task_id'],'expected_version':1,'text':'original'}, token='s')
    if status == 'paused':
        turn = service.transition_turn({'schema_version':1,'operation_id':'pause','turn_id':'t','expected_version':1,'action':'pause'}, token='s')
    else:
        turn = service.commit_turn({'schema_version':1,'operation_id':'fail','turn_id':'t','expected_version':1,'status':status}, token='s')
    with pytest.raises(CommandError, match='Continue or abandon'):
        service.begin_turn({'schema_version':1,'operation_id':'new','task_id':task['task_id'],'expected_version':2,'text':'later'}, token='s')
    resumed = service.transition_turn({'schema_version':1,'operation_id':'resume','turn_id':'t','expected_version':turn['version'],'action':'resume'}, token='s')
    service.commit_turn({'schema_version':1,'operation_id':'complete','turn_id':'t','expected_version':resumed['version'],'status':'completed','result':'original answer'}, token='s')
    assert service.list_tasks(token='s')[0]['messages'] == [{'role':'You','text':'original','turn_id':'t'},{'role':'Horizon','text':'original answer','turn_id':'t'}]


def test_desktop_home_is_stable_and_independent_of_install(monkeypatch, tmp_path):
    from hostrun.agent_service import desktop_home
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local'))
    monkeypatch.delenv('HORIZON_HOME', raising=False)
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    monkeypatch.setenv('HOME', str(tmp_path))
    assert desktop_home() == tmp_path / '.horizon'
    monkeypatch.setenv('HORIZON_HOME', str(tmp_path / 'custom'))
    assert desktop_home() == tmp_path / 'custom'


def test_authenticated_creation_survives_restart_and_duplicate(tmp_path):
    service = AgentService(tmp_path, token='secret')
    command = {'schema_version': 1, 'operation_id': 'create-1', 'title': 'Research'}
    with pytest.raises(PermissionError):
        service.create_task(command, token='wrong')
    assert service.list_tasks(token='secret') == []
    task = service.create_task(command, token='secret')
    reopened = AgentService(tmp_path, token='next-launch')
    assert reopened.create_task(command, token='next-launch') == task
    assert reopened.list_tasks(token='next-launch') == [task]
    assert len(reopened.events(token='next-launch')) == 1


def test_conflicting_operation_and_unknown_schema_do_not_change_tasks(tmp_path):
    service = AgentService(tmp_path, token='secret')
    command = {'schema_version': 1, 'operation_id': 'create-1', 'title': 'Research'}
    task = service.create_task(command, token='secret')
    with pytest.raises(ValueError, match='conflicts'):
        service.create_task({**command, 'title': 'Different'}, token='secret')
    with pytest.raises(ValueError, match='schema_version'):
        service.create_task({**command, 'schema_version': 2}, token='secret')
    assert service.list_tasks(token='secret') == [task]
    assert len(service.events(token='secret')) == 1


@pytest.mark.parametrize('phase,committed', [('before_commit', False), ('after_commit', True)])
def test_interrupted_creation_is_recoverable_without_duplicate_event(tmp_path, phase, committed):
    def interrupt(point):
        if point == phase:
            raise RuntimeError('interrupted')
    service = AgentService(tmp_path, token='secret', transaction_observer=interrupt)
    command = {'schema_version': 1, 'operation_id': 'retry', 'title': 'Research'}
    with pytest.raises(RuntimeError, match='interrupted'):
        service.create_task(command, token='secret')
    reopened = AgentService(tmp_path, token='new')
    assert len(reopened.list_tasks(token='new')) == int(committed)
    assert len(reopened.events(token='new')) == int(committed)
    result = reopened.create_task(command, token='new')
    assert reopened.list_tasks(token='new') == [result]
    assert len(reopened.events(token='new')) == 1


def test_fresh_desktop_home_can_inspect_embedded_runtime(tmp_path):
    from hostrun import embedded_agent
    code = tmp_path / 'installation'
    (code / 'runtime').mkdir(parents=True)
    (code / 'runtime/node.exe').touch()
    (code / 'src/agent/pi/dist').mkdir(parents=True)
    (code / 'src/agent/pi/dist/main.js').touch()
    facts = embedded_agent.runtime(tmp_path / 'fresh-data', code=code)
    assert facts['ok']
    assert facts['configured'] is False


def test_messages_persist_and_retry_once(tmp_path):
    service = AgentService(tmp_path, token='secret')
    task = service.create_task({'schema_version': 1, 'operation_id': 'create', 'title': 'New'}, token='secret')
    cmd = {'schema_version': 1, 'operation_id': 'message', 'task_id': task['task_id'], 'role': 'You', 'text': 'Hello', 'expected_version': 1}
    with pytest.raises(PermissionError):
        service.append_message(cmd, token='wrong')
    result = service.append_message(cmd, token='secret')
    reopened = AgentService(tmp_path, token='next')
    assert reopened.append_message(cmd, token='next') == result
    assert reopened.list_tasks(token='next')[0]['messages'] == [{'role': 'You', 'text': 'Hello'}]
    assert len(reopened.events(token='next')) == 2


def test_stale_message_version_does_not_change_committed_task(tmp_path):
    service = AgentService(tmp_path, token='secret')
    task = service.create_task({'schema_version': 1, 'operation_id': 'create', 'title': 'New'}, token='secret')
    command = {'schema_version': 1, 'operation_id': 'message', 'task_id': task['task_id'], 'role': 'You', 'text': 'Hello', 'expected_version': 0}
    with pytest.raises(ValueError, match='expected_version'):
        service.append_message(command, token='secret')
    assert service.list_tasks(token='secret') == [task]
    assert len(service.events(token='secret')) == 1

@pytest.mark.parametrize('method,command,code', [
    ('create_task', None, 'invalid_command'),
    ('append_message', [], 'invalid_command'),
    ('create_task', {'schema_version': True, 'operation_id': 'bad', 'title': 'Bad'}, 'unsupported_schema'),
    ('append_message', {'schema_version': 1, 'operation_id': 'bad', 'role': 'You', 'text': 'Bad', 'task_id': []}, 'invalid_command'),
])
def test_malformed_commands_return_stable_errors_without_writes(tmp_path, method, command, code):
    from hostrun.agent_service import CommandError
    service = AgentService(tmp_path, token='secret')
    with pytest.raises(CommandError) as error:
        getattr(service, method)(command, token='secret')
    assert error.value.code == code
    assert service.list_tasks(token='secret') == []
    assert service.events(token='secret') == []

def test_task_has_stable_distinct_session_identity(tmp_path):
    service = AgentService(tmp_path, token='secret')
    first = service.create_task({'schema_version': 1, 'operation_id': 'a', 'title': 'A'}, token='secret')
    second = service.create_task({'schema_version': 1, 'operation_id': 'b', 'title': 'B'}, token='secret')
    assert first['session_id'] != second['session_id']
    reopened = AgentService(tmp_path, token='next')
    assert {t['task_id']: t['session_id'] for t in reopened.list_tasks(token='next')} == {
        first['task_id']: first['session_id'], second['task_id']: second['session_id']}

def test_existing_tasks_gain_session_identity_without_losing_messages(tmp_path):
    import json
    import sqlite3
    service = AgentService(tmp_path, token='secret')
    task = service.create_task({'schema_version': 1, 'operation_id': 'old', 'title': 'Old'}, token='secret')
    task.pop('session_id')
    with sqlite3.connect(tmp_path / 'horizon.sqlite3') as db:
        db.execute('UPDATE agent_tasks SET result=?', (json.dumps(task),))
    first = AgentService(tmp_path, token='new').list_tasks(token='new')[0]
    second = AgentService(tmp_path, token='again').list_tasks(token='again')[0]
    assert first['session_id'] == second['session_id']
    assert first['messages'] == task['messages']

def test_child_results_are_isolated_replayable_and_persistent(tmp_path):
    service = AgentService(tmp_path, token='s')
    task = service.create_task({'schema_version':1,'operation_id':'p','title':'parent'},token='s')
    cmd = {'schema_version':1,'operation_id':'c1','task_id':task['task_id'],'role':'char-executor','input_text':'read contract','input_version':1}
    child = service.start_child(cmd,token='s')
    assert child['parent_session_id'] == task['session_id']
    assert child['session_id'] != task['session_id']
    assert service.start_child(cmd,token='s') == child
    with pytest.raises(ValueError):
        service.finish_child({'schema_version':1,'operation_id':'stale-finish','child_id':child['child_id'],'expected_version':0,'status':'succeeded'}, token='s')
    done = service.finish_child({'schema_version':1,'operation_id':'f1','expected_version':1,'child_id':child['child_id'],'status':'succeeded','result':'read complete'},token='s')
    other = service.start_child({**cmd,'operation_id':'c2','role':'char-reviewer'},token='s')
    service.finish_child({'schema_version':1,'operation_id':'f2','expected_version':1,'child_id':other['child_id'],'status':'failed','error':'provider failed'},token='s')
    reopened = AgentService(tmp_path,token='new')
    children = reopened.list_children(task['task_id'],token='new')
    assert children[0] == done
    assert children[1]['status'] == 'failed'
    assert children[0]['artifact_ref'] == child['artifact_ref']
    assert len(reopened.events(token='new')) == 5
    with pytest.raises(ValueError): service.start_child({**cmd,'operation_id':'bad','role':'keeper'},token='s')
    with pytest.raises(ValueError): service.start_child({**cmd,'operation_id':'stale','input_version':2},token='s')
    with pytest.raises(PermissionError): service.list_children(task['task_id'],token='wrong')

@pytest.mark.parametrize('phase,committed', [('before_commit',False),('after_commit',True)])
def test_child_commit_fault_replay_preserves_single_result(tmp_path,phase,committed):
    service=AgentService(tmp_path,token='s')
    task=service.create_task({'schema_version':1,'operation_id':'p','title':'parent'},token='s')
    def interrupt(point):
        if point==phase: raise RuntimeError('interrupted')
    faulty=AgentService(tmp_path,token='s',transaction_observer=interrupt)
    command={'schema_version':1,'operation_id':'c','task_id':task['task_id'],'role':'char-executor','input_text':'read','input_version':1}
    with pytest.raises(RuntimeError): faulty.start_child(command,token='s')
    reopened=AgentService(tmp_path,token='s')
    assert len(reopened.list_children(task['task_id'],token='s'))==int(committed)
    child=reopened.start_child(command,token='s')
    assert reopened.list_children(task['task_id'],token='s')==[child]
    assert len(reopened.events(token='s'))==2
    with pytest.raises(ValueError): reopened.start_child({**command,'input_text':'changed'},token='s')



def test_turn_recovery_commits_messages_once(tmp_path):
    service = AgentService(tmp_path, token='s')
    task = service.create_task({'schema_version':1,'operation_id':'create','title':'test'},token='s')
    command = {'schema_version':1,'operation_id':'send','task_id':task['task_id'],'expected_version':1,'text':'hello'}
    turn = service.begin_turn(command,token='s')
    assert service.begin_turn(command,token='s') == turn
    service = AgentService(tmp_path,token='s')
    assert service.recoverable_turns(token='s') == [turn]
    finish = {'schema_version':1,'operation_id':'finish','turn_id':turn['turn_id'],'expected_version':1,'status':'completed','result':'answer','error':''}
    done = service.commit_turn(finish,token='s')
    assert service.commit_turn(finish,token='s') == done
    assert not service.recoverable_turns(token='s')
    assert [m['text'] for m in service.list_tasks(token='s')[0]['messages']] == ['hello','answer']


@pytest.mark.parametrize('phase,committed',[('before_commit',False),('after_commit',True)])
def test_turn_commit_survives_process_exit(tmp_path,phase,committed):
    import subprocess,sys,json
    service=AgentService(tmp_path,token='s')
    task=service.create_task({'schema_version':1,'operation_id':'create','title':'test'},token='s')
    turn=service.begin_turn({'schema_version':1,'operation_id':'send','task_id':task['task_id'],'expected_version':1,'text':'hello'},token='s')
    command={'schema_version':1,'operation_id':'finish','turn_id':turn['turn_id'],'expected_version':1,'status':'completed','result':'answer'}
    script="import os,json,sys; from hostrun.agent_service import AgentService; s=AgentService(sys.argv[1],token='s',transaction_observer=lambda p: os._exit(71) if p==sys.argv[2] else None); s.commit_turn(json.loads(sys.argv[3]),token='s')"
    run=subprocess.run([sys.executable,'-X','utf8','-c',script,str(tmp_path),phase,json.dumps(command)],timeout=20)
    assert run.returncode==71
    restored=AgentService(tmp_path,token='s')
    assert (len(restored.list_tasks(token='s')[0]['messages'])==2) == committed
    restored.commit_turn(command,token='s')
    assert [m['text'] for m in restored.list_tasks(token='s')[0]['messages']]==['hello','answer']
    assert not restored.recoverable_turns(token='s')


def test_turn_attempt_snapshots_preserve_previous_versions(tmp_path):
    service=AgentService(tmp_path,token='s')
    task=service.create_task({'schema_version':1,'operation_id':'create','title':'test'},token='s')
    turn=service.begin_turn({'schema_version':1,'operation_id':'send','task_id':task['task_id'],'expected_version':1,'text':'hello'},token='s')
    for version in (1,2):
        service.attempt_turn({'schema_version':1,'operation_id':f'attempt-{version}','turn_id':turn['turn_id'],'snapshots':{'knowledge':{'provider':'development_empty','version':version}}},token='s')
    state=service.recoverable_turns(token='s')[0]
    assert [a['snapshots']['knowledge']['version'] for a in state['attempts']]==[1,2]
    assert state['input_version']==turn['input_version']


def test_turn_dto_and_unfinished_child_snapshot_refresh(tmp_path):
    service = AgentService(tmp_path, token='s')
    task = service.create_task({'schema_version':1,'operation_id':'p','title':'p'},token='s')
    begin = {'schema_version':1,'operation_id':'turn','task_id':task['task_id'],'expected_version':1,'text':'work'}
    turn = service.begin_turn(begin,token='s')
    assert turn['operation_id']=='turn' and turn['entity_id']=='turn'
    assert service.begin_turn(begin,token='s')==turn
    attempt = {'schema_version':1,'operation_id':'attempt','turn_id':'turn','snapshots':{'knowledge':{'version':2}}}
    observed=service.attempt_turn(attempt,token='s')
    assert observed['operation_id']=='attempt' and observed['entity_id']=='turn'
    assert service.attempt_turn(attempt,token='s')==observed
    child=service.start_child({'schema_version':1,'operation_id':'child','task_id':task['task_id'],'input_version':2,'role':'char-executor','input_text':'read','snapshots':{'knowledge':{'version':1}}},token='s')
    child=service.attempt_child({'schema_version':1,'operation_id':'retry','child_id':child['child_id'],'expected_version':1,'snapshots':{'knowledge':{'version':2}}},token='s')
    assert child['operation_id']=='retry'
    assert service.attempt_child({'schema_version':1,'operation_id':'retry','child_id':child['child_id'],'expected_version':1,'snapshots':{'knowledge':{'version':2}}},token='s') == child
    assert child['snapshots']['knowledge']['version']==2
    done=service.finish_child({'schema_version':1,'operation_id':'finish','child_id':child['child_id'],'expected_version':1,'status':'succeeded','result':'read'},token='s')
    with pytest.raises(ValueError):
        service.attempt_child({'schema_version':1,'operation_id':'late','child_id':child['child_id'],'expected_version':2,'snapshots':{'knowledge':{'version':3}}},token='s')
    assert service.list_children(task['task_id'],token='s')[0]['snapshots']==done['snapshots']
    commit={'schema_version':1,'operation_id':'commit','turn_id':'turn','expected_version':1,'status':'completed','result':'done'}
    result=service.commit_turn(commit,token='s')
    assert result['entity_id']=='turn' and result['operation_id']=='commit'
    assert service.commit_turn(commit,token='s')==result


def test_pause_resume_cancel_persist_and_reject_late_results(tmp_path):
    service=AgentService(tmp_path,token='s')
    task=service.create_task({'schema_version':1,'operation_id':'p','title':'p'},token='s')
    turn=service.begin_turn({'schema_version':1,'operation_id':'t','task_id':task['task_id'],'expected_version':1,'text':'work'},token='s')
    child=service.start_child({'schema_version':1,'operation_id':'c','task_id':task['task_id'],'input_version':2,'role':'char-executor','input_text':'read'},token='s')
    paused=service.transition_turn({'schema_version':1,'operation_id':'pause','turn_id':'t','expected_version':1,'action':'pause'},token='s')
    assert not AgentService(tmp_path,token='new').recoverable_turns(token='new')
    with pytest.raises(ValueError): service.finish_child({'schema_version':1,'operation_id':'late','child_id':child['child_id'],'expected_version':1,'status':'succeeded','result':'late'},token='s')
    resumed=service.transition_turn({'schema_version':1,'operation_id':'resume','turn_id':'t','expected_version':paused['version'],'action':'resume'},token='s')
    assert service.recoverable_turns(token='s')[0]['status']=='running'
    cancelled=service.transition_turn({'schema_version':1,'operation_id':'cancel','turn_id':'t','expected_version':resumed['version'],'action':'cancel'},token='s')
    assert cancelled['status']=='cancelled'
    assert service.list_children(task['task_id'],token='s')[0]['status']=='cancelled'
    with pytest.raises(ValueError): service.commit_turn({'schema_version':1,'operation_id':'late-turn','turn_id':'t','expected_version':resumed['version'],'status':'completed','result':'late'},token='s')
    assert len(service.list_tasks(token='s')[0]['messages'])==1


def test_manual_resume_keeps_completed_child_and_retries_failed_child(tmp_path):
    service=AgentService(tmp_path,token='s')
    task=service.create_task({'schema_version':1,'operation_id':'p','title':'p'},token='s')
    turn=service.begin_turn({'schema_version':1,'operation_id':'t','task_id':task['task_id'],'expected_version':1,'text':'work'},token='s')
    children=[]
    for index,status in enumerate(('succeeded','failed')):
        c=service.start_child({'schema_version':1,'operation_id':f'c{index}','task_id':task['task_id'],'input_version':2,'role':'char-executor','input_text':str(index)},token='s')
        children.append(service.finish_child({'schema_version':1,'operation_id':f'f{index}','child_id':c['child_id'],'expected_version':1,'status':status,'result':'retained' if index==0 else ''},token='s'))
    failed=service.commit_turn({'schema_version':1,'operation_id':'fail','turn_id':'t','expected_version':1,'status':'recovery_required','error':'quota','failure':{'category':'quota','retryable':False,'attempts':1,'message':'quota'}},token='s')
    assert failed['failure']['category']=='quota'
    resumed=service.transition_turn({'schema_version':1,'operation_id':'resume','turn_id':'t','expected_version':failed['version'],'action':'resume'},token='s')
    latest=service.list_children(task['task_id'],token='s')
    assert latest[0]==children[0]
    assert latest[1]['child_id']==children[1]['child_id'] and latest[1]['status']=='running'
    assert latest[1]['version']>children[1]['version']
    assert resumed['turn_id']==turn['turn_id'] and len(service.list_tasks(token='s')[0]['messages'])==1

def test_retriever_assignments_with_same_prompt_keep_distinct_results(tmp_path):
    service = AgentService(tmp_path, token='s')
    parent = service.create_task({'schema_version': 1, 'operation_id': 'p', 'title': 'parent'}, token='s')
    assignment = {'schema_version': 1, 'task_id': parent['task_id'], 'role': 'char-executor',
                  'input_text': 'same search', 'input_version': 1}
    children = [service.start_child({**assignment, 'operation_id': key}, token='s') for key in ('a', 'b')]
    for child in reversed(children):
        label = child['start_operation_id']
        service.finish_child({'schema_version': 1, 'operation_id': 'finish-' + label,
                              'expected_version': 1, 'child_id': child['child_id'], 'status': 'succeeded',
                              'result': label}, token='s')
    assert {row['start_operation_id']: row['result'] for row in service.list_children(
        parent['task_id'], token='s')} == {'a': 'a', 'b': 'b'}

def test_required_child_delivery_rejects_text_and_wrong_typed_values(tmp_path):
    import json
    service = AgentService(tmp_path, token='s')
    parent = service.create_task({'schema_version': 1, 'operation_id': 'p', 'title': 'parent'}, token='s')
    envelope = {'prompt':'find the material', 'instances':[], 'requiredTypes':['material-list']}
    child = service.start_child({'schema_version':1, 'operation_id':'find', 'task_id':parent['task_id'],
                                 'input_version':1, 'role':'char-executor', 'input_text':json.dumps(envelope)}, token='s')
    finish = {'schema_version':1,'operation_id':'return','expected_version':1,'child_id':child['child_id'],
              'status':'succeeded','result':'Found it'}
    for instances in ([], [{'type':'material-list','value':{'ids':[1]}}]):
        with pytest.raises(ValueError):
            service.finish_child({**finish,'instances':instances}, token='s')
    instances = [{'type':'material-list','value':{'ids':['M2','M1']}}]
    assert service.finish_child({**finish,'instances':instances}, token='s')['instances'] == instances

def test_unsolicited_reconciliation_cannot_be_committed_as_a_librarian_delivery(tmp_path):
    import json
    service = AgentService(tmp_path, token='s')
    parent = service.create_task({'schema_version':1,'operation_id':'p','title':'parent'}, token='s')
    child = service.start_child({'schema_version':1,'operation_id':'child','task_id':parent['task_id'],
        'input_version':1,'role':'char-executor','input_text':json.dumps({'prompt':'Read a term','instances':[]})},token='s')
    data = {'report_id':'r-sample','outcome':'no_match','matches':[]}
    with pytest.raises(ValueError, match='assigned'):
        service.finish_child({'schema_version':1,'operation_id':'f','expected_version':1,'child_id':child['child_id'],
            'status':'succeeded','result':'No match','instances':[{'type':'report-reconciliation','value':data}]}, token='s')

def test_mutually_exclusive_writer_outcomes_are_rejected_before_child_creation(tmp_path):
    import json
    service = AgentService(tmp_path, token='s')
    parent = service.create_task({'schema_version':1,'operation_id':'p','title':'parent'}, token='s')
    item = {'type':'article-selection', 'value':{'topic':'One','materials':[]}}
    envelope = {'prompt':'Write', 'instances':[item], 'requiredTypes':['article-draft','evidence-gap']}
    cmd = {'schema_version':1,'operation_id':'child','task_id':parent['task_id'],
           'input_version':1,'role':'char-executor','input_text':json.dumps(envelope)}
    with pytest.raises(ValueError, match="article-draft or evidence-gap"):
        service.start_child(cmd,token='s')
    assert service.list_children(parent['task_id'], token='s') == []
    for index, required in enumerate([[], ['article-draft'], ['evidence-gap']]):
        envelope['requiredTypes'] = required
        service.start_child({**cmd,'operation_id':str(index),'input_text':json.dumps(envelope)},token='s')

def test_dispatch_rejects_reserved_result_without_its_context(tmp_path):
    import json
    service = AgentService(tmp_path, token="s")
    task = service.create_task({"schema_version":1,"operation_id":"p","title":"Parent"},token="s")
    for role, result, required_input in [("char-executor","article-draft","article-selection"),
                                         ("char-executor","article-review","char-reviewer.*article-draft")]:
        envelope = {"prompt":"Deliver the result","instances":[],"requiredTypes":[result]}
        with pytest.raises(ValueError, match=required_input):
            service.start_child({"schema_version":1,"operation_id":role,"task_id":task["task_id"],
                "input_version":1,"role":role,"input_text":json.dumps(envelope)},token="s")
    assert service.list_children(task["task_id"],token="s") == []


@pytest.mark.parametrize("role,instance,output", [
    ("char-executor", {"type":"material-list","value":{"ids":[]}}, "article-selection"),
    ("char-reviewer", {"type":"article-draft","value":{"topic":"Report","cache_ref":"cache:x","covered_materials":[]}}, "article-review"),
    ("char-executor", {"type":"report-reconciliation-request","value":{"report_id":"r-sample"}}, "report-reconciliation"),
])
def test_bound_context_rejects_incompatible_extra_requirement(tmp_path, role, instance, output):
    import json
    service = AgentService(tmp_path, token="s")
    parent = service.create_task({"schema_version":1,"operation_id":"p","title":"Task"}, token="s")
    cmd = {"schema_version":1,"operation_id":"c","task_id":parent["task_id"],"input_version":1,"role":role}
    envelope = {"prompt":"Proceed", "instances":[instance],"requiredTypes":[output,"evidence-gap"]}
    with pytest.raises(ValueError, match="only " + output):
        service.start_child({**cmd, "input_text":json.dumps(envelope)},token="s")
    assert not service.list_children(parent["task_id"],token="s")
    envelope["requiredTypes"] = [output]
    assert service.start_child({**cmd, "input_text":json.dumps(envelope)},token="s")["status"] == "running"


def test_historical_editor_stays_readable_but_cannot_deliver_as_current_editor(tmp_path):
    import json
    import sqlite3
    from hostrun.agent_service import CommandError

    service = AgentService(tmp_path, token='s')
    task = service.create_task({'schema_version': 1, 'operation_id': 'parent', 'title': 'History'}, token='s')
    historical = {'child_id': 'old-editor', 'task_id': task['task_id'], 'role': 'editor',
                  'version': 1, 'input_version': 1, 'status': 'running'}
    with sqlite3.connect(tmp_path / 'horizon.sqlite3') as db:
        db.execute('INSERT INTO agent_children VALUES(?,?,?)',
                   (historical['child_id'], task['task_id'], json.dumps(historical)))
    reopened = AgentService(tmp_path, token='s')
    assert reopened.list_children(task['task_id'], token='s') == [historical]
    with pytest.raises(CommandError, match='Retired role'):
        reopened.finish_child({'schema_version': 1, 'operation_id': 'forge', 'child_id': 'old-editor',
                               'expected_version': 1, 'status': 'succeeded', 'result': 'review'}, token='s')
    assert reopened.list_children(task['task_id'], token='s') == [historical]


def test_turn_trace_survives_restart_and_keeps_child_calls_scoped_to_task(tmp_path):
    service = AgentService(tmp_path, token='s')
    task = service.create_task({'schema_version':1,'operation_id':'p','title':'p'}, token='s')
    service.begin_turn({'schema_version':1,'operation_id':'t','task_id':task['task_id'],'expected_version':1,'text':'what?'}, token='s')
    event = {'type':'tool_call','toolCallId':'child','name':'search','input':{'query':'graph'}}
    service.append_trace('t', event, parent='delegate', token='s')
    service.append_trace('t', {**event,'type':'tool_result','output':'found'}, parent='delegate', token='s')
    reopened = AgentService(tmp_path, token='s')
    traces = reopened.list_trace(task['task_id'], token='s')
    assert [row['type'] for row in traces] == ['tool_call', 'tool_result']
    assert traces[0]['parent'] == 'delegate' and traces[1]['output'] == 'found'
    assert reopened.list_trace('other', token='s') == []


def test_precision_migration_and_running_turn_snapshot(tmp_path):
    import sqlite3

    service = AgentService(tmp_path, token='s')
    strict, casual = [service.create_task({'schema_version': 1, 'operation_id': i, 'title': i}, token='s')
                      for i in ('strict', 'casual')]
    assert strict['precision'] == casual['precision'] == 'serious'
    with sqlite3.connect(tmp_path / 'horizon.sqlite3') as db:
        for task, enabled in ((strict, 'true'), (casual, 'false')):
            db.execute("UPDATE agent_tasks SET result=json_set(json_remove(result,'$.precision'),"
                       "'$.serious_mode',json(?)) WHERE task_id=?", (enabled, task['task_id']))
    service = AgentService(tmp_path, token='s')
    assert service.read_task(casual['task_id'], token='s')['precision'] == 'casual'
    turn = service.begin_turn({'schema_version': 1, 'operation_id': 't', 'task_id': strict['task_id'],
                               'expected_version': 1, 'text': 'hello'}, token='s')
    assert turn['precision'] == 'strict'
    service.set_precision(strict['task_id'], 'casual', token='s')
    reopened = AgentService(tmp_path, token='s')
    assert reopened.read_task(strict['task_id'], token='s')['precision'] == 'casual'
    assert reopened.read_turn(turn['turn_id'], token='s') == turn
    reopened.commit_turn({'schema_version': 1, 'operation_id': 'finish-t', 'turn_id': turn['turn_id'],
                          'expected_version': 1, 'status': 'completed', 'result': 'done'}, token='s')
    task = reopened.read_task(strict['task_id'], token='s')
    next_turn = reopened.begin_turn({'schema_version': 1, 'operation_id': 'next', 'task_id': task['task_id'],
                                    'expected_version': task['version'], 'text': 'next'}, token='s')
    assert next_turn['precision'] == 'casual'


def test_first_draft_message_creates_session_atomically(tmp_path):
    from hostrun.agent_service import CommandError
    service = AgentService(tmp_path, token='s')
    command = dict(schema_version=1, operation_id='first', draft=True, expected_version=1, text='hello')
    with pytest.raises(CommandError):
        service.begin_turn({**command, 'attachments': 'invalid'}, token='s')
    assert service.list_tasks(token='s') == []
    turn = service.begin_turn(command, token='s')
    assert service.begin_turn(command, token='s') == turn
    task, = service.list_tasks(token='s')
    assert task['task_id'] == turn['task_id']
    assert task['messages'][0]['text'] == 'hello'


def test_workspace_owns_conversation_after_first_message(tmp_path):
    workspace = tmp_path / 'project'
    workspace.mkdir()
    service = AgentService(tmp_path / 'profile', token='s')
    turn = service.begin_turn(dict(schema_version=1, operation_id='first', draft=True,
        workspace=str(workspace), expected_version=1, text='hello'), token='s')
    task = service.read_task(turn['task_id'], token='s')
    assert task['workspace'] == str(workspace)
    assert (workspace / '.horizon-agent' / task['cache_directory']).is_dir()

def test_workspace_snapshot_excludes_other_conversations(tmp_path):
    from hostrun.desktop_services.desktop_bridge import task_snapshot
    service = AgentService(tmp_path / 'profile', token='s')
    for name in ('first', 'second'):
        workspace = tmp_path / name
        workspace.mkdir()
        service.begin_turn(dict(schema_version=1, operation_id=name, draft=True,
            workspace=str(workspace), expected_version=1, text=name), token='s')
    tasks, selection = task_snapshot(service, None, workspace=str(tmp_path / 'first'), token='s')
    assert [row['title'] for row in tasks] == ['first']
    assert selection == 0

def test_desktop_displays_only_the_owning_pi_session_plan_after_restart(tmp_path):
    import sqlite3
    service = AgentService(tmp_path, token='s')
    first, second = [service.create_task({'schema_version':1, 'operation_id':name, 'title':name}, token='s')
                     for name in ('first', 'second')]
    directory = tmp_path / 'agent' / 'pi'
    directory.mkdir(parents=True, exist_ok=True)
    items = [{'id':'collect', 'text':'Collect evidence', 'status':'pending'}]
    import json
    with sqlite3.connect(directory / 'todos.sqlite') as pi:
        pi.execute('CREATE TABLE plan(session TEXT PRIMARY KEY, items TEXT NOT NULL)')
        pi.execute('INSERT INTO plan VALUES (?,?)', (first['session_id'], json.dumps(items)))
    restarted = AgentService(tmp_path, token='s')
    assert restarted.read_task(first['task_id'], token='s')['todos'] == items
    assert restarted.read_task(second['task_id'], token='s').get('todos', []) == []
    assert {t['task_id']:t.get('todos', []) for t in restarted.list_tasks(token='s')} == {
        first['task_id']:items, second['task_id']:[]}


def test_workspace_archive_survives_restart_and_preserves_history(tmp_path):
    from hostrun.desktop_bridge import task_snapshot
    from hostrun.agent_service import CommandError
    service = AgentService(tmp_path, token='s')
    turn = service.begin_turn(dict(schema_version=1, draft=True, workspace=str(tmp_path),
        operation_id='start', expected_version=1, text='潮位'), token='s')
    identity = turn['task_id']
    with pytest.raises(CommandError, match='停止'):
        service.set_archived(identity, str(tmp_path), True, token='s')
    assert service.read_turn(turn['turn_id'],token='s')['status'] == 'running'
    service.set_archived(identity, str(tmp_path), True, stop=True, token='s')
    reopened = AgentService(tmp_path, token='s')
    assert reopened.read_turn(turn['turn_id'],token='s')['status'] == 'cancelled'
    assert not task_snapshot(reopened,None,workspace=str(tmp_path),token='s')[0]
    reopened.set_archived(identity, str(tmp_path), False, token='s')
    tasks,_ = task_snapshot(reopened,None,workspace=str(tmp_path),token='s')
    assert tasks[0]['messages'][0]['text'] == '潮位'

def test_workspace_state_reopens_two_independent_same_name_conversations(tmp_path):
    from hostrun.agent_service import AgentService
    from hostrun.agent.workspace_agent_service import WorkspaceAgentService

    home = tmp_path / "profile"
    workspaces = [tmp_path / "workspace A", tmp_path / "workspace B"]
    for workspace in workspaces:
        workspace.mkdir()

    def open_service():
        return WorkspaceAgentService(AgentService(home, token="launch"), lambda: [str(workspace) for workspace in workspaces])

    service = open_service()
    turns = [
        service.begin_turn({"schema_version": 1, "operation_id": f"start-{index}",
                            "draft": True, "workspace": str(workspace), "expected_version": 1,
                            "text": "Same conversation"}, token="launch")
        for index, workspace in enumerate(workspaces)
    ]
    for index, turn in enumerate(turns):
        service.commit_turn({"schema_version": 1, "operation_id": "complete", "turn_id": turn["turn_id"],
                             "expected_version": 1, "status": "completed", "result": f"Workspace {index}"},
                            token="launch")
    service.set_archived(turns[0]["task_id"], str(workspaces[0]), True, token="launch")

    reopened = open_service()
    assert len(reopened.list_tasks(token="launch")) == 2
    assert len(reopened.list_tasks(token="launch")) == 2
    assert not AgentService(home, token="launch").list_tasks(token="launch")
    for index, workspace in enumerate(workspaces):
        [task] = AgentService(workspace / ".horizon", token="launch").list_tasks(token="launch")
        assert reopened.read_task(task["task_id"], token="launch") == task
        assert task["messages"][-1]["text"] == f"Workspace {index}"
        assert task.get("archived", False) == (index == 0)

def test_workspace_identity_distinguishes_a_move_from_an_independent_copy(tmp_path):
    import shutil
    from hostrun.agent.workspace_agent_service import WorkspaceAgentService
    from hostrun.desktop_services.workspace_identity import open_workspace
    from hostrun.agent_service import CommandError

    home = tmp_path / "profile"
    original, moved, copied = [tmp_path / name for name in ("Original", "Moved", "Copied")]
    original.mkdir()
    registry = {"active": "", "views": {}}
    service = WorkspaceAgentService(AgentService(home, token="launch"), lambda: registry["views"])
    registry = open_workspace(service, registry, original, token="launch")
    first = registry["identities"][str(original)]
    turn = service.begin_turn({"schema_version": 1, "operation_id": "pending-turn", "draft": True,
                               "workspace": str(original), "expected_version": 1,
                               "text": "Portable history"}, token="launch")

    shutil.move(original, moved)
    registry = open_workspace(service, registry, moved, token="launch")
    assert str(original) not in registry["views"]
    assert registry["identities"][str(moved)] == first
    assert service.read_turn(turn["turn_id"], token="launch")["status"] == "recovery_required"

    shutil.copytree(moved, copied)
    with pytest.raises(CommandError, match="副本"):
        open_workspace(service, registry, copied, token="launch")
    registry = open_workspace(service, registry, copied, decision="fork", token="launch")
    assert registry["identities"][str(copied)] != first
    assert registry["identities"][str(moved)] == first
    tasks = service.list_tasks(token="launch")
    assert {task["workspace"] for task in tasks} == {str(moved), str(copied)}
    assert len({task["task_id"] for task in tasks}) == 2
    assert all(task["messages"][0]["text"] == "Portable history" for task in tasks)

def test_workspace_copy_preserves_independent_strict_drafts_and_portable_file_links(tmp_path):
    import shutil
    import json
    from types import SimpleNamespace
    from hostrun.agent.workspace_agent_service import WorkspaceAgentService
    from hostrun.desktop_services.composer_references import file_candidates, referenced_files
    from hostrun.desktop_services.strict_delivery import StrictDelivery
    from hostrun.desktop_services.strict_output import StrictOutput
    from hostrun.desktop_services.term_review import ReviewRequired
    from hostrun.desktop_services.workspace_identity import inspect_workspace, open_workspace

    profile = tmp_path / "profile"
    original = tmp_path / "Original"
    original.mkdir()
    registry = {"active": "", "views": {}}
    conversations = WorkspaceAgentService(AgentService(profile, token="launch"), lambda: registry["views"])
    pedia = {"identity": "0" * 32, "name": "Portable knowledge"}
    registry = open_workspace(conversations, registry, original, token="launch", pedias=[pedia])
    document = original / "notes.txt"
    document.write_text("reference content", encoding="utf-8")
    [reference] = list(file_candidates(str(original), "notes"))
    message = f"[notes]({reference['target']}) [Term](#horizon-card/term/example)"
    turn = conversations.begin_turn({"schema_version": 1, "operation_id": "first", "draft": True,
                                     "precision": "strict", "workspace": str(original), "expected_version": 1,
                                     "text": message + f" Deliver to {original / 'formal.txt'}."}, token="launch")
    child = conversations.start_child({
        "schema_version": 1, "operation_id": "writer", "task_id": turn["task_id"],
        "input_version": turn["input_version"], "role": "char-executor",
        "input_text": json.dumps({"prompt": "Stage a formal file"}),
    }, token="launch")
    candidate = conversations.finish_child({
        "schema_version": 1, "operation_id": "proposal", "child_id": child["child_id"],
        "expected_version": child["version"], "status": "succeeded", "candidate": True,
        "result": json.dumps({"delivery": {"text": "awaiting review", "target": str(original / "formal.txt")}}),
    }, token="launch")
    source_worker = SimpleNamespace(home=profile, service=conversations, service_token="launch", task_id=turn["task_id"],
                                    library_locations=None)
    StrictDelivery(source_worker, turn).stage(candidate)
    source_pending = StrictOutput(None, turn).stage(b"awaiting review")
    conversations.draft(str(original), turn["task_id"], token="launch", value={"text": message, "files": [], "colors": {"term/example": 17}})
    assert not (original / "formal.txt").exists()

    fork = tmp_path / "Fork"
    shutil.copytree(original, fork)
    registry = open_workspace(conversations, registry, fork, token="launch", decision="fork")
    [copy_turn] = AgentService(fork / ".horizon", token="launch").list_turns(token="launch")
    assert copy_turn["status"] == "recovery_required"
    assert inspect_workspace(fork)["pedias"] == [pedia]
    copy_pending = StrictOutput(None, copy_turn).stage(b"awaiting review")
    assert copy_pending.read_bytes() == source_pending.read_bytes()
    assert copy_pending.is_relative_to(fork) and source_pending.is_relative_to(original)
    assert not (fork / "formal.txt").exists()
    copy_worker = SimpleNamespace(home=profile, service=conversations, service_token="launch",
                                  task_id=copy_turn["task_id"], library_locations=None)
    copy_delivery = StrictDelivery(copy_worker, copy_turn)
    assert copy_delivery.has_registered_delivery()
    with pytest.raises(ReviewRequired, match="仍在等待"):
        copy_delivery.result("")
    restored_target, _, _ = copy_delivery._candidate(candidate)
    assert restored_target == str(fork / "formal.txt")

    draft = conversations.draft(str(fork), copy_turn["task_id"], token="launch")
    assert draft["colors"] == {"term/example": 17}
    assert draft["text"] != message
    [file] = referenced_files(str(fork), draft["text"])
    assert file["path"] == str(fork / "notes.txt")
    conversations.draft(str(fork), copy_turn["task_id"], token="launch", value={"text": "", "files": []})
    assert conversations.draft(str(fork), copy_turn["task_id"], token="launch")["text"] == ""
    assert conversations.draft(str(original), turn["task_id"], token="launch")["text"] == message
    second_fork = tmp_path / "Second fork"
    shutil.copytree(fork, second_fork)
    registry = open_workspace(conversations, registry, second_fork, token="launch", decision="fork")
    [new_turn] = AgentService(second_fork / ".horizon", token="launch").list_turns(token="launch")
    assert conversations.draft(str(second_fork), new_turn["task_id"], token="launch")["text"] == ""
    resumed = conversations.transition_turn({
        "schema_version": 1, "operation_id": "resume-copy", "turn_id": new_turn["turn_id"],
        "expected_version": new_turn["version"], "action": "resume",
    }, token="launch")
    assert resumed["status"] == "running"
    assert conversations.read_turn(copy_turn["turn_id"], token="launch")["status"] == "recovery_required"
    assert conversations.draft(str(original), turn["task_id"], token="launch")["text"] == message
