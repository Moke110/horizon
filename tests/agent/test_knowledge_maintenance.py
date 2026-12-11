import pytest

from hostrun.desktop_services.knowledge_maintenance import scan_materials, maintenance_commands


def test_maintenance_commands_match_only_at_token_boundaries():
    assert maintenance_commands('目标库\n/update-term 本周材料') == ['update-term']
    assert maintenance_commands('/update-term /update-term-old https://example.test/update-term') == ['update-term']
    assert maintenance_commands('/update-term /update-term') == ['update-term']
    assert maintenance_commands('/update-qna /update-term') == ['update-qna', 'update-term']
    assert maintenance_commands('/init-terms /init-term /update-terms') == ['init-terms', 'update-terms']
    assert maintenance_commands('ordinary text') == []


def test_workspace_scan_reads_nested_material_and_excludes_private_directories(tmp_path):
    for directory in ('incoming/nested', '.horizon', 'tmp', 'runtime'):
        (tmp_path / directory).mkdir(parents=True)
        (tmp_path / directory / 'terms.txt').write_text('材料', encoding='utf8')
    (tmp_path / 'incoming' / 'broken.txt').write_bytes(b'\xff')

    materials, omitted = scan_materials(tmp_path, tmp_path, formal=True, private_roots=[tmp_path / 'runtime'])

    assert materials == [{'path': 'incoming/nested/terms.txt', 'text': '材料'}]
    assert omitted == ['incoming/broken.txt']


@pytest.mark.parametrize(("command", "cancel"), [("update-term", False), ("init-term", False), ("init-terms", True)])
@pytest.mark.parametrize("workspace_store", [False, True])
def test_maintenance_reviews_bound_collection_after_activation_changes(tmp_path, monkeypatch, command, cancel, workspace_store):
    from queue import Queue
    from types import SimpleNamespace

    from hostrun.agent_service import AgentService
    from hostrun.agent.workspace_agent_service import WorkspaceAgentService
    from hostrun.desktop_services.knowledge_maintenance import maintain_knowledge, maintenance_context
    from hostrun.desktop_services.knowledge_questions import KnowledgeQuestions
    from tests.support.domain_fixture import DomainFixture
    from library.locations import PediaLocations
    from library.pedia.knowledge_cards import KnowledgeCardService

    home, workspace = tmp_path / 'data', tmp_path / 'workspace'
    workspace.mkdir()
    (workspace / 'input').mkdir()
    (workspace / 'input' / 'source.txt').write_text('Alpha must use the revised definition. Independent and Dependent are sourced terms.', encoding='utf8')
    locations = PediaLocations(workspace, home)
    locations.current('archive')
    application = AgentService(home, token='test')
    service = WorkspaceAgentService(application, lambda: [str(workspace)]) if workspace_store else application
    turn = service.begin_turn(dict(schema_version=1, operation_id='start', text=f"/{command} Alpha input",
                                  workspace=str(workspace), draft=True, expected_version=1), token='test')
    cards = KnowledgeCardService(home, token='test', locations=locations)
    owners, entries = {}, {}
    for name in ('Alpha', 'Beta'):
        owner = locations.create_pedia(name, str(tmp_path / name), 'private')['identity']
        owners[name] = owner
        locations.set_pedia_active(str(workspace), owner, True)
        with locations.read_pedia(owner):
            entries[name] = cards.create(dict(schema_version=1, operation_id=name, title=name,
                                               content='Original'), token='test')
    worker = SimpleNamespace(home=home, service=service, service_token='test',
                             task_id=turn['task_id'], library_locations=locations, events=Queue())
    maintain_knowledge(worker, {'action': 'bind', 'owner': owners['Alpha']})
    locations.set_pedia_active(str(workspace), owners['Alpha'], False)
    seen = []

    def review(_worker, request):
        seen.append(request)
        return {'findings': [{'item_id': entries['Alpha']['card_id'], 'quote': 'revised definition',
                              'reason': 'Source differs from the committed term.'}] + (
            [{'item_id': None, 'quote': title, 'term': title, 'reason': 'New sourced term'}
             for title in ('Independent', 'Dependent')] if command == 'init-term' else [])}

    monkeypatch.setattr('hostrun.desktop_services.term_review._check', review)
    review_request = {'action': 'review', 'owner': owners['Alpha'], 'directory': 'input', 'requestId': 'materials'}
    if command.startswith('init-term'):
        assert maintain_knowledge(worker, review_request)['status'] == 'waiting_for_confirmation'
        assert maintain_knowledge(worker, {**review_request, 'requestId': 'repeat'})['status'] == 'waiting_for_confirmation'
        assert not seen
        service.commit_turn(dict(schema_version=1, operation_id='pause', turn_id=turn['turn_id'],
                                 expected_version=1, status='completed'), token='test')
        service.change_questions(worker.task_id, 'draft', {'id': 'materials', 'index': 0, 'collapsed': False,
                                 'answers': [{'selected': [int(cancel)]}]}, token='test')
        task = service.read_task(worker.task_id, token='test')
        turn = service.begin_turn(dict(schema_version=1, operation_id='confirm', task_id=worker.task_id,
                                      expected_version=task['version'], question_round_id='materials'), token='test')
    if cancel:
        assert maintain_knowledge(worker, review_request)['status'] == 'cancelled'
        assert not seen
        with locations.read_pedia(owners['Alpha']):
            assert cards.view(entries['Alpha']['card_id'], token='test')['content'] == 'Original'
        return
    result = maintain_knowledge(worker, review_request)
    assert result['status'] == 'reviewed'
    assert result['files'] == ['input/source.txt']
    assert {item['title'] for request in seen for item in request['items']} == {'Alpha'}
    assert {request['direction'] for request in seen} == {'term'}
    service.commit_turn(dict(schema_version=1, operation_id='finish', turn_id=turn['turn_id'],
                             expected_version=turn['version'], status='completed'), token='test')

    library = DomainFixture(cards, token='test', locations=locations).library
    task = service.read_task(worker.task_id, token='test')
    owner_store = service.locate('task', task['task_id'], token='test') if workspace_store else service
    questions = KnowledgeQuestions(owner_store, library, 'test')
    if workspace_store:
        assert not application.list_tasks(token='test')
        assert AgentService(workspace / '.horizon', token='test').read_task(task['task_id'], token='test')['knowledge_maintenance']
    proposal = dict(owner=owners['Alpha'], kind='term', action='update',
                    id=entries['Alpha']['card_id'], fields={'content': 'Revised'})
    changes = [proposal]
    if command == 'init-term':
        proposal['evidence_id'] = 0
        changes += [
            dict(owner=owners['Alpha'], kind='term', action='create', evidence_id=1,
                 fields={'title': 'Independent', 'content': 'Stands alone'}),
            dict(owner=owners['Alpha'], kind='term', action='create', depends_on=[0], evidence_id=2,
                 fields={'title': 'Dependent', 'content': 'Requires the new Alpha definition'}),
        ]
    if command == 'init-term' and workspace_store:
        with locations.read_pedia(owners['Alpha']):
            original = entries['Alpha']
            cards.update(dict(schema_version=1, operation_id='concurrent-edit', card_id=original['card_id'],
                              expected_version=original['version'], content='Concurrent edit'), token='test')
        partial = questions.start(worker.task_id, 'review', changes, maintenance=maintenance_context(task))
        assert partial['committed_count'] == 1
        assert partial['failed'][0]['indices'] == [0, 2]
        with locations.read_pedia(owners['Alpha']):
            assert cards.view(original['card_id'], token='test')['content'] == 'Concurrent edit'
            assert {card['title'] for card in cards.query(token='test')} == {'Alpha', 'Independent'}
        return
    preview = questions.start(worker.task_id, 'review', changes, maintenance=maintenance_context(task))
    if command == 'init-term':
        assert preview['committed_count'] == 3
        assert preview['failed'] == []
        assert questions.start(worker.task_id, 'replay', changes, maintenance=maintenance_context(task))['committed_count'] == 3
        with locations.read_pedia(owners['Alpha']):
            assert {card['title'] for card in cards.query(token='test')} == {'Alpha', 'Independent', 'Dependent'}
        from hostrun.desktop_services.conversation_knowledge_history import conversation_history
        history = conversation_history([service.read_task(worker.task_id, token='test')], worker.task_id)
        assert len(history) == 3
        assert all(item['steps'][0]['evidence']['path'] == 'input/source.txt' for item in history)
        return
    assert preview['questions'][0]['comparison']['after']['content'] == 'Revised'
    service.change_questions(worker.task_id, 'draft', {'id': 'review', 'index': 0,
                             'collapsed': False, 'answers': [{'selected': [0]}]}, token='test')
    applied = questions.submit(dict(schema_version=1, operation_id='apply', task_id=worker.task_id,
                                    expected_version=task['version'], question_round_id='review'))
    assert applied['knowledge_resolution']['applied'] == (2 if command == 'init-term' else 1)
    with locations.read_pedia(owners['Alpha']):
        assert cards.view(entries['Alpha']['card_id'], token='test')['content'] == 'Revised'


def test_update_commands_open_the_scoped_review_workflow(tmp_path):
    from types import SimpleNamespace
    from hostrun.desktop_services.knowledge_maintenance import maintain_knowledge

    for command, kinds in (
        ("update-qna", ["qna"]),
        ("update-frontier", ["frontier"]),
        ("update-knowledge", ["term", "qna", "frontier"]),
        ("init-qna", ["qna"]),
        ("init-frontier", ["frontier"]),
    ):
        task = {"workspace": str(tmp_path), "messages": [
            {"role": "You", "text": f"/{command} Alpha input", "turn_id": "turn"},
        ]}
        locations = SimpleNamespace(active_pedias=lambda _: [{"identity": "a", "name": "Alpha"}])
        worker = SimpleNamespace(service=SimpleNamespace(read_task=lambda *_args, **_kw: task),
                                 task_id="task", service_token="test", library_locations=locations)
        result = maintain_knowledge(worker, {"action": "scope"})
        assert result["command"] == command
        assert result["kinds"] == kinds


def test_shortage_approval_precedes_initialization(tmp_path, monkeypatch):
    from queue import Queue
    from types import SimpleNamespace

    from hostrun.agent_service import AgentService, CommandError
    from hostrun.desktop_services.knowledge_maintenance import maintain_knowledge, maintenance_context
    from hostrun.desktop_services.knowledge_questions import KnowledgeQuestions
    from tests.support.domain_fixture import DomainFixture
    from library.locations import PediaLocations
    from library.pedia.knowledge_cards import KnowledgeCardService

    home, workspace = tmp_path / 'data', tmp_path / 'workspace'
    workspace.mkdir()
    (workspace / 'materials').mkdir()
    (workspace / 'materials' / 'source.txt').write_text('Gamma stands alone.', encoding='utf8')
    locations = PediaLocations(workspace, home)
    locations.current('archive')
    owner = locations.create_pedia('Alpha', str(tmp_path / 'Alpha'), 'private')['identity']
    locations.set_pedia_active(str(workspace), owner, True)
    cards = KnowledgeCardService(home, token='test', locations=locations)
    with locations.read_pedia(owner):
        term = cards.create(dict(schema_version=1, operation_id='gamma', title='Gamma',
                                 content='Stands alone'), token='test')
    service = AgentService(home, token='test')
    turn = service.begin_turn(dict(schema_version=1, operation_id='start', text='/init-qna Alpha . 2',
                                  workspace=str(workspace), draft=True, expected_version=1), token='test')
    task_id = turn['task_id']
    worker = SimpleNamespace(home=home, service=service, service_token='test',
                             task_id=task_id, library_locations=locations, events=Queue())
    monkeypatch.setattr('hostrun.desktop_services.term_review._check', lambda *_: {
        'findings': [{'item_id': None, 'quote': 'Gamma', 'reason': 'Question about Gamma'}],
    })
    review = {'action': 'review', 'owner': owner, 'directory': 'materials', 'requestId': 'source'}
    with pytest.raises(CommandError, match='正整数'):
        maintain_knowledge(worker, review)
    maintain_knowledge(worker, {**review, 'quantity': 2})
    service.commit_turn(dict(schema_version=1, operation_id='finish', turn_id=turn['turn_id'],
                             expected_version=1, status='completed'), token='test')
    library = DomainFixture(cards, token='test', locations=locations).library
    questions = KnowledgeQuestions(service, library, 'test')
    changes = [dict(owner=owner, kind='qna', action='create', evidence_id=0,
                    fields={'question': 'What is Gamma?', 'answer': f"[[term:{term['card_id']}]] stands alone."})]
    task = service.read_task(task_id, token='test')
    with pytest.raises(CommandError, match='审核依据'):
        questions.start(task_id, 'unsupported', [{**changes[0], 'evidence_id': 99}],
                        maintenance=maintenance_context(task))
    changes += [dict(changes[0])]
    preview = questions.start(task_id, 'shortage', changes, maintenance=maintenance_context(task))
    assert '缺少 1 条' in preview['questions'][0]['text']
    with locations.read_pedia(owner):
        assert library.list_questions(token='test') == []

    service.change_questions(task_id, 'draft', {'id': 'shortage', 'index': 0, 'collapsed': False,
                             'answers': [{'selected': [0]}]}, token='test')
    questions.submit(dict(schema_version=1, operation_id='accept', task_id=task_id,
                                     expected_version=task['version'], question_round_id='shortage'))
    context = maintenance_context(service.read_task(task_id, token='test'))
    assert maintain_knowledge(worker, {'action': 'scope'})['accepted_changes'] == changes
    assert questions.start(task_id, 'accepted', changes, maintenance=context)['automatic_applied'] == 1
    with locations.read_pedia(owner):
        assert [entry['question'] for entry in library.list_questions(token='test')] == ['What is Gamma?']


def test_scoped_review_accepts_collection_evidence_without_source_text():
    from hostrun.desktop_services.strict_delivery import review_batches

    calls = []
    term = dict(card_id='t-alpha', version=1, title='Alpha', content='Original definition')

    def reviewer(request):
        calls.append(request)
        return {'findings': [dict(item_id='t-alpha', quote='Original definition', reason='Ambiguous scope')]}

    findings = review_batches(b'', [term], [], reviewer, kinds=('term',))
    assert len(calls) == 1
    assert calls[0]['passage'] == ''
    assert calls[0]['items'] == [term]
    assert findings[0]['item_id'] == 't-alpha'

@pytest.mark.parametrize("kind,limit", [("term", 100), ("qna", 500), ("frontier", 100)])
def test_agent_proposal_with_allocated_id_still_checks_new_writing(tmp_path, kind, limit):
    from hostrun.agent_service import AgentService, CommandError
    from hostrun.desktop_services.knowledge_questions import KnowledgeQuestions
    from tests.support.domain_fixture import DomainFixture
    from library.locations import PediaLocations
    from library.pedia.knowledge_cards import KnowledgeCardService

    home, workspace = tmp_path / "state", tmp_path / "workspace"
    workspace.mkdir()
    locations = PediaLocations(workspace, home)
    locations.current("archive")
    owner = locations.create_pedia("Proposal owner")["identity"]
    locations.set_pedia_active(str(workspace), owner, True)
    cards = KnowledgeCardService(home, token="fixture", locations=locations)
    term = cards.create(dict(schema_version=1, operation_id="related", title="Related",
                             content="Existing definition."), token="fixture")
    service = AgentService(home, token="fixture")
    turn = service.begin_turn(dict(schema_version=1, operation_id="start", text="Propose a new record",
                                  workspace=str(workspace), draft=True, expected_version=1), token="fixture")
    service.commit_turn(dict(schema_version=1, operation_id="complete", turn_id=turn["turn_id"],
                             expected_version=1, status="completed"), token="fixture")
    librarian = DomainFixture(cards, token="fixture", locations=locations)
    proposal = KnowledgeQuestions(service, librarian.library, "fixture")
    content = "word" + " word" * limit
    fields = {
        "term": {"title": "Proposed", "content": content},
        "qna": {"question": "New question?", "answer": content, "term_ids": [term["card_id"]]},
        "frontier": {"question": "New inquiry?", "description": content},
    }[kind]
    with pytest.raises(CommandError, match=f"{limit + 1} / {limit}"):
        proposal.start(turn["task_id"], "draft", [dict(owner=owner, kind=kind, action="create", fields=fields)])
    assert service.question_round(turn["task_id"], token="fixture") is None


def test_initial_frontier_quantity_excludes_progress_on_existing_frontier(tmp_path, monkeypatch):
    from queue import Queue
    from types import SimpleNamespace

    from hostrun.agent_service import AgentService
    from hostrun.desktop_services.knowledge_maintenance import maintain_knowledge, maintenance_context
    from hostrun.desktop_services.knowledge_questions import KnowledgeQuestions
    from tests.support.domain_fixture import DomainFixture
    from library.locations import PediaLocations
    from library.pedia.knowledge_cards import KnowledgeCardService
    from tests.support.legacy_materials import seed_source

    home, workspace = tmp_path / "state", tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "evidence").mkdir()
    (workspace / "evidence" / "original.txt").write_text("The measurement changed.", encoding="utf8")
    locations = PediaLocations(workspace, home)
    locations.current("archive")
    owner = locations.create_pedia("Fixture collection")["identity"]
    locations.set_pedia_active(str(workspace), owner, True)
    cards = KnowledgeCardService(home, token="fixture", locations=locations)
    librarian = DomainFixture(cards, token="fixture", locations=locations)
    gui = dict(token="fixture", origin="gui")
    librarian.request_frontier("create", dict(schema_version=1, operation_id="existing",
        question="What changes the measurement?", description="An inquiry into variation between readings."), **gui)
    frontier, = librarian.decide("existing", "confirm", **gui)["results"]
    source = seed_source(librarian, title="Evidence", label="Fixture", url="https://example.com/sample")
    service = AgentService(workspace / ".horizon", token="fixture")
    turn = service.begin_turn(dict(schema_version=1, operation_id="start", text="/init-frontier",
                                  workspace=str(workspace), draft=True, expected_version=1), token="fixture")
    worker = SimpleNamespace(home=home, service=service, service_token="fixture",
        task_id=turn["task_id"], library_locations=locations, events=Queue())
    monkeypatch.setattr("hostrun.desktop_services.term_review._check", lambda *_: {"findings": []})
    maintain_knowledge(worker, dict(action="review", owner=owner, directory="evidence", requestId="review", quantity=1))
    service.commit_turn(dict(schema_version=1, operation_id="finish", turn_id=turn["turn_id"],
                             expected_version=1, status="completed"), token="fixture")
    context = maintenance_context(service.read_task(turn["task_id"],token="fixture"))
    progress = dict(owner=owner,kind="progress",action="create",frontier_id=frontier["frontier_id"],
                    fields={"content": "The measurement changed.", "source_ids": [source["source_id"]]})
    questions = KnowledgeQuestions(service,librarian.library,"fixture")
    result = questions.start(turn["task_id"],"progress-only",[progress],maintenance=context)
    assert "现有资料支持 0 条，缺少 1 条" in result["questions"][0]["text"]
    assert librarian.list_progress(frontier["frontier_id"],token="fixture") == []

    service.change_questions(turn["task_id"], "draft", {"id": "progress-only", "index": 0, "collapsed": False,
        "answers": [{"selected": [0]}]}, token="fixture")
    continuation = questions.submit(dict(schema_version=1, operation_id="accept-shortage", task_id=turn["task_id"],
                          expected_version=service.read_task(turn["task_id"], token="fixture")["version"],
                          question_round_id="progress-only"))
    context = maintenance_context(service.read_task(turn["task_id"], token="fixture"))
    review = questions.start(turn["task_id"], "progress-approval", [progress], maintenance=context)
    service.commit_turn(dict(schema_version=1, operation_id="finish-shortage", turn_id=continuation["turn_id"],
                             expected_version=continuation["version"], status="completed"), token="fixture")
    assert len(review["questions"]) == 1
    assert librarian.list_progress(frontier["frontier_id"], token="fixture") == []
    service.change_questions(turn["task_id"], "draft", {"id": "progress-approval", "index": 0, "collapsed": False,
        "answers": [{"selected": [0]}]}, token="fixture")
    questions.submit(dict(schema_version=1, operation_id="approve-progress", task_id=turn["task_id"],
                          expected_version=service.read_task(turn["task_id"], token="fixture")["version"],
                          question_round_id="progress-approval"))
    stored, = librarian.list_progress(frontier["frontier_id"], token="fixture")
    assert stored["source_ids"] == [source["source_id"]]
    assert stored["content"] == "The measurement changed."

def test_frontier_update_previews_and_applies_only_to_active_owner(tmp_path):
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services.knowledge_questions import KnowledgeQuestions
    from library.locations import PediaLocations
    from library.pedia.knowledge_cards import KnowledgeCardService
    from tests.support.domain_fixture import DomainFixture
    from tests.support.legacy_materials import seed_source

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    home = tmp_path / "home"
    locations = PediaLocations(workspace, home)
    locations.current("archive")
    owner = locations.create_pedia("Target")["identity"]
    locations.set_pedia_active(str(workspace), owner, True)
    library = DomainFixture(KnowledgeCardService(home, token="fixture", locations=locations),
                            token="fixture", locations=locations)
    gui = dict(token="fixture", origin="gui")
    library.request_frontier("create", dict(operation_id="target", question="Release status?",
                             description="Track release dates."), **gui)
    frontier = library.decide("target", "confirm", **gui)["results"][0]["frontier_id"]
    source = seed_source(library, title="Release", label="Fixture", url="https://example.org/release")
    library.request_frontier("create", dict(operation_id="other", question="Unrelated?",
                             description="Track another topic."), **gui)
    unrelated = library.decide("other", "confirm", **gui)["results"][0]["frontier_id"]
    other = locations.create_pedia("Browsed collection")["identity"]
    service = AgentService(workspace / ".horizon", token="fixture")
    turn = service.begin_turn(dict(schema_version=1, operation_id="turn", text="/get-frontier-update Release status?",
                              workspace=str(workspace), draft=True, expected_version=1), token="fixture")
    questions = KnowledgeQuestions(service, library.library, "fixture")
    change = dict(owner=owner, kind="progress", action="create", frontier_id=frontier,
                  fields=dict(content="Released today.", source_ids=[source["source_id"]], test_data=True))
    from hostrun.agent_service import CommandError
    with pytest.raises(CommandError, match="目标"):
        questions.start(turn["task_id"], "wrong-frontier", [{**change, "frontier_id": unrelated}])
    with pytest.raises(CommandError, match="已登记"):
        questions.start(turn["task_id"], "missing-source", [
            {**change, "fields": {**change["fields"], "source_ids": []}}
        ])
    preview = questions.start(turn["task_id"], "review-release", [change])
    assert preview["questions"][0]["comparison"]["after"]["tags"] == ["测试"]
    with locations.read_pedia(owner):
        assert library.list_progress(frontier, token="fixture") == []
    service.commit_turn(dict(schema_version=1, operation_id="done", turn_id=turn["turn_id"],
                        expected_version=1, status="completed"), token="fixture")
    service.change_questions(turn["task_id"], "draft", {"id":"review-release", "index":0, "collapsed":False,
                             "answers":[{"selected":[0]}]}, token="fixture")
    questions.submit(dict(schema_version=1, operation_id="approve", task_id=turn["task_id"],
                     expected_version=service.read_task(turn["task_id"], token="fixture")["version"],
                     question_round_id="review-release"))
    assert locations.current("pedia")["identity"] == other
    with locations.read_pedia(owner):
        stored, = library.list_progress(frontier, token="fixture")
        assert stored["source_ids"] == [source["source_id"]]

    service.append_message(dict(schema_version=1, operation_id="different", task_id=turn["task_id"],
                           role="You", text="Please summarize my notes.",
                           expected_version=service.read_task(turn["task_id"], token="fixture")["version"]),
                           token="fixture")
    with pytest.raises(CommandError):
        questions.start(turn["task_id"], "stale-command", [change])

def test_review_launch_failure_preserves_completed_files_and_stops(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services.knowledge_maintenance import maintain_knowledge
    from hostrun.desktop_services import term_review
    from library.locations import PediaLocations

    workspace = tmp_path / 'workspace'
    directory = workspace / 'materials'
    directory.mkdir(parents=True)
    for filename in ('a', 'b', 'c'):
        (directory / (filename + '.txt')).write_text(filename, encoding='utf8')
    home = tmp_path / 'data'
    locations = PediaLocations(workspace, home)
    locations.current('archive')
    owner = locations.create_pedia('Review')["identity"]
    locations.set_pedia_active(str(workspace), owner, True)
    service = AgentService(home, token='test')
    turn = service.begin_turn(dict(schema_version=1, operation_id='start', text='/init-term',
        workspace=str(workspace), draft=True, expected_version=1), token='test')
    worker = SimpleNamespace(home=home, service=service, service_token='test', task_id=turn['task_id'],
                             library_locations=locations, resolved={'code': str(workspace)})
    calls = []
    def review(_, request):
        calls.append(request['passage'])
        if request['passage'] == 'a':
            return {'findings': []}
        raise FileNotFoundError('missing runtime')
    monkeypatch.setattr(term_review, '_review_response', review)
    event = dict(action='review', directory='materials', owner=owner, requestId='review')
    result = maintain_knowledge(worker, event)
    assert result['status'] == 'partial_success'
    assert result['files'] == ['materials/a.txt']
    assert result['failure']['stage'] == 'launch'
    assert result['failure']['call_id'] and result['failure']['reason']
    assert result['failure']['retryable'] is False
    assert maintain_knowledge(worker, dict(event, requestId='repeat')) == result
    assert calls == ['a', 'b']

    # A recovered execution uses the frozen file list and skips the completed batch.
    (directory / 'd.txt').write_text('added after confirmation', encoding='utf8')
    (directory / 'c.txt').write_text('replacement', encoding='utf8')
    worker._maintenance_attempt = 'resumed'
    def recovered(_, request):
        calls.append(request['passage'])
        return {'findings': []}
    monkeypatch.setattr(term_review, '_review_response', recovered)
    resumed = maintain_knowledge(worker, dict(event, requestId='resume'))
    assert calls == ['a', 'b', 'b']
    assert resumed['files'] == ['materials/a.txt', 'materials/b.txt']
    assert resumed['coverage']['unread'] == {'materials/c.txt': 'original_changed'}
    assert resumed['coverage']['reviewer_calls'] == 3
    assert resumed['committed_count'] == 0


@pytest.mark.parametrize(("current", "expected"), [(True, 1), (False, 2)])
def test_term_scope_groups_only_missing_fields(tmp_path, current, expected):
    from queue import Queue
    from types import SimpleNamespace
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services.knowledge_maintenance import maintain_knowledge
    from library.locations import PediaLocations

    home, workspace = tmp_path / 'data', tmp_path / 'workspace'
    workspace.mkdir()
    locations = PediaLocations(workspace, home)
    owner = locations.create_pedia('Alpha', str(tmp_path / 'Alpha'), 'private')['identity']
    locations.set_pedia_active(str(workspace), owner, True)
    service = AgentService(home, token='s')
    turn = service.begin_turn(dict(schema_version=1, operation_id='start', text='/init-terms',
                                  workspace=str(workspace), draft=True, expected_version=1), token='s')
    worker = SimpleNamespace(home=home, service=service, service_token='s', task_id=turn['task_id'],
                             library_locations=locations, events=Queue())
    request = {'action': 'resolve', 'current': current, 'requestId': 'scope'}
    assert maintain_knowledge(worker, request)['status'] == 'waiting_for_scope'
    questions = service.question_round(worker.task_id, token='s')['questions']
    assert len(questions) == expected
    assert '目录' in questions[-1]['text']
    scope = maintain_knowledge(worker, {'action': 'scope'})
    assert scope['bound_owner'] == (owner if current else None)
    service.commit_turn(dict(schema_version=1, operation_id='pause', turn_id=turn['turn_id'],
                             expected_version=turn['version'], status='completed'), token='s')
    answers = ([] if current else [{'selected': [0]}]) + [{'custom': 'input'}]
    service.change_questions(worker.task_id, 'draft', {'id': 'scope', 'index': expected - 1, 'collapsed': False,
                             'answers': answers}, token='s')
    task = service.read_task(worker.task_id, token='s')
    service.begin_turn(dict(schema_version=1, operation_id='answer', task_id=worker.task_id,
                            expected_version=task['version'], question_round_id='scope'), token='s')
    assert maintain_knowledge(worker, {'action': 'resolve', 'requestId': 'resume'}) == {
        'status': 'bound', 'owner': owner, 'directory': 'input', 'formal': False}

def test_initialization_consumes_only_submitted_evidence_windows(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services.knowledge_maintenance import maintain_knowledge, maintenance_context
    from hostrun.desktop_services.knowledge_questions import KnowledgeQuestions
    from library.locations import PediaLocations
    from library.pedia.knowledge_cards import KnowledgeCardService
    from tests.support.domain_fixture import DomainFixture

    workspace, home = tmp_path / 'workspace', tmp_path / 'data'
    source = workspace / 'input'
    source.mkdir(parents=True)
    for name in ('Alpha','Beta'):
        (source / (name+'.txt')).write_text(name + ' is a test term.', encoding='utf8')
    (source/'ignored.bin').write_bytes(b'broken')
    locations = PediaLocations(workspace, home)
    locations.current('archive')
    owner = locations.create_pedia('Target')['identity']
    locations.set_pedia_active(str(workspace), owner, True)
    service = AgentService(home, token='fixture')
    turn = service.begin_turn(dict(schema_version=1, operation_id='start', text='/init-terms',
        workspace=str(workspace), draft=True, expected_version=1), token='fixture')
    worker = SimpleNamespace(home=home, service=service, service_token='fixture',
                             task_id=turn['task_id'], library_locations=locations)
    library = DomainFixture(KnowledgeCardService(home, token='fixture', locations=locations),
                            token='fixture', locations=locations).library
    writes = KnowledgeQuestions(service, library, 'fixture')
    calls = []
    def review(_, request):
        calls.append(request['passage'])
        return {'findings':[{'item_id':None, 'term':request['passage'].split()[0],
                             'quote':request['passage'], 'reason':'Defined in source'}]}
    monkeypatch.setattr('hostrun.desktop_services.term_review._check', review)
    event = dict(action='review', directory='input', owner=owner, requestId='review')
    for i, name in enumerate(('Alpha','Beta')):
        result = maintain_knowledge(worker, event)
        assert result['findings'][0]['evidence_id'] == i
        assert result['has_more'] == (i == 0)
        assert result['committed_count'] == i
        # A lost tool result or fresh model context sees the same pending evidence.
        assert maintain_knowledge(worker, event)['findings'] == result['findings']
        if i:
            from hostrun.agent_service import CommandError
            current = maintenance_context(service.read_task(worker.task_id, token='fixture'))
            with pytest.raises(CommandError, match='已经处理'):
                writes.start(worker.task_id, 'stale', [change], maintenance=current)
            assert maintain_knowledge(worker, event)['findings'] == result['findings']
        change = dict(action='create', kind='term', owner=owner, evidence_id=i,
                      fields={'title':name,'content':name+' is a test term.'})
        context = maintenance_context(service.read_task(worker.task_id, token='fixture'))
        receipt = writes.start(worker.task_id, 'write'+str(i), [change], maintenance=context)
        assert receipt['committed_count'] == i+1
        assert writes.start(worker.task_id, 'write'+str(i), [change], maintenance=context) == receipt
    end = maintain_knowledge(worker, event)
    assert end['coverage']['reviewer_calls'] == len(calls) == 2
    assert end['coverage']['unread'] == {'input/ignored.bin':'unsupported_format'}
    assert end['committed_count'] == 2 and not end['has_more']

def test_partial_reviewer_receipt_retains_only_verbatim_source_findings():
    from hostrun.desktop_services.strict_delivery import review_batches
    rejected = []
    result = review_batches(b'Alpha   is real.', [{'card_id':'t', 'version':1, 'title':'Prior','content':'Only old text.'}],
        [], lambda _: {'findings': [
            {'item_id':'t','quote':'Only old text.','reason':'conflict'},
            {'item_id':None,'term':'Alpha','quote':'Alpha is real.','reason':'definition'},
            {'item_id':None,'term':'Other','quote':'invented','reason':'missing'}]},
        kinds=('term',), rejected=rejected)
    assert [f['quote'] for f in result] == ['Alpha   is real.']
    assert len(rejected) == 2


def test_long_line_reassembles_across_byte_budgets():
    from hostrun.desktop_services.term_initialization import _segments
    source = '示例段abc🙂' * 80000
    pieces = list(_segments([{'text':source}], 1024))
    assert source == ''.join(piece for piece,_ in pieces)
    assert all(len(piece.encode()) <= 1024 and pages == [1] for piece,pages in pieces)

def test_legacy_failed_batch_recovers_cached_findings_without_reviewer_or_renumbering(tmp_path, monkeypatch):
    import hashlib
    import json
    import sqlite3
    from hostrun.desktop_services import term_initialization as init

    db = sqlite3.connect(':memory:')
    db.executescript("""
        CREATE TABLE run(terms TEXT,budget INTEGER,started REAL);
        INSERT INTO run VALUES ('[]',8000,0);
        CREATE TABLE files(path TEXT PRIMARY KEY,digest TEXT,status TEXT,reason TEXT,pages INTEGER);
        INSERT INTO files VALUES ('paper.pdf','digest','prepared',NULL,1);
        CREATE TABLE batches(id INTEGER PRIMARY KEY,path TEXT,text TEXT,spans TEXT,status TEXT,reason TEXT);
        INSERT INTO batches VALUES (1,'paper.pdf','Alpha   appears.','[1]','failed','old validation');
        CREATE TABLE findings(id INTEGER PRIMARY KEY,batch INTEGER,value TEXT);
        INSERT INTO findings VALUES (42,3,'{"existing":true}');
        CREATE TABLE calls(batch INTEGER,request TEXT,result TEXT,elapsed REAL,error TEXT,launches INTEGER,model_calls INTEGER);
    """)
    request = dict(direction='term',passage='Alpha   appears.',items=[],maintenance=True)
    key = hashlib.sha256(init._json(request).encode()).hexdigest()
    db.execute('INSERT INTO calls VALUES (1,?,?,1,NULL,1,1)', (key,json.dumps({'findings':[
        dict(item_id=None,term='Alpha',quote='Alpha appears.',reason='Defined'),
        dict(item_id=None,term='Absent',quote='Absent',reason='Missing')]})))
    def offline(*args):
        pytest.fail('Migration should use the stored receipt')
    monkeypatch.setattr(init.term_review,'_check',offline)
    for _ in range(2):
        init._initialize(db,None,None,None,None,None,None)
        for row in db.execute("SELECT b.id,b.path,b.text,b.spans,f.digest,b.status FROM batches b JOIN files f ON b.path=f.path WHERE b.status='replay'").fetchall():
            init._review_batch(db,None,row,[],4000)
    assert db.execute('SELECT id FROM findings ORDER BY id').fetchall() == [(42,),(43,)]
    assert db.execute('SELECT count(*) FROM calls').fetchone() == (1,)
    assert json.loads(db.execute('SELECT value FROM findings WHERE id=43').fetchone()[0])['quote'] == 'Alpha   appears.'
    assert init._coverage(db)['rejected_by_file'] == {'paper.pdf':1}
    assert init._coverage(db)['partial'].keys() == {'paper.pdf'}
    db.close()

@pytest.mark.parametrize("old_version", [0,1])
def test_completed_legacy_batch_excludes_old_entry_quotes_without_changing_history(tmp_path, old_version):
    import copy
    import json
    import sqlite3
    from hostrun.agent_service import CommandError
    from hostrun.desktop_services import term_initialization as init

    ledger = init._ledger(tmp_path, 'origin').with_suffix('.sqlite3')
    ledger.parent.mkdir(parents=True)
    with sqlite3.connect(ledger) as db:
        db.executescript("""
            CREATE TABLE run(terms TEXT,budget INTEGER,started REAL);
            INSERT INTO run VALUES ('[]',8000,0);
            CREATE TABLE files(path TEXT PRIMARY KEY,digest TEXT,status TEXT,reason TEXT,pages INTEGER);
            INSERT INTO files VALUES ('paper.pdf','digest','prepared',NULL,1);
            CREATE TABLE batches(id INTEGER PRIMARY KEY,path TEXT,text TEXT,spans TEXT,status TEXT,reason TEXT);
            INSERT INTO batches VALUES (1,'paper.pdf','Real   evidence.','[1]','done',NULL);
            CREATE TABLE findings(id INTEGER PRIMARY KEY,batch INTEGER,value TEXT);
        """)
        db.execute(f'PRAGMA user_version={old_version}')
        for identity, quote in [(1,'Old entry only.'),(2,'Another old entry.'),(3,'Real evidence.')]:
            db.execute('INSERT INTO findings VALUES (?,1,?)', (identity, json.dumps({
                'quote':quote,'path':'paper.pdf','direction':'term','item_id':'t','batch_id':1,'pages':[1]})))
        task={'workspace':str(tmp_path),'automatic_knowledge_rounds':{'r':{
            'origin':'origin','through_evidence':0,'result':{},'applied_knowledge_changes':[
            {'id':'t','operation_id':'op','evidence':{'evidence_id':0,'quote':'Old entry only.'}}]}}}
        db.commit()
        # Before migration a persisted, unsubmitted model tool call still revalidates its original.
        with pytest.raises(CommandError, match='原文'):
            init.verified_commit_evidence(tmp_path,'origin',{'batch_id':1, 'evidence_id':1})
        assert init.verified_commit_evidence(tmp_path,'origin',{'batch_id':1, 'evidence_id':2})['quote'] == 'Real   evidence.'
        before=copy.deepcopy(task)
        for _ in range(2):
            init._initialize(db,None,task,{'origin':'origin'},None,None,None)
        assert [row[0] for row in db.execute('SELECT id FROM findings ORDER BY id')] == [1,2,3]
        assert [row[0] for row in db.execute('SELECT id FROM eligible_findings')] == [3]
        assert json.loads(db.execute('SELECT value FROM eligible_findings').fetchone()[0])['quote'] == 'Real   evidence.'
        assert init._coverage(db)['rejected_findings'] == 2
        assert init._history_exceptions(db,list(task['automatic_knowledge_rounds'].values())) == [
            {'evidence_id':0,'path':'paper.pdf','batch_id':1,'reason':'quote_absent_from_source',
             'entry_id':'t','operation_id':'op'}]
        assert task == before
def test_pending_control_text_resplits_with_original_pages_and_completed_ids():
    import json
    import sqlite3
    from hostrun.desktop_services import term_initialization as init
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE batches(id INTEGER PRIMARY KEY,path,text,spans,status,reason)')
    parts = ['a' + chr(1) * 70, '"' * 80]
    source = '\n\n'.join(parts)
    db.execute("INSERT INTO batches VALUES (8,'p','old','[2]','done',NULL)")
    db.execute("INSERT INTO batches VALUES (9,'p',?,'[5,7]','pending',NULL)", (source,))
    batch = (9, 'p', source, '[5,7]', 'digest', 'pending')
    assert init._split_pending(db, batch, 128)
    assert db.execute('SELECT id,text,status FROM batches WHERE id=8').fetchone() == (8,'old','done')
    rebuilt = {5:'', 7:''}
    for text, spans in db.execute('SELECT text,spans FROM batches WHERE id>=9 ORDER BY id'):
        assert len(json.dumps(text, ensure_ascii=False).encode()) - 2 <= 128
        for piece, page in zip(text.split('\n\n'), json.loads(spans), strict=True):
            rebuilt[page] += piece
    assert list(rebuilt.values()) == parts
def test_provider_receipt_requires_allowlisted_request_code_and_status():
    from hostrun.desktop_services.term_review import _provider_receipt
    assert _provider_receipt({'status':400,'code':'content_filter'}) == {'status':400,'code':'content_filter','scope':'request'}
    assert _provider_receipt({'status':403,'code':'content_filter'})['scope'] == 'global'
    assert _provider_receipt({'status':400,'code':'PRIVATE_BODY','message':'secret'}) == {'status':400,'scope':'unknown'}
def test_explicit_resume_defers_one_unknown_without_resending_and_stops_on_second():
    import sqlite3
    from hostrun.desktop_services.term_initialization import _resume_unknown
    db = sqlite3.connect(':memory:')
    db.executescript("""CREATE TABLE batches(id,path,status,reason);
        CREATE TABLE calls(batch,model_calls,error);
        INSERT INTO batches VALUES(4,'one','pending',null),(5,'two','pending',null);
        INSERT INTO calls VALUES(4,1,'ReviewerFailure');""")
    from hostrun.desktop_services.term_review import _provider_receipt
    balance = _provider_receipt({'status':402,'code':'insufficient_balance_error'})
    assert balance == {'scope':'global','status':402,'code':'insufficient_balance_error'}
    assert _resume_unknown(db, {'failed_file':'one', 'failure':{'stage':'execute','provider':balance}})
    assert db.execute('SELECT status FROM batches WHERE id=4').fetchone() == ('pending',)
    old = {'stage':'execute','reason':'审核子进程退出 (1, permanent)'}
    assert _resume_unknown(db, {'failure':old, 'failed_file':'one'})
    db.execute("INSERT INTO calls VALUES(5,1,'ReviewerFailure')")
    assert not _resume_unknown(db, {'failure':old, 'failed_file':'two'})
    assert list(db.execute('SELECT status,reason FROM batches ORDER BY id')) == [
        ('deferred','unknown_service_error'), ('pending',None)]
def test_second_unknown_needs_explicit_skip_and_preserves_batch_identity():
    import sqlite3
    from hostrun.desktop_services.term_initialization import _resume_unknown
    db = sqlite3.connect(':memory:')
    db.executescript("""CREATE TABLE batches(id,path,status,reason);
        CREATE TABLE calls(batch,model_calls,error);
        INSERT INTO batches VALUES(1,'prev','deferred','unknown_service_error'),(2,'next','pending',NULL);
        INSERT INTO calls VALUES(2,1,'ReviewerFailure');""")
    previous = {'failed_file':'next','failure':{'stage':'execute','category':'permanent'}}
    assert not _resume_unknown(db, previous)
    assert _resume_unknown(db, previous, allow_skip=True)
    assert db.execute('SELECT status FROM batches WHERE id=2').fetchone() == ('deferred',)
def test_request_refusal_preserves_prior_block_and_never_sends_remaining_blocks(monkeypatch):
    import sqlite3
    from hostrun.desktop_services import term_initialization as init
    db = sqlite3.connect(':memory:')
    db.executescript("""CREATE TABLE run(terms,budget,started);
        INSERT INTO run VALUES('[]',10000,0);""")
    init._initialize(db,None,None,None,None,None,None)
    db.execute("INSERT INTO files VALUES('p','digest','prepared',NULL,1)")
    db.execute("INSERT INTO batches VALUES(4,'p','Alpha appears','[1]','pending',NULL)")
    calls = []
    def review(_, request):
        calls.append(request)
        if len(calls) == 1:
            return {'findings':[dict(term='Alpha',item_id=None,quote='Alpha appears',reason='Evidence')]}
        failure = init.term_review.ReviewerFailure('execute','rejected',False)
        failure.details['provider'] = {'status':400,'code':'content_filter','scope':'request'}
        raise failure
    monkeypatch.setattr(init.term_review,'_check',review)
    terms = [dict(card_id=str(i),title='Old'+str(i),content='a'*120) for i in range(3)]
    init._review_batch(db,None,(4,'p','Alpha appears','[1]','digest','pending'),terms,220)
    assert len(calls) == 2
    assert db.execute('SELECT status FROM batches').fetchone() == ('partial',)
    assert db.execute('SELECT COUNT(*) FROM findings').fetchone() == (1,)
    assert 'p' in init._coverage(db)['partial']
def test_desktop_question_skips_second_unknown_without_resending(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from queue import Queue
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services.knowledge_maintenance import maintain_knowledge
    from hostrun.desktop_services import term_review
    from library.locations import PediaLocations
    workspace = tmp_path/'workspace'
    (workspace/'materials').mkdir(parents=True)
    for name in ['a','b','c']:
        (workspace/'materials'/(name+'.txt')).write_text(name,encoding='utf8')
    home = tmp_path/'home'
    locations = PediaLocations(workspace,home)
    locations.current('archive')
    owner = locations.create_pedia('Test')['identity']
    locations.set_pedia_active(str(workspace),owner,True)
    service = AgentService(home,token='test')
    turn = service.begin_turn(dict(schema_version=1,operation_id='start',text='/init-term',
        workspace=str(workspace),draft=True,expected_version=1),token='test')
    worker = SimpleNamespace(home=home,service=service,service_token='test',task_id=turn['task_id'],
                             library_locations=locations,events=Queue())
    calls = []
    def review(_, request):
        calls.append(request['passage'])
        term_review.review_usage.get()['model_calls'] += 1
        if request['passage'] in ('a','b'):
            error = term_review.ReviewerFailure('execute','unknown',False)
            error.details['category'] = 'permanent'
            raise error
        return {'findings':[]}
    monkeypatch.setattr(term_review,'_check',review)
    def run(attempt):
        worker._maintenance_attempt = attempt
        return maintain_knowledge(worker,dict(action='review',directory='materials',owner=owner,requestId=attempt))
    assert run('first')['failed_file'].endswith('a.txt')
    assert run('second')['failed_file'].endswith('b.txt')
    assert run('choice')['status'] == 'waiting_for_confirmation'
    assert calls == ['a','b']
    service.commit_turn(dict(schema_version=1,operation_id='pause',turn_id=turn['turn_id'],expected_version=1,status='completed'),token='test')
    service.change_questions(worker.task_id,'draft',dict(id='choice',index=0,collapsed=False,answers=[{'selected':[0]}]),token='test')
    task = service.read_task(worker.task_id,token='test')
    service.begin_turn(dict(schema_version=1,operation_id='confirm',task_id=worker.task_id,expected_version=task['version'],question_round_id='choice'),token='test')
    assert run('after')['coverage']['complete'] == ['materials/c.txt']
    assert calls == ['a','b','c']
