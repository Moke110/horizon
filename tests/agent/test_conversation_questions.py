import pytest

from hostrun.agent_service import AgentService, CommandError


def test_question_round_recovers_drafts_and_submits_once(tmp_path):
    service = AgentService(tmp_path, token='s')
    task = service.create_task(dict(schema_version=1, operation_id='task', title='Conversation'), token='s')
    tid = task['task_id']
    questions = [
        {'text': 'Which?', 'kind': 'multi', 'options': ['First', 'Second']},
        {'text': 'Why?', 'kind': 'text'},
    ]
    service.change_questions(tid, 'start', {'id': 'round', 'questions': questions}, token='s')
    progress = {'id': 'round', 'index': 1, 'collapsed': True,
                'answers': [{'selected': [1], 'custom': ' another '}, {'custom': ' reason '}]}
    service.change_questions(tid, 'draft', progress, token='s')
    service = AgentService(tmp_path, token='s')
    assert service.question_round(tid, token='s')['answers'] == progress['answers']
    command = {'schema_version': 1, 'operation_id': 'answer', 'task_id': tid,
               'expected_version': task['version'], 'question_round_id': 'round'}
    turn = service.begin_turn(command, token='s')
    assert service.begin_turn(command, token='s') == turn
    assert ' another ' in turn['text']
    assert ' reason ' in turn['text']
    assert service.question_round(tid, token='s') is None


def test_pending_questions_allow_ordinary_chat_and_withdrawal_is_retained(tmp_path):
    service = AgentService(tmp_path, token='s')
    task = service.create_task(dict(schema_version=1, operation_id='task', title='Conversation'), token='s')
    tid = task['task_id']
    question = {'text': 'Which?', 'kind': 'single', 'options': ['First']}
    fields = {'id': 'round', 'questions': [question]}
    service.change_questions(tid, 'start', fields, token='s')
    with pytest.raises(CommandError, match='pending questions'):
        service.change_questions(tid, 'start', {**fields, 'id': 'second'}, token='s')
    command = dict(schema_version=1, operation_id='answer', task_id=tid,
                   expected_version=task['version'], question_round_id='round')
    with pytest.raises(CommandError, match='Answer each question'):
        service.begin_turn(command, token='s')
    turn = service.begin_turn(dict(schema_version=1, operation_id='ordinary', task_id=tid,
                                  expected_version=task['version'], text='Ordinary chat'), token='s')
    assert turn['text'] == 'Ordinary chat'
    assert service.question_round(tid, token='s')['id'] == 'round'
    service.change_questions(tid, 'withdraw', {'id': 'round'}, token='s')
    assert service.question_round(tid, token='s') is None
    with pytest.raises(CommandError, match='already resolved'):
        service.change_questions(tid, 'start', fields, token='s')
