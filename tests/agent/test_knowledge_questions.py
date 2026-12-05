from hostrun.agent_service import AgentService
from hostrun.desktop_services.knowledge_questions import KnowledgeQuestions
from hostrun.domain_operations import _DesktopOperations
from library.locations import PediaLocations
from library.pedia.knowledge_cards import KnowledgeCardService


def test_cross_collection_question_conflict_applies_nothing(tmp_path):
    home, workspace = tmp_path / 'data', tmp_path / 'project'
    locations = PediaLocations(workspace, home)
    locations.current('archive')
    service = AgentService(home, token='test')
    task = service.begin_turn(dict(schema_version=1, operation_id='seed', text='Task', workspace=str(workspace),
                                   draft=True, expected_version=1), token='test')
    service.commit_turn(dict(schema_version=1, operation_id='finish', turn_id=task['turn_id'],
                             expected_version=1, status='completed'), token='test')
    task = service.read_task(task['task_id'], token='test')
    cards = KnowledgeCardService(home, token='test', locations=locations)
    library = _DesktopOperations(cards, token='test', locations=locations).library
    owners, entries = [], []
    for name in ('Alpha', 'Beta'):
        owner = locations.create_pedia(name, str(tmp_path / name), 'private')['identity']
        locations.set_pedia_active(str(workspace), owner, True)
        with locations.read_pedia(owner):
            entries.append(cards.create(dict(schema_version=1, operation_id=name, title=name,
                                             content='Original'), token='test'))
        owners.append(owner)
    questions = KnowledgeQuestions(service, library, 'test')
    changes = [dict(owner=owner, kind='term', action='update', id=entry['card_id'],
                    fields={'content':'Proposed'}) for owner, entry in zip(owners, entries, strict=True)]
    preview = questions.start(task['task_id'], 'round-a', changes)
    assert preview['questions'][0]['comparison']['before']['content'] == 'Original'
    assert preview['questions'][0]['comparison']['after']['content'] == 'Proposed'
    with locations.read_pedia(owners[1]):
        cards.update(dict(schema_version=1, operation_id='external', card_id=entries[1]['card_id'],
                          expected_version=1, content='Manual edit'), token='test')
    service.change_questions(task['task_id'], 'draft', {'id':'round-a','index':1,'collapsed':False,
        'answers':[{'selected':[0]},{'selected':[0]}]}, token='test')
    turn = questions.submit(dict(schema_version=1, operation_id='submit', task_id=task['task_id'],
                                 expected_version=task['version'], question_round_id='round-a'))
    assert turn['knowledge_resolution']['status'] == 'conflict'
    assert questions.submit(dict(schema_version=1, operation_id='submit', task_id=task['task_id'],
                                 expected_version=task['version'], question_round_id='round-a')) == turn
    with locations.read_pedia(owners[0]):
        assert cards.view(entries[0]['card_id'], token='test')['content'] == 'Original'
    with locations.read_pedia(owners[1]):
        assert cards.view(entries[1]['card_id'], token='test')['content'] == 'Manual edit'
    retry = service.question_round(task['task_id'], token='test')
    assert '同时修改' in retry['questions'][0]['text']


def test_approval_commits_exact_preview_and_custom_answer_needs_fresh_approval(tmp_path):
    home, workspace = tmp_path / 'data', tmp_path / 'project'
    locations = PediaLocations(workspace, home)
    locations.current('archive')
    service = AgentService(home, token='test')
    turn = service.begin_turn(dict(schema_version=1, operation_id='seed', text='Task', workspace=str(workspace),
                                   draft=True, expected_version=1), token='test')
    service.commit_turn(dict(schema_version=1, operation_id='finish', turn_id=turn['turn_id'],
                             expected_version=1, status='completed'), token='test')
    task = service.read_task(turn['task_id'], token='test')
    cards = KnowledgeCardService(home, token='test', locations=locations)
    library = _DesktopOperations(cards, token='test', locations=locations).library
    owner = locations.create_pedia('Test', str(tmp_path / 'knowledge'), 'private')['identity']
    locations.set_pedia_active(str(workspace), owner, True)
    questions = KnowledgeQuestions(service, library, 'test')
    preview = questions.start(task['task_id'], 'approval', [
        dict(owner=owner, kind='term', action='create', fields={'title':'Approved','content':'New content'}),
        dict(owner=owner, kind='term', action='create', fields={'title':'Revise','content':'Draft'}),
        dict(owner=owner, kind='term', action='create', fields={'title':'Declined','content':'Draft'}),
    ])
    assert preview['questions'][0]['comparison']['before'] is None
    with locations.read_pedia(owner):
        assert cards.list(token='test') == []
    service.change_questions(task['task_id'], 'draft', {'id':'approval','index':2,'collapsed':False,
        'answers':[{'selected':[0]},{'custom':'  Revise first  '},{'selected':[1]}]}, token='test')
    command = dict(schema_version=1, operation_id='submit', task_id=task['task_id'],
                   expected_version=task['version'], question_round_id='approval')
    answer = questions.submit(command)
    assert answer['knowledge_resolution'] == {'status':'answered','applied':1,'revise':True}
    assert questions.submit(command) == answer
    assert '  Revise first  ' in answer['text']
    expected_id = preview['questions'][0]['comparison']['after']['card_id']
    with locations.read_pedia(owner):
        assert [(entry['card_id'],entry['title'],entry['version']) for entry in cards.list(token='test')] == [
            (expected_id,'Approved',1)]
    task = service.read_task(task['task_id'], token='test')
    applied = task['question_round_history'][-1]['applied_knowledge_changes']
    assert len(applied) == 1 and applied[0]['id'] == expected_id
