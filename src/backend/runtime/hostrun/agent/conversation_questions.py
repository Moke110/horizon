from .agent_service import CommandError


def require(condition, message):
    if not condition:
        raise CommandError('invalid_questions', message)


def change_round(task, action, fields):
    require(isinstance(fields, dict), 'Expected question round fields')
    current = task.get('question_round')
    identity = fields.get('id')
    require(isinstance(identity, str) and identity.strip(), 'Expected question round identifier')
    if action == 'start':
        questions = fields.get('questions')
        require(isinstance(questions, list) and bool(questions), 'At least one question is required')
        for question in questions:
            require(isinstance(question, dict), 'Invalid question')
            kind, text = question.get('kind'), question.get('text')
            options = question.get('options', [])
            require(kind in ('single', 'multi', 'text') and isinstance(text, str) and text.strip(),
                    'Expected a question prompt and kind')
            require(isinstance(options, list) and all(isinstance(x, str) and x.strip() for x in options)
                    and len(options) == len(set(options)) and bool(options) == (kind != 'text'),
                    'Invalid question options')
        if current and current['id'] == identity and current['questions'] == questions:
            return current
        require(current is None, 'This conversation already has pending questions')
        require(not any(item['id'] == identity for item in task.get('question_round_history', [])),
                'Question round is already resolved')
        task['question_round'] = {'id': identity, 'questions': questions, 'index': 0,
                                  'collapsed': False, 'answers': [{} for _ in questions]}
    else:
        require(current and current['id'] == identity, 'Question round has changed')
        if action == 'withdraw':
            finish_round(task, 'withdrawn')
        else:
            require(action == 'draft', 'Unknown question round action')
            answers, index, collapsed = (fields.get(key) for key in ('answers', 'index', 'collapsed'))
            require(isinstance(answers, list) and len(answers) == len(current['questions'])
                    and type(index) is int and 0 <= index < len(answers) and type(collapsed) is bool,
                    'Invalid question progress')
            for question, answer in zip(current['questions'], answers, strict=True):
                validate_answer(question, answer, complete=False)
            current.update(index=index, collapsed=collapsed, answers=answers)
    return task.get('question_round')


def validate_answer(question, answer, *, complete):
    require(isinstance(answer, dict), 'Invalid answer')
    selected, custom = answer.get('selected', []), answer.get('custom', '')
    kind, options = question['kind'], question.get('options', [])
    require(isinstance(selected, list) and all(type(i) is int and 0 <= i < len(options) for i in selected)
            and len(selected) == len(set(selected)) and isinstance(custom, str), 'Invalid answer')
    if kind == 'single':
        require(len(selected) + bool(custom) <= 1, 'Choose one answer')
    if complete:
        require((selected or custom.strip()) and (not custom or custom.strip()), 'Answer each question')
    return [*(options[i] for i in selected), *([custom] if custom else [])]


def finish_round(task, status):
    current = task.pop('question_round')
    task.setdefault('question_round_history', []).append({**current, 'status': status})


def answer_round(task, identity):
    current = task.get('question_round')
    require(current and current['id'] == identity, 'Question round has changed')
    require(current['index'] == len(current['questions']) - 1, 'Submit from the final question')
    lines = []
    for number, (question, answer) in enumerate(zip(current['questions'], current['answers'], strict=True), 1):
        answers = validate_answer(question, answer, complete=True)
        lines.append(f"{number}. {question['text']}\n" + '\n'.join(answers))
    finish_round(task, 'answered')
    return '\n\n'.join(lines)
