"""Authenticated loopback bridge; Python owns the Windows job and GUI lifetime."""
import json
import hmac
import os
import queue
import re
import subprocess
import sys
import threading
import socket
import sqlite3
import secrets
import uuid
from common import read_json, write_json
from hostrun.diagnostics import record_event, export_report
from hostrun.agent_delivery import DeliveryService
from library.archive.library_materials import MaterialsService
from library.locations import PediaLocations
from library.pedia.frontier import FrontierService
from library.pedia.knowledge_cards import KnowledgeCardService
from hostrun.domain_operations import ArchiveOperations, KnowledgeOperations, MaintenanceOperations, _confirmation_snapshot
from hostrun.knowledge_history import KnowledgeHistoryService
from hostrun.knowledge_themes import KnowledgeThemeService
from hostrun.knowledge_workbench import KnowledgeWorkbenchService
from hostrun.model_catalog import providers
from hostrun.agent_service import AgentService, CommandError, validate_precision
from hostrun.editor_reports import ReportService
from hostrun.lark_adapter import LarkAdapter
from pathlib import Path
from hostrun.desktop_services.composer_references import file_candidates, referenced_files, reference_prompt, archive_images
from hostrun import embedded_agent, console, desktop_runtime, desktop_processes

_AUTHORITY_FIELDS = ('role', 'principal', 'actor', 'output', 'provenance', 'report_kind')


def authenticate(incoming, token):
    supplied = incoming.readline(129).rstrip('\r\n')
    if not hmac.compare_digest(supplied, token):
        raise PermissionError('Desktop bridge authentication failed')


def task_snapshot(service, selected_task_id, *, token, workspace=None, archived=False):
    """Keep selection attached to entity identity when background tasks arrive."""
    tasks=service.list_tasks(token=token)
    if workspace is not None:
        tasks = [row for row in tasks if row.get('workspace') == workspace and bool(row.get('archived')) == archived]
        tasks.sort(key=lambda row: row.get('last_activity', 0), reverse=True)
    current=next((i for i,t in enumerate(tasks) if t['task_id']==selected_task_id),0)
    return tasks,current


def material_command(materials, command, *, token):
    """Route authenticated desktop material actions through the library material store."""
    if command.get('action') == 'materials_pdf_resolve':
        decision = {key:value for key,value in command.items() if key != 'decision'}
        decision['action'] = command.get('decision')
        value = materials.resolve_pdf(decision, token=token)
        return materials.get_package(value['material_id'], token=token)
    if command.get('action') == 'materials_open':
        return materials.get_package(command.get('material_id'), token=token, task_id=command.get('task_id'))
    raise CommandError('invalid_command','Unknown materials action')


def frontier_command(knowledge, command, *, token):
    """Route desktop Frontier and progress commands through KnowledgeOperations."""
    action = command.get("action")
    if action == "frontier_list":
        return "frontier_list", knowledge.list_frontiers(token=token)
    if action == "frontier_open":
        value = knowledge.view_frontier(command.get("frontier_id"), token=token)
        if isinstance(command.get("operation_id"), str):
            value = {**value, "read_operation_id": command["operation_id"]}
        return "frontier_view", value
    entity, _, operation = (action or "").partition("_")
    if entity not in ("frontier", "progress"):
        raise CommandError("invalid_command", "不支持的前沿或进展操作")
    if operation == "confirm":
        card = knowledge.decide(command.get("operation_id"), command.get("choice"),
                                token=token, origin="gui", expected_entity=entity)
    else:
        submit = knowledge.request_frontier if entity == "frontier" else knowledge.request_progress
        card = submit(operation, {key: value for key, value in command.items() if key != "action"},
                      token=token, origin="gui")
    return "frontier_confirmation", card


def conversation_card_prompt(knowledge, text, *, token, pedia_identity=None):
    matches = re.findall(r"\]\(#horizon-card/(term|question|frontier)/([a-zA-Z0-9_-]+)(?:/([a-zA-Z0-9_-]+))?\)", text)
    if not matches:
        return text
    fields = {"term": ("title", "content"), "question": ("prompt", "answer"),
              "frontier": ("question", "description")}
    entries = []
    for kind, identity, owner in dict.fromkeys(matches):
        if owner and owner != pedia_identity:
            entries.append({"kind":kind, "id":identity, "unavailable":True})
            continue
        try:
            _, record = bulletin_board_command(knowledge, {"action": "bulletin_open",
                                              "kind": kind, "id": identity}, token=token)
        except CommandError as exc:
            if exc.code != "not_found":
                raise
            record = {"status": "deleted"}
        title, body = fields[kind]
        entry = {"kind": kind, "id": identity}
        if record.get("status") == "deleted":
            entry["unavailable"] = True
        else:
            entry.update(title=record[title], content=record.get(body, ""))
        entries.append(entry)
    return text + "\n\n引用的白板卡片：\n" + json.dumps(entries, ensure_ascii=False)


def bulletin_board_command(knowledge, command, *, token, locations=None):
    if locations is not None:
        if command["action"] == "bulletin_list":
            links = []
            for pedia in locations.catalog():
                owner = pedia["identity"]
                try:
                    with locations.read_pedia(owner):
                        links.extend({**card, "owner": owner} for card in knowledge.bulletin_links(token=token))
                except CommandError as error:
                    if error.code != "invalid_pedia":
                        raise
            return "bulletin_list", links
        if command["action"] == "bulletin_open" and command.get("owner"):
            with locations.read_pedia(command["owner"]):
                return bulletin_board_command(knowledge, command, token=token)
    action = command["action"]
    if action == "bulletin_list":
        return "bulletin_list", knowledge.bulletin_links(token=token)
    if action == "bulletin_open":
        identity = command.get("id")
        if command.get("kind") == "term":
            return "bulletin_term", knowledge.view(identity, token=token)
        if command.get("kind") == "frontier":
            return "bulletin_frontier", knowledge.view_frontier(identity, token=token)
        if command.get("kind") == "question":
            return "bulletin_question", knowledge.view_question(identity, token=token)
    raise CommandError("invalid_command", "不支持的白板操作")


def knowledge_question_command(knowledge, command, *, token, origin):
    action = command["action"]
    if action == "question_list":
        return "question_list", knowledge.list_questions(token=token)
    if action == "question_open":
        return "question_view", knowledge.view_question(command.get("question_id"), token=token)
    if action == "question_confirm":
        card = knowledge.decide(command.get("operation_id"), command.get("choice"),
                                token=token, origin=origin)
        return "question_confirmation", card
    if action in ("question_create", "question_update", "question_delete"):
        payload = {key: value for key, value in command.items() if key != "action"}
        result = knowledge.request_question(action.removeprefix("question_"), payload,
                                            token=token, origin=origin)
        return "question_confirmation", result
    raise CommandError("invalid_command", "不支持的百科操作")


def knowledge_card_command(knowledge, command, *, token, origin):
    action = command["action"]
    if action in ("card_create", "card_update", "card_delete"):
        payload = {key: value for key, value in command.items() if key != "action"}
        card = knowledge.request(action.removeprefix("card_"), payload,
                                 token=token, origin=origin)
        return "term_confirmation", card
    if action == "card_batch":
        card = knowledge.request_batch(command.get("operation_id"), command.get("changes"),
                                       token=token, origin=origin)
        return "term_confirmation", card
    if action == "card_confirm":
        card = knowledge.decide(command["operation_id"], command.get("choice"),
                                token=token, origin=origin, expected_entity="term")
        return "term_confirmation", card
    if action in ("card_list", "card_query", "card_open"):
        return card_command(knowledge, command, token=token)
    raise CommandError("invalid_command", "不支持的术语操作")


def card_command(cards, command, *, token):
    """Route desktop Knowledge Card commands through the public service."""
    action = command.get("action")
    if action == "card_list":
        return "card_list", cards.list(token=token)
    if action == "card_query":
        return "card_query", cards.query(
            token=token, card_ids=command.get("card_ids"),
            include_archived=command.get("include_archived", False))
    if action == "card_open":
        card = cards.view(command.get("card_id"), token=token)
        if isinstance(command.get("operation_id"), str):
            card["read_operation_id"] = command["operation_id"]
        return "card_view", card
    methods = {"card_create": cards.create,
               "card_update": cards.update}
    if action not in methods:
        raise CommandError("invalid_command", "Unknown Knowledge Card action")
    value = methods[action]({k: v for k, v in command.items() if k != "action"},
                            token=token)
    return "card_view", value


def theme_command(themes, command, *, token):
    """Route desktop Theme commands through the public knowledge service."""
    action = command.get("action")
    if action == "theme_list":
        return "theme_list", themes.list(token=token)
    if action == "theme_query":
        return "theme_query", themes.query(
            token=token, theme_ids=command.get("theme_ids"),
            include_archived=command.get("include_archived", False))
    if action == "theme_open":
        theme = themes.view(command.get("theme_id"), token=token)
        if isinstance(command.get("operation_id"), str):
            theme["read_operation_id"] = command["operation_id"]
        return "theme_view", theme
    if action == "theme_source":
        source = themes.open_evidence(command.get("theme_id"), command.get("evidence_id"),
                                      expected_version=command.get("expected_version"), token=token)
        if isinstance(command.get("operation_id"), str):
            source["operation_id"] = command["operation_id"]
        return "theme_source", source
    methods = {"theme_create": themes.create,
               "theme_update": themes.update,
               "theme_archive": themes.archive}
    if action not in methods:
        raise CommandError("invalid_command", "Unknown Theme action")
    value = methods[action]({k: v for k, v in command.items() if k != "action"},
                            token=token)
    return "theme_view", value


def workbench_command(workbench, command, *, token):
    """Route the read-only Knowledge Workbench search through its public seam."""
    if command.get("action") != "knowledge_search":
        raise CommandError("invalid_command", "Unknown Knowledge Workbench action")
    operation_id = command.get("operation_id")
    if operation_id is not None and (
            not isinstance(operation_id, str) or not operation_id.strip()):
        raise CommandError("invalid_command", "operation_id must be text")
    data = workbench.search(
        command.get("query", ""), token=token,
        kind=command.get("kind"), scope=command.get("scope", "active"),
        related_to=command.get("related_to"),
        limit=command.get("limit", 40), offset=command.get("offset", 0),
        **({"all_terms": command["all_terms"]} if "all_terms" in command else {}))
    return "knowledge_search", {"operation_id": operation_id, **data}


def knowledge_history_command(services, command, *, token):
    """Route history, undo preview and undo across the three knowledge owners."""
    if not isinstance(command, dict):
        raise CommandError("invalid_command", "Unknown knowledge history action")
    history = KnowledgeHistoryService(services)
    action = command.get("action")
    if action == "knowledge_history":
        return "knowledge_history", history.history(command, token=token)
    if action == "knowledge_undo_preview":
        return "knowledge_undo_preview", history.preview(command, token=token)
    if action == "knowledge_undo":
        record = history.undo(command, token=token)
        return "knowledge_undo", {
            "operation_id": command.get("operation_id"),
            "kind": command.get("kind"),
            "id": command.get("id"),
            "record": record,
        }
    raise CommandError("invalid_command", "Unknown knowledge history action")


def _storage_upgrade_gate(incoming, outgoing, upgrade):
    plan = upgrade.preview()
    if not plan["items"] or plan["complete"]:
        return True

    def write(kind, data):
        outgoing.write(json.dumps({"kind": kind, "data": data}, ensure_ascii=False) + "\n")
        outgoing.flush()

    write("storage_upgrade_preview", plan)
    for line in incoming:
        try:
            command = json.loads(line)
        except ValueError:
            continue
        if not isinstance(command, dict):
            continue
        action = command.get("action")
        if action == "storage_upgrade_apply":
            try:
                plan = upgrade.apply(command.get("revision"))
            except (CommandError, OSError, ValueError) as error:
                write("storage_upgrade_error", str(error))
                write("storage_upgrade_preview", upgrade.preview())
            else:
                write("storage_upgrade_result", plan)
        elif action in ("ready", "storage_upgrade_refresh"):
            write("storage_upgrade_preview", upgrade.preview())
        elif action == "storage_upgrade_continue":
            if not plan["confirmed"]:
                write("exit_ready", None)
                return False
            return True
        elif action == "exit":
            write("exit_ready", None)
            return False
    return False


def serve(resolved):
    from hostrun.desktop_worker import DesktopWorker
    from hostrun.workspace_home import check_workspace_home, source_home
    from hostrun.desktop_services.workspace_identity import inspect_workspace, open_workspace, relocate_path, update_workspace
    from hostrun.skill_registry import SkillRegistry
    code = Path(resolved['code'])
    home = source_home(resolved['runtime'])
    skill_registry = SkillRegistry(home, code)
    locations = PediaLocations(resolved.get("sample_project", code), home)
    executable = desktop_runtime.executable(code)
    env = dict(os.environ)
    env.pop('ELECTRON_RUN_AS_NODE', None)
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen(1)
    listener.settimeout(15)
    token = secrets.token_hex(32)
    env['HORIZON_DESKTOP_PORT'] = str(listener.getsockname()[1])
    env['HORIZON_DESKTOP_TOKEN'] = token
    log_path = home / 'desktop-electron.log'
    env['ELECTRON_LOG_FILE'] = str(log_path)
    env['ELECTRON_ENABLE_LOGGING'] = '1'
    with log_path.open('w', encoding='utf-8') as error_log:
        argv = [str(executable), str(code / 'src/desktop')]
        argv.append("--user-data-dir=" + str(home / "electron-profile"))
        child = desktop_processes.GuiProcess(argv, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=error_log, env=env)
    try:
        connection, _ = listener.accept()
        connection.settimeout(15)
        incoming = connection.makefile('r', encoding='utf-8')
        outgoing = connection.makefile('w', encoding='utf-8')
        authenticate(incoming, token)
        connection.settimeout(None)
    except Exception:
        child.terminate()
        failed_exit = child.wait(timeout=10)
        record_event(home, 'error', code='renderer_start_failed', exit_code=failed_exit)
        raise
    finally:
        listener.close()
    pending_workspace_upgrades = set()
    if resolved.get("production_upgrade"):
        from hostrun.desktop_services.storage_upgrade import StorageUpgrade
        upgrade = StorageUpgrade(home, code)
        if not _storage_upgrade_gate(incoming, outgoing, upgrade):
            outgoing.close()
            incoming.close()
            connection.close()
            return
        pending_workspace_upgrades = {item["source"] for item in upgrade.preview()["items"]
                                      if item["kind"] == "workspace" and item["status"] != "complete"}
        current_archive = read_json(home / "library-locations.json", {}).get("archive")
        offline_archive = upgrade.unavailable_archive()
        if offline_archive and (not current_archive or current_archive == str(offline_archive)):
            locations.archive_unavailable = offline_archive
    locations.initialize_root()
    selected_locations = {kind: locations.current(kind) for kind in ("archive", "pedia")}
    app = DesktopWorker()
    app.library_locations = locations
    app.resolved, app.home = resolved, Path(resolved['runtime'])
    app.events, app.answers = queue.Queue(), queue.Queue()
    app.closed, app.busy, app.process = False, False, None
    app.cancelled = threading.Event()
    from hostrun.agent.workspace_agent_service import WorkspaceAgentService
    application_service = AgentService(home, token=token)
    registry_path = home / 'workspaces.json'
    registry = json.loads(registry_path.read_text(encoding='utf8')) if registry_path.exists() else {'active': '', 'views': {}}
    service = WorkspaceAgentService(application_service, lambda: registry['views'])
    app.home = service.home
    app.service, app.service_token = service, token
    deliveries = DeliveryService(application_service)
    def task_deliveries(task_id):
        return DeliveryService(service.locate("task", task_id, token=token))
    materials = MaterialsService(service.home,token=token)
    reports = ReportService(service.home, token=token)
    frontier = FrontierService(service.home,token=token,locations=locations,on_change=lambda event:app.events.put(('frontier_changed',event['frontier_id'])))
    knowledge_cards = KnowledgeCardService(service.home,token=token,materials=materials,locations=locations,on_change=lambda event:app.events.put(('card_changed',event['card_id'])))
    knowledge = KnowledgeOperations(knowledge_cards, token=token, frontiers=frontier, locations=locations)
    archive = ArchiveOperations(knowledge_cards, token=token, frontiers=frontier, locations=locations)
    maintenance = MaintenanceOperations(knowledge_cards, token=token, frontiers=frontier, locations=locations)
    knowledge_themes = KnowledgeThemeService(service.home,token=token,cards=knowledge,materials=materials,on_change=lambda event:app.events.put(('theme_changed',event['theme_id'])))
    knowledge_workbench = KnowledgeWorkbenchService(service.home,token=token,cards=knowledge,themes=knowledge_themes,frontiers=frontier)
    from hostrun.context_versions import query_versions
    app.version_provider = query_versions
    from automation.schedule_runtime import ScheduleRuntime
    from automation import agent_scheduling
    scheduler = ScheduleRuntime(application_service, token, resolved, app.version_provider,
                                library_locations=locations, conversations=service)
    def local_workspace_data(directory):
        if not directory:
            return {}
        try:
            return inspect_workspace(Path(directory))
        except (OSError, RuntimeError, sqlite3.Error):
            return {}

    def sync_workspace_pedias(directory):
        data = local_workspace_data(directory)
        if "pedias" in data:
            locations.restore_workspace_pedias(directory, data["pedias"])
        elif directory:
            local = service.for_workspace(directory)
            if local:
                update_workspace(local, pedias=locations.active_pedias(directory))

    initial_workspace = registry['active']
    if (initial_workspace and initial_workspace not in pending_workspace_upgrades
            and Path(initial_workspace).is_dir() and not local_workspace_data(initial_workspace).get('id')):
        try:
            registry.update(open_workspace(service, registry, initial_workspace, token=token,
                                           pedias=locations.active_pedias(initial_workspace)))
            write_json(registry_path, registry)
        except CommandError:
            pass
    if initial_workspace and initial_workspace not in pending_workspace_upgrades and Path(initial_workspace).is_dir():
        try:
            sync_workspace_pedias(initial_workspace)
        except CommandError:
            pass

    def pedia_references(active_pedias):
        references = []
        for pedia in active_pedias:
            identity = pedia['identity']
            try:
                with locations.read_pedia(identity):
                    for kind, rows, key, title in (
                        ('term', knowledge.list(token=token), 'card_id', 'title'),
                        ('question', knowledge.list_questions(token=token), 'question_id', 'prompt'),
                        ('frontier', knowledge.list_frontiers(token=token), 'frontier_id', 'question'),
                        ('theme', knowledge_themes.list(token=token), 'theme_id', 'judgement'),
                    ):
                        references.extend({'kind': kind, 'identity': identity, 'id': row[key], 'title': row[title]}
                                          for row in rows)
            except CommandError:
                continue
        return references

    def other_pedia_entries(pedias):
        entries = {}
        for pedia in pedias:
            identity = pedia['identity']
            if identity == selected_locations['pedia']['identity']:
                continue
            try:
                with locations.read_pedia(identity):
                    entries[identity] = {
                        'terms': knowledge.list(token=token),
                        'questions': knowledge.list_questions(token=token),
                        'frontiers': knowledge.list_frontiers(token=token),
                    }
            except CommandError:
                continue
        return entries

    def remember_view():
        active = registry['active']
        selected = chats[current]['task_id'] if current >= 0 else None
        registry['views'][active] = selected
        local = service.for_workspace(active) if active and Path(active).is_dir() else None
        if local:
            update_workspace(local, selected=selected)
        save_registry()

    def save_registry(value=None):
        staged = registry_path.with_suffix('.tmp')
        staged.write_text(json.dumps(registry if value is None else value), encoding='utf8')
        staged.replace(registry_path)

    def restore_view():
        selected = registry['views'].get(registry['active'])
        rows, index = task_snapshot(service, selected, token=token, workspace=registry['active'])
        return rows, index if selected and rows else -1

    chats, current = restore_view()
    response = ''
    draft_precision = 'serious'
    lock = threading.Lock()
    dispatch_lock = threading.RLock()
    ui_ready = threading.Event()
    exiting = threading.Event()
    configuring = threading.Event()
    lark_busy = threading.Event()
    lark_adapter = LarkAdapter(service.home, code)
    def emit(kind, data=None):
        with lock:
            try:
                outgoing.write(json.dumps({'kind': kind, 'data': data}, ensure_ascii=False) + '\n')
                outgoing.flush()
            except (OSError, ValueError):
                pass
    def run_lark_action(command):
        action = command['action']
        try:
            result = {}
            if action == 'feishu_install':
                lark_adapter.install()
            elif action == 'feishu_configure':
                lark_adapter.configure(command.get('app_id'), command.get('secret'))
            elif action == 'feishu_check':
                result['permission_check'] = lark_adapter.check_bot()
            elif action == 'feishu_qr':
                result['authorization'] = lark_adapter.qr()
            event = ('feishu_adapter', {**lark_adapter.status(), **result})
        except CommandError as error:
            event = ('feishu_adapter_error', {'code': error.code, 'message': str(error)})
        except (OSError, ValueError, subprocess.SubprocessError):
            event = ('feishu_adapter_error', {'code': 'lark_unavailable', 'message': '飞书适配器当前不可用'})
        finally:
            lark_busy.clear()
        if action == 'feishu_install' and event[0] == 'feishu_adapter_error':
            event[1]['state'] = lark_adapter.status()
        emit(*event)

    def refresh_chats():
        nonlocal current
        with dispatch_lock:
            selected=chats[current]['task_id'] if chats and 0<=current<len(chats) else None
            snapshot,index=task_snapshot(service,selected,token=token,workspace=registry['active'])
            current = index if current >= 0 else -1
            chats[:]=snapshot

    def message(role, text, operation=None, expected_version=None):
        previous_version = chats[current]['version']
        result = service.append_message({'schema_version': 1, 'operation_id': operation or str(uuid.uuid4()),
                                'task_id': chats[current]['task_id'], 'expected_version': previous_version if expected_version is None else expected_version, 'role': role, 'text': text}, token=token)
        refresh_chats()
        return result['version'] > previous_version
    def show_return(card):
        if card.get('status') == 'returned' and card.get('error'):
            emit('command_error', {"operation_id": card['operation_id'], **card['error']})

    def invalidate_cleaned_progress(card):
        if card.get('entity') == 'test_cleanup' and card['status'] == 'confirmed':
            frontier_ids = sorted({item['record']['frontier_id'] for item in card['results']
                                   if item['kind'] == 'progress'})
            if frontier_ids:
                emit('frontier_tracking_invalidated', frontier_ids)

    merge_sessions = {}

    def state():
        selected_locations['pedia'] = locations.current('pedia')
        from hostrun.desktop_services.conversation_knowledge_history import conversation_history
        from hostrun.desktop_services.strict_output import public_trace
        with dispatch_lock:
            task_id = chats[current]['task_id'] if chats and current >= 0 else None
            turns = service.list_turns(task_id, token=token) if task_id else []
            strict_ids = {turn['turn_id'] for turn in turns if turn.get('precision') == 'strict'}
            trace = [public_trace(row) if row['turn_id'] in strict_ids and row['type'] != 'reviewed_stage' else row
                     for row in service.list_trace(task_id, token=token)] if task_id else []
            strict_versions = {turn['input_version'] for turn in turns if turn.get('precision') == 'strict'}
            children = [
                {key:value for key,value in child.items() if key not in ('input_text','result','instances','error')}
                if child['input_version'] in strict_versions else child
                for child in service.list_children(task_id, token=token)
            ] if task_id else []
            facts = embedded_agent.runtime(app.home, code=code)
            grouped = {path: [] for path in registry['views']}
            tasks = service.list_tasks(token=token)
            for row in sorted(tasks, key=lambda task: task.get('last_activity', 0), reverse=True):
                if row.get('workspace') in grouped:
                    grouped[row['workspace']].append({'task_id': row['task_id'], 'title': row['title'], 'archived': bool(row.get('archived'))})
            pedias, workspace_pedias = locations.workspace_catalog(grouped)
            active_pedias = workspace_pedias.get(registry['active'], [])
            available_pedias = {item['identity'] for item in active_pedias if (Path(item['path']) / 'library.sqlite3').is_file()}
            unconnected_pedias = [item for item in local_workspace_data(registry['active']).get('pedias', [])
                                  if item['identity'] not in available_pedias]
            origins = ['gui', 'gui:hpedia']
            if task_id:
                origins.append('agent:' + task_id)
            confirmations = _confirmation_snapshot(knowledge.library, origins, token=token, now=knowledge.clock())
            emit('state', {'workspace': registry['active'], 'workspaces': list(grouped), 'workspace_sessions': grouped,
                           'workspace_pedias': {path: [item['identity'] for item in items] for path, items in workspace_pedias.items()},
                           'workspace_names': registry.get('names', {}), 'unconnected_pedias': unconnected_pedias,
                           'archived_chats': [row for row in grouped.get(registry['active'], []) if row['archived']], 'chats': chats, 'current': current, 'draft_precision': draft_precision, 'busy': app.busy, 'busy_task_id': getattr(app, 'task_id', None) if app.busy else None,'materials':materials.list_summaries(token=token,include_version=True),'frontiers':knowledge.list_frontiers(token=token),'cards':knowledge.list(token=token),'questions':knowledge.list_questions(token=token),'pedia_identity':selected_locations['pedia']['identity'], 'pedias':pedias, 'other_pedia_entries':other_pedia_entries(pedias), 'active_pedia_ids':[item['identity'] for item in active_pedias],
                           'pedia_references':pedia_references(active_pedias), 'archive_identity':selected_locations['archive']['identity'],
                           'bulletin_links':bulletin_board_command(knowledge, {'action': 'bulletin_list'}, token=token, locations=locations)[1],'themes':knowledge_themes.list(token=token),
                            'term_confirmations':[card for card in confirmations['agent:'+task_id]
                                                  if card.get('entity', 'term') not in ('term','question','frontier')] if task_id else [],
                            'migration_reviews':knowledge.migration_reviews(token=token),
                            'conversation_knowledge_history':conversation_history(tasks, task_id) if task_id else [],
                            'hpedia_deleted':knowledge.deleted_entries(token=token),
                           'archive_sources':archive.list_sources(token=token),
                           'archive_reports':archive.list_reports(token=token),
                           'gui_term_confirmations':[card for origin in ('gui', 'gui:hpedia')
                                for card in confirmations[origin]
                                if card['status']=='pending'],
                           'deliveries':task_deliveries(task_id).list(task_id,token=token) if task_id else [], 'delivery_enabled':deliveries.channel is not None, 'schedules':service.list_schedules(token=token), 'configuring': configuring.is_set(), 'model': facts['model'], 'provider': facts['provider'], 'configured': facts['configured'], 'models': facts.get('models', []), 'providers': providers(), 'model_services': embedded_agent.model_services(app.home) if facts['configured'] else [], 'trace': trace, 'turns': turns, 'children': children})
    def start_turn(turn):
        nonlocal current, response
        refresh_chats()
        chat = service.read_task(turn['task_id'], token=token)
        if chat.get('workspace') == registry['active']:
            current = next(i for i,t in enumerate(chats) if t['task_id'] == turn['task_id'])
            remember_view()
        response = ''; app.busy = True; app.cancelled.clear()
        app.task_id, app.input_version, app.turn = turn['task_id'], turn['input_version'], turn
        from hostrun.desktop_services.knowledge_maintenance import maintenance_context
        maintenance = maintenance_context(chat)
        prompt = turn['text'] if maintenance else conversation_card_prompt(
            knowledge, turn['text'], token=token, pedia_identity=selected_locations['pedia']['identity'])
        resolution = turn.get('knowledge_resolution')
        if resolution:
            details = {
                'conflict': 'No Knowledge writes took place. Wait for the new question before reading and re-proposing.',
                'waiting_for_stop': 'Concurrent editing is not confirmed stopped. Wait for confirmation.',
                'ready_to_reread': 'Concurrent editing stopped. Read the current entries and propose fresh changes only if needed.',
                'answered': 'Only selected approvals were written. Treat custom answers as feedback and request fresh approval for revisions.',
            }
            prompt = f"<horizon-knowledge-result>{details[resolution['status']]} {json.dumps(resolution, ensure_ascii=False)}</horizon-knowledge-result>\n\n{prompt}"
        if not maintenance:
            prompt = reference_prompt(archive, knowledge_themes, prompt, selected_locations, token=token)
        history = [{'role': item['role'], 'text': item['text']} for item in chat['messages'][:-1]]
        threading.Thread(target=app.run_agent, args=(prompt,turn['session_id'],history),daemon=True).start()

    def check_address(source_id, archive_service):
        try:
            archive_service.check_source_address(source_id, token=token)
            state()
        except Exception as error:
            emit('notice', str(error))

    def test_model_service(command):
        from hostrun.model_catalog import discover
        status = '连接成功'
        try:
            provider, url = command['provider'], command['url']
            key = embedded_agent.service_key(app.home, provider, url, command.get('key'))
            discover(provider, key, url)
        except Exception as exc:
            status = str(exc)
        emit('model_service_result', {'request': command.get('request'), 'status': status})

    def discover_models(command):
        try:
            if command['action'] == 'configure':
                provider, url = command['provider'], command.get('url', '')
                key = embedded_agent.service_key(app.home, provider, url, command.get('key'))
                embedded_agent.discover_and_configure(app.home, provider=provider, api_key=key, base_url=url)
                emit('configuration_saved', {'request': command.get('request')})
            else:
                embedded_agent.refresh_models(app.home)
        except Exception as exc:
            if command.get('request'):
                emit('model_service_result', {'request': command['request'], 'status': str(exc)})
            else:
                emit('configuration_error' if command['action'] == 'configure' else 'notice', str(exc))
        finally:
            configuring.clear()
            state()

    def delivery_command(command):
        try:
            entity = "turn" if command.get("turn_id") else "delivery"
            identity = command.get("turn_id") or command.get("delivery_id")
            target = service.locate(entity, identity, token=token) if identity else application_service
            DeliveryService(target, channel=deliveries.channel).handle(command, token=token)
        except CommandError as exc:
            emit('command_error',{'schema_version':1,'operation_id':command.get('operation_id'),'code':exc.code,'message':str(exc)})
        except Exception:
            emit('notice','投递操作未能完成，请核实投递状态。')
        finally:
            state()

    location_occupied = {
        "archive": lambda: archive.archive_occupied(token=token),
    }

    def commands():
        nonlocal current, response, draft_precision, chats
        reference_search = threading.Event()
        for line in incoming:
            with dispatch_lock:
                try:
                    cmd = json.loads(line)
                    action = cmd.get('action')
                    if action in {
                        'card_create', 'card_update', 'card_delete', 'card_confirm', 'card_batch',
                        'question_create', 'question_update', 'question_delete', 'question_confirm',
                        'frontier_create', 'frontier_update', 'frontier_delete', 'frontier_confirm',
                        'progress_create', 'progress_update', 'progress_delete', 'progress_confirm',
                        'hpedia_import', 'hpedia_import_decide', 'hpedia_migration_decide',
                    } and not any(pedia['identity'] == locations.current('pedia')['identity']
                                  for pedia in locations.catalog()):
                        raise CommandError('invalid_pedia', '请先选择可用的百科。')
                    if action == 'frontier_agent_progress':
                        directory = cmd.get('workspace')
                        owner = cmd.get('pedia')
                        if app.busy or configuring.is_set():
                            raise CommandError('busy', '请等待当前任务结束。')
                        if directory not in registry['views'] or not Path(directory).is_dir() or not any(
                                item['identity'] == owner for item in locations.active_pedias(directory)):
                            raise CommandError('invalid_workspace', '请在目标工作区激活此知识库。')
                        if owner != locations.current('pedia')['identity']:
                            raise CommandError('invalid_pedia', '前沿所属知识库已切换。')
                        fid = cmd.get('frontier_id')
                        frontier = next((row for row in knowledge.list_frontiers(token=token)
                                         if row['frontier_id'] == fid and row['status'] != 'deleted'), None)
                        if not frontier:
                            raise CommandError('invalid_frontier', '前沿已不可用。')
                        registry['active'] = directory
                        chats, current = restore_view()
                        current = -1
                        remember_view()
                        draft_precision = 'serious'
                        action = 'send'
                        cmd = dict(cmd, action=action, draft=True, task_id=None, expected_version=1,
                                   text=f"请为知识库 {owner} 的前沿 {fid}（{frontier['question']}）查证资料并添加有来源的进展，按正常审批流程提交。")
                    if action in ('configure', 'test_model_service') and cmd.get('request') and (app.busy or configuring.is_set()):
                        emit('model_service_result', {'request': cmd['request'], 'status': '请等待当前任务结束'})
                        continue
                    if configuring.is_set() and action in ('configure', 'refresh_models', 'select_model', 'select_service', 'send'):
                        raise CommandError('configuration_busy', '正在查询模型，请稍后重试')
                    if action in ('save_composer_draft', 'load_composer_draft'):
                        workspace, task_id = cmd.get('workspace'), cmd.get('task_id')
                        if action == 'save_composer_draft':
                            text, files = cmd.get('text'), cmd.get('files', [])
                            if not isinstance(text, str) or not isinstance(files, list):
                                raise CommandError('invalid_draft', '会话草稿格式无效。')
                            if len(text) > 1_000_000 or len(files) > 32:
                                raise CommandError('invalid_draft', '会话草稿过大。')
                            colors = cmd.get('colors', {})
                            if not isinstance(colors, dict) or any(
                                value is not None and (type(value) is not int or not 0 <= value < 100)
                                for value in colors.values()
                            ):
                                raise CommandError('invalid_draft', '会话草稿颜色无效。')
                            service.draft(workspace, task_id, token=token, value={'text': text, 'files': files, 'colors': colors})
                        else:
                            try:
                                draft = service.draft(workspace, task_id, token=token)
                            except (OSError, ValueError):
                                draft = {'text': '', 'files': [], 'error': '无法读取工作区会话草稿。'}
                            emit('composer_draft', {'workspace': workspace, 'task_id': task_id, 'id': cmd.get('id'), **draft})
                        continue
                    if action == 'reference_files':
                        from itertools import islice
                        reference_search.set()
                        reference_search = threading.Event()
                        def search(directory, query, request_id, cancellation):
                            rows = list(islice(file_candidates(directory, query, cancellation.is_set), 40))
                            if cancellation.is_set(): return
                            emit('reference_files', {'id': request_id, 'files': rows})
                        threading.Thread(target=search, args=(registry['active'], str(cmd.get('query', '')), cmd.get('id'), reference_search), daemon=True).start()
                        continue
                    if action in ('select_workspace', 'workspace_copy_resolve'):
                        supplied = cmd.get('path')
                        if isinstance(supplied, str) and str(Path(supplied).resolve()) in pending_workspace_upgrades:
                            raise CommandError('workspace_upgrade_pending', '该旧工作区尚未迁移。重新启动 Horizon 后可重试。')
                        decision = cmd.get('decision') if action == 'workspace_copy_resolve' else None
                        if decision == 'switch' and (app.busy or any(thread.is_alive() for _, thread in scheduler.workers.values())):
                            raise CommandError('workspace_busy', '工作区有运行中的任务，请等待完成后切换位置。')
                        try:
                            proposed = open_workspace(service, registry, supplied, decision=decision, token=token)
                        except CommandError as error:
                            if error.code != 'workspace_copy':
                                raise
                            emit('workspace_copy_detected', error.details)
                            continue
                        workspace = proposed['active']
                        sync_workspace_pedias(workspace)
                        save_registry(proposed)
                        registry.update(proposed)
                        chats, current = restore_view()
                        draft_precision = 'serious'
                    elif action == 'knowledge_writing':
                        from library.pedia.writing import field_counts, requirements

                        kind, values = cmd.get('kind'), cmd.get('values')
                        try:
                            if not isinstance(kind, str) or not isinstance(values, dict) or len(values) > 8 or any(
                                not isinstance(value, str) or len(value.encode("utf-8")) > 100_000
                                for value in values.values()
                            ):
                                raise ValueError("无效的写作字段。")
                            emit('knowledge_writing', {'id': cmd.get('id'), **requirements(kind),
                                                       'counts': field_counts(kind, values)})
                        except (OSError, ImportError, ValueError) as error:
                            emit('knowledge_writing', {'id': cmd.get('id'), 'error': str(error)})
                    elif action in ('skills_get', 'skills_register', 'skills_switch'):
                        try:
                            if action == 'skills_register':
                                skill_registry.register(cmd.get('name'))
                            elif action == 'skills_switch':
                                skill_registry.switch(cmd.get('path'))
                            emit('skill_registry', skill_registry.snapshot())
                        except (OSError, ValueError) as error:
                            emit('skill_registry_error', str(error))
                    elif action == 'create_workspace':
                        name = cmd.get('name')
                        path = cmd.get('path')
                        if not isinstance(name, str) or not name.strip() or not isinstance(path, str) or not Path(path).is_absolute():
                            raise CommandError('invalid_workspace', '请输入工作区名称并选择目录。')
                        try:
                            directory = Path(path).resolve(strict=True)
                            if not directory.is_dir():
                                raise ValueError('workspace is not a directory')
                            check_workspace_home(directory, home)
                            if any(Path(old).resolve() == directory for old in registry['views']):
                                raise CommandError('workspace_exists', '该目录已登记为工作区。')
                            create_pedia = cmd.get('create_pedia', False)
                            if not isinstance(create_pedia, bool):
                                raise CommandError('invalid_pedia', '请选择是否新建知识库。')
                            cache_root = directory / '.horizon-agent'
                            if cache_root.resolve() != cache_root:
                                raise CommandError('invalid_cache_path', '工作区缓存路径不可用。')
                            cache_root.mkdir(exist_ok=True)
                            workspace = str(directory)
                            proposed = {
                                **registry, 'active': workspace,
                                'views': {**registry['views'], workspace: None},
                                'names': {**registry.get('names', {}), workspace: name.strip()},
                            }
                            def register_workspace(provision_token):
                                catalog = read_json(locations.pedia_settings, {})
                                active_ids = catalog.get('workspaces', {}).get(workspace, [])
                                entries = [item for item in catalog.get('entries', []) if item['identity'] in active_ids]
                                proposed.update(open_workspace(service, proposed, workspace, token=token,
                                                               name=name.strip(), pedias=entries))
                                proposed['provision_token'] = provision_token
                                save_registry(proposed)

                            locations.provision_workspace(
                                workspace, cmd.get('active_pedia_ids'), name=name, create_pedia=create_pedia,
                                register=register_workspace,
                            )
                        except CommandError:
                            raise
                        except (OSError, RuntimeError, ValueError) as error:
                            raise CommandError('invalid_workspace', '无法保存工作区，请检查所选目录后重试。') from error
                        registry.update(proposed)
                        chats, current = restore_view()
                        draft_precision = 'serious'
                        app.notify_pedia_scope(workspace)
                        for worker, _ in list(scheduler.workers.values()):
                            worker.notify_pedia_scope(workspace)
                        state()
                        emit('workspace_created', cmd.get('operation_id'))
                        continue
                    elif action == 'remove_workspace':
                        directory = cmd.get('path')
                        if directory in registry['views']:
                            del registry['views'][directory]
                            registry.get('names', {}).pop(directory, None)
                            registry.get('identities', {}).pop(directory, None)
                            if directory == registry['active']:
                                registry['active'] = next(iter(registry['views']), '')
                                chats, current = restore_view()
                                draft_precision = 'serious'
                            save_registry()
                    elif action in ('archive_session', 'restore_session'):
                        directory = cmd.get('workspace', registry['active'])
                        if directory not in registry['views']:
                            raise CommandError('invalid_workspace', '工作区已移除。')
                        identity = cmd.get('task_id')
                        archived = action == 'archive_session'
                        try:
                            service.set_archived(identity, directory, archived, stop=cmd.get('stop') is True, token=token)
                        except CommandError as error:
                            if error.code != 'archive_confirmation': raise
                            emit('archive_confirmation', {'task_id': identity, 'workspace': directory})
                            continue
                        if archived and cmd.get('stop') is True:
                            if app.busy and app.task_id == identity:
                                app.stop()
                            for worker, thread in list(scheduler.workers.values()):
                                if worker.task_id == identity and thread.is_alive():
                                    worker.stop()
                        if directory == registry['active']:
                            selected = identity if not archived else (chats[current]['task_id'] if current >= 0 else None)
                            if archived and selected == identity: selected = None
                            chats, index = task_snapshot(service, selected, token=token, workspace=registry['active'])
                            current = index if chats and selected else -1
                            remember_view()
                        elif archived and registry['views'].get(directory) == identity:
                            registry['views'][directory] = None
                            save_registry()
                    elif action in ('archive_location', 'knowledge_location'):
                        kind = 'archive' if action == 'archive_location' else 'pedia'
                        emit(action, selected_locations[kind])
                    elif action == 'pedia_check_registration':
                        missing = locations.missing_pedia(cmd.get('identity'))
                        if missing:
                            emit('pedia_missing', missing)
                    elif action == 'pedia_set_active':
                        if cmd.get('workspace') != registry['active'] or not isinstance(cmd.get('active'), bool):
                            raise CommandError('invalid_pedia', '请重新选择工作区和百科')
                        workspace = registry['active']
                        before = locations.active_pedias(workspace)
                        locations.set_pedia_active(workspace, cmd.get('identity'), cmd['active'])
                        local = service.for_workspace(workspace)
                        if local:
                            active = locations.active_pedias(workspace)
                            known = {item['identity'] for item in active}
                            missing = [item for item in local_workspace_data(workspace).get('pedias', [])
                                       if item['identity'] not in known and
                                       not any(entry['identity'] == item['identity'] for entry in locations.catalog())]
                            update_workspace(local, pedias=[*active, *missing])
                        if locations.active_pedias(workspace) != before:
                            app.notify_pedia_scope(workspace)
                            for worker, _ in list(scheduler.workers.values()):
                                worker.notify_pedia_scope(workspace)
                        state()
                    elif action in ('pedia_root_get', 'pedia_root_preview', 'pedia_root_migrate', 'pedia_root_connect'):
                        try:
                            if action == 'pedia_root_preview':
                                emit('pedia_root_preview', locations.preview_pedia_root(cmd.get('path')))
                            elif action == 'pedia_root_get':
                                emit('pedia_root', {'root': str(locations.pedia_root)})
                            else:
                                if (app.busy or any(thread.is_alive() for _, thread in scheduler.workers.values())
                                        or knowledge.pedia_occupied(token=token)):
                                    raise CommandError('library_busy', '知识库正在使用，请在任务结束后重试。')
                                if action == 'pedia_root_migrate':
                                    locations.migrate_pedia_root(cmd.get('path'))
                                else:
                                    locations.connect_pedia_root(cmd.get('path'), cmd.get('revision'), cmd.get('choices'))
                                emit('pedia_root', {'root': str(locations.pedia_root), 'saved': True})
                        except (CommandError, OSError) as error:
                            emit('pedia_root_error', {'message': str(error), 'code': getattr(error, 'code', None)})
                    elif action in ('pedia_create', 'pedia_browse', 'pedia_rename'):
                        try:
                            if (app.busy or any(thread.is_alive() for _, thread in scheduler.workers.values())
                                    or knowledge.pedia_occupied(token=token)):
                                raise CommandError('library_busy', '百科正在使用，请在任务结束后重试')
                            if action == 'pedia_create':
                                locations.create_pedia(cmd.get('name'), visibility=cmd.get('visibility'))
                            elif action == 'pedia_rename':
                                locations.rename_pedia(cmd.get('identity'), cmd.get('name'))
                            else:
                                locations.browse_pedia(cmd.get('identity'))
                            selected_locations['pedia'] = locations.current('pedia')
                        except (CommandError, OSError) as error:
                            missing = locations.missing_pedia(cmd.get('identity')) if action == 'pedia_browse' else None
                            if missing:
                                emit('pedia_missing', missing)
                            else:
                                emit('pedia_catalog_error', str(error))
                        else:
                            emit('storage_locations', {**selected_locations, 'changed': 'pedia'})
                            state()
                            emit('pedia_catalog_saved', selected_locations['pedia'])
                    elif action == 'switch_archive':
                        try:
                            kind = 'archive'
                            if (kind not in location_occupied
                                    or not isinstance(cmd.get('path'), str) or not cmd['path'].strip()):
                                raise CommandError('invalid_library_location', '请选择资料库目录')
                            selected_locations[kind] = locations.select(
                                kind, cmd['path'].strip(),
                                occupied=lambda: app.busy or any(thread.is_alive() for _, thread in scheduler.workers.values())
                                or location_occupied[kind](),
                            )
                        except (CommandError, OSError) as error:
                            emit('storage_location_error', str(error))
                        else:
                            emit('storage_locations', {**selected_locations, 'changed': kind})
                            state()
                    elif action in ('enqueue_delivery','send_delivery','reconcile_delivery','resend_delivery'):
                        if exiting.is_set(): raise CommandError('exiting','Desktop is exiting')
                        threading.Thread(target=delivery_command,args=(dict(cmd),),daemon=True).start()
                    elif action in ('feishu_status', 'feishu_install', 'feishu_configure', 'feishu_check', 'feishu_qr'):
                        if exiting.is_set():
                            raise CommandError('exiting', 'Desktop is exiting')
                        if lark_busy.is_set():
                            emit('feishu_adapter_error', {'code': 'lark_busy', 'message': '飞书适配器正在处理请求'})
                        else:
                            lark_busy.set()
                            threading.Thread(target=run_lark_action, args=(dict(cmd),), daemon=True).start()
                    elif action in ('editor_preferences', 'editor_preference_change', 'editor_feedback_handoff', 'report_feedback'):
                        raise CommandError('retired_action', '此报道反馈或旧偏好操作已停用')
                    elif action == 'report_versions':
                        emit('report_versions', reports.list_versions(token=token))
                    elif action == 'report_open':
                        task_id = cmd.get('task_id') or (chats[current]['task_id'] if chats and current >= 0 else None)
                        if not task_id:
                            raise CommandError('not_found', '找不到报道')
                        report = reports.get(cmd.get('report_id'), task_id, token=token, version=cmd.get('version'))
                        emit('report_view', report)
                    elif action == 'report_citation':
                        task_id = cmd.get('task_id') or (chats[current]['task_id'] if chats and current >= 0 else None)
                        if not task_id:
                            raise CommandError('not_found', '找不到报道')
                        citation = reports.citation(cmd.get('report_id'), task_id,
                                                    cmd.get('claim_index'), cmd.get('citation_index'),
                                                    token=token, snapshot_offset=cmd.get('snapshot_offset'),
                                                    version=cmd.get('version'))
                        emit('report_citation', {'report_id': cmd.get('report_id'), 'version': cmd.get('version'), 'citation': citation})
                    elif action in ('retriever_sources', 'retriever_configure', 'retriever_toggle',
                                    'retriever_test', 'retriever_refresh', 'retriever_tavily_budget'):
                        from information_sources.connection import refresh_sources, test_connection
                        from information_sources.registry import (
                            configure_source, discover_sources, invalidate_connection, list_sources, toggle_source,
                        )
                        source = cmd.get('source')
                        added = []
                        try:
                            if action == 'retriever_sources':
                                _, added = discover_sources(service.home)
                            elif action == 'retriever_configure':
                                configure_source(service.home, source, cmd.get('key'))
                            elif action == 'retriever_toggle':
                                toggle_source(service.home, source, cmd.get('enabled'))
                            elif action == 'retriever_tavily_budget':
                                from information_sources.registry import configure_tavily_budget
                                configure_tavily_budget(service.home,
                                    cmd.get('paygo_disabled'), cmd.get('monthly_limit'),
                                )
                                invalidate_connection(service.home, 'tavily')
                            elif action in ('retriever_test', 'retriever_refresh'):
                                def probe(probe_action=action, source_id=source):
                                    try:
                                        if probe_action == 'retriever_refresh':
                                            cards, discovered = refresh_sources(service.home)
                                        else:
                                            test_connection(service.home, source_id)
                                            cards, discovered = list_sources(service.home), []
                                        emit('retriever_sources', {'cards': cards, 'added': discovered,
                                                                   'completed_probe': True})
                                    except Exception:
                                        emit('retriever_error', '无法测试信息源，请重试。')
                                threading.Thread(target=probe, daemon=True).start()
                                continue
                            emit('retriever_sources', {'cards': list_sources(service.home), 'added': added})
                        except CommandError as exc:
                            emit('retriever_error', str(exc))
                        except Exception:
                            emit('retriever_error', '无法读取或更新信息源，请重试。')
                        continue
                    elif action == 'frontier_tracking':
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        frontier_id = cmd.get('frontier_id')
                        emit('frontier_tracking', {"frontier_id": frontier_id,
                             "progress": knowledge.list_progress(frontier_id, token=token)})
                    elif action in ('frontier_open', 'frontier_list', 'frontier_create', 'frontier_update',
                                    'frontier_delete', 'progress_create', 'progress_update', 'progress_delete',
                                    'frontier_confirm', 'progress_confirm'):
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        kind, data = frontier_command(knowledge, cmd, token=token)
                        emit(kind, data)
                        if kind == 'frontier_confirmation':
                            show_return(data)
                            if data['status'] == 'confirmed':
                                for result in data['results']:
                                    if data['entity'] == 'frontier':
                                        emit('frontier_view', result)
                                    else:
                                        frontier_id = result['frontier_id']
                                        emit('frontier_tracking', {"frontier_id": frontier_id,
                                             "progress": knowledge.list_progress(frontier_id, token=token)})
                            state()
                    elif action in ('card_create','card_update','card_delete',
                                    'card_open','card_list','card_query','card_confirm','card_batch'):
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        kind,data=knowledge_card_command(knowledge,cmd,token=token,origin='gui')
                        emit(kind,data)
                        if kind == 'term_confirmation':
                            show_return(data)
                            if data['status'] == 'confirmed':
                                for term in data['results']:
                                    emit('card_view', term)
                            state()
                    elif action == 'hpedia_migration_decide':
                        knowledge.decide_migration(cmd.get('review_id'),cmd.get('target'),token=token)
                        state()
                    elif action in ('pedia_delete', 'pedia_forget_missing'):
                        owner = cmd.get('owner')
                        if action == 'pedia_forget_missing':
                            locations.forget_missing_pedia(owner)
                        else:
                            locations.delete_pedia(owner)
                        for directory in registry['views']:
                            data = local_workspace_data(directory)
                            if any(item['identity'] == owner for item in data.get('pedias', [])):
                                local = service.for_workspace(directory)
                                if local:
                                    update_workspace(local, pedias=[item for item in data['pedias']
                                                                    if item['identity'] != owner])
                                app.notify_pedia_scope(directory)
                                for worker, _ in list(scheduler.workers.values()):
                                    worker.notify_pedia_scope(directory)
                        state()
                        if action == 'pedia_forget_missing':
                            emit('pedia_forgotten', owner)
                    elif action == 'pedia_merge_begin':
                        from library.pedia.collection_merge import begin_merge, merge_view
                        from library.pedia.database import pedia_connection
                        owner = cmd.get('owner') or ''
                        with locations.read_pedia(owner), pedia_connection(home, locations) as db:
                            db.execute("BEGIN IMMEDIATE")
                            session = begin_merge(db, cmd['path'])
                            session['imported'] = len(session['mapping'])
                            view = merge_view(db, session)
                            db.commit()
                        if session['conflicts']:
                            merge_sessions[owner] = session
                        else:
                            merge_sessions.pop(owner, None)
                        emit('pedia_merge_started', {'owner': owner, 'imported': len(session['mapping']),
                                                     **view})
                        state()
                    elif action == 'pedia_merge_abandon':
                        merge_sessions.pop(cmd.get('owner'), None)
                    elif action == 'pedia_merge_confirm':
                        from library.pedia.collection_merge import confirm_pair, merge_view
                        from library.pedia.database import pedia_connection
                        owner = cmd.get('owner') or ''
                        session = merge_sessions[owner]
                        if cmd.get('confirmed') != session.get('confirmed', 0):
                            raise ValueError('此冲突已处理')
                        with locations.read_pedia(owner), pedia_connection(home, locations) as db:
                            db.execute("BEGIN IMMEDIATE")
                            updated = confirm_pair(db, session, cmd['choices'], cmd.get('edits', {}))
                            view = merge_view(db, updated)
                            db.commit()
                        if updated['conflicts']:
                            merge_sessions[owner] = updated
                        else:
                            merge_sessions.pop(owner)
                        emit('pedia_merge_started', {'owner': owner, 'imported': session['imported'], **view})
                        state()
                    elif action == 'pedia_open_location':
                        with locations.read_pedia(cmd.get('owner') or ''):
                            emit('open_selected_chat_path', str(locations.path('pedia')))
                    elif action == 'pedia_link_open':
                        owner, identity, entry_kind = cmd.get('owner'), cmd.get('id'), cmd.get('kind')
                        try:
                            with locations.read_pedia(owner or ''):
                                _, entry = bulletin_board_command(knowledge, {
                                    'action': 'bulletin_open', 'id': identity, 'kind': entry_kind,
                                }, token=token)
                                if entry.get('status') == 'deleted':
                                    raise CommandError('not_found', '原百科条目不可用')
                                terms = knowledge.list(token=token) if entry_kind == 'question' else []
                                progress = knowledge.list_progress(identity, token=token) if entry_kind == 'frontier' else []
                            emit('pedia_link', {'request': cmd.get('request'), 'owner': owner, 'kind': entry_kind,
                                                'id': identity, 'entry': entry, 'terms': terms, 'progress': progress})
                        except CommandError as error:
                            if error.code not in ('not_found', 'invalid_pedia'):
                                raise
                            emit('pedia_link', {'request': cmd.get('request'), 'unavailable': True})
                    elif action in ('bulletin_list','bulletin_open'):
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        emit(*bulletin_board_command(knowledge,cmd,token=token,locations=locations))
                    elif action in ('hpedia_export', 'hpedia_import', 'hpedia_import_decide', 'hpedia_import_pending'):
                        if exiting.is_set():
                            raise CommandError('exiting', 'Desktop is exiting')
                        owner = cmd.get('owner')
                        with locations.read_pedia(owner):
                            if action == 'hpedia_export':
                                emit('hpedia_export', knowledge.export_entries(token=token))
                            elif action == 'hpedia_import_pending':
                                reviews = knowledge.pending_imports(token=token, origin='gui')
                                emit('hpedia_import_pending', {'owner': owner, 'reviews': reviews} if owner else reviews)
                            else:
                                operation_id = cmd.get('operation_id')
                                if action == 'hpedia_import':
                                    review = knowledge.request_import(operation_id, cmd.get('package'), token=token, origin='gui')
                                else:
                                    review = knowledge.decide_import(operation_id, cmd.get('choices'), token=token, origin='gui')
                                emit('hpedia_import_review', {**review, 'owner': owner} if owner else review)
                        if action == 'hpedia_import_decide':
                            state()
                    elif action in ('question_list' ,'question_open','question_create',
                                    'question_update','question_delete','question_confirm'):
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        kind,data=knowledge_question_command(knowledge,cmd,token=token,origin='gui:hpedia')
                        emit(kind,data)
                        if kind == 'question_confirmation' and data['status'] == 'confirmed':
                            for question in data['results']:
                                emit('question_view', question)
                        if kind == 'question_confirmation':
                            show_return(data)
                            state()
                    elif action in ('source_register_content', 'source_register_file', 'source_restore_file',
                                    'source_update', 'source_delete', 'source_confirm'):
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        if action == 'source_confirm':
                            receipt = archive.decide(cmd.get('operation_id'), cmd.get('choice'),
                                                       token=token, origin='gui', expected_entity='source')
                            show_return(receipt)
                        elif action == 'source_register_content':
                            archive.request_content_material({k:v for k,v in cmd.items() if k!='action'}, token=token)
                            emit('content_material_requested', {})
                        elif action == 'source_register_file':
                            archive.request_document_file(cmd.get('path'), {
                                'operation_id':cmd.get('operation_id'), 'title':cmd.get('title'),
                                'summary':cmd.get('summary'), 'source_address':cmd.get('source_address'),
                                'judgment':cmd.get('judgment', 'trusted'),
                            }, token=token, origin='gui', expected_hash=cmd.get('sha256'))
                        else:
                            payload = {k:v for k,v in cmd.items() if k!='action'}
                            operation = action.removeprefix('source_')
                            if action == 'source_restore_file':
                                import base64
                                encoded = payload.pop('original_base64', None)
                                if not isinstance(encoded, str) or len(encoded) > 14 * 1024 * 1024:
                                    raise CommandError('invalid_document', '需要一份有效的源文件')
                                try:
                                    original = base64.b64decode(encoded, validate=True)
                                except ValueError as error:
                                    raise CommandError('invalid_document', '需要一份有效的源文件') from error
                                cached = archive.cache_source(original, payload.pop('media_type', None), token=token)
                                operation = 'restore'
                                payload['file_id'] = cached['file_id']
                            archive.request_source(operation, payload, token=token, origin='gui')
                        state()
                    elif action == 'archive_report_open':
                        emit('archive_report', archive.open_report(cmd.get('report_id'), token=token))
                    elif action == 'source_check_address':
                        threading.Thread(target=check_address, args=(cmd.get('source_id'), archive), daemon=True).start()
                    elif action == 'source_open':
                        source_id = cmd.get('source_id')
                        try:
                            package, original = archive.source_original(
                                source_id, token=token, task_id=cmd.get('task_id'))
                        except CommandError as error:
                            if error.code != 'source_unavailable':
                                raise
                            package = {'document': archive.view_source(source_id, token=token)}
                            original = None
                        if 'document' in package:
                            import base64
                            document = package['document']
                            encoded = base64.b64encode(original).decode('ascii') if original is not None else None
                            pdf = document['media_type'] == 'application/pdf' and encoded is not None
                            emit('private_pdf', {'id':source_id, 'data':encoded} if pdf else None)
                            emit('archive_document', {'document':document, 'available':encoded is not None,
                                                      'original':None if pdf else encoded})
                        elif 'source_url' in package:
                            emit('archive_source_url', {'source_id':source_id, 'url':package['source_url']})
                        else:
                            if original is not None:
                                import base64
                                emit('private_pdf', {'id':package['material_id'], 'data':base64.b64encode(original).decode('ascii')})
                            else:
                                emit('private_pdf', None)
                            emit('material_package', package)
                    elif action in ('test_cleanup_preview', 'test_cleanup_request', 'test_cleanup_confirm'):
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        if action == 'test_cleanup_request':
                            maintenance.request_test_cleanup(cmd.get('operation_id'), token=token, origin='gui',
                                                         selection=cmd.get('selection'))
                            state()
                        elif action == 'test_cleanup_confirm':
                            card = maintenance.decide(cmd.get('operation_id'), cmd.get('choice'), token=token,
                                                    origin='gui', expected_entity='test_cleanup')
                            show_return(card)
                            invalidate_cleaned_progress(card)
                            state()
                        emit('test_cleanup_preview', maintenance.preview_test_cleanup(token=token))
                    elif action in ('agent_archive_confirm', 'agent_progress_confirm', 'agent_cleanup_confirm'):
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        if current < 0 or not chats or cmd.get('task_id') != chats[current]['task_id']:
                            raise CommandError('not_found', '本会话没有该确认请求')
                        origin = 'agent:'+chats[current]['task_id']
                        owner = {'agent_archive_confirm': archive, 'agent_progress_confirm': knowledge, 'agent_cleanup_confirm': maintenance}[action]
                        pending = next((card for card in owner.confirmations(token=token, origin=origin)
                                        if card['operation_id'] == cmd.get('operation_id')), None)
                        if not pending or pending.get('entity', 'term') in ('term','question','frontier'):
                            raise CommandError('retired_knowledge_approval', '知识库修订请使用会话中的逐卡提问。')
                        card = owner.decide(cmd.get('operation_id'),cmd.get('choice'),token=token,origin=origin)
                        show_return(card)
                        invalidate_cleaned_progress(card)
                        state()
                    elif action in ('theme_create','theme_update','theme_archive'):
                        raise CommandError('retired_theme', '请在百科中新增或编辑问题。')
                    elif action in ('theme_open','theme_list','theme_query','theme_source'):
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        kind,data=theme_command(knowledge_themes,cmd,token=token)
                        emit(kind,data)
                    elif action == 'knowledge_search':
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        kind,data=workbench_command(knowledge_workbench,cmd,token=token)
                        emit(kind,data)
                    elif action in ('knowledge_history','knowledge_undo_preview','knowledge_undo'):
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        with locations.read_pedia(cmd.get('owner') if cmd.get('kind') != 'theme' else None):
                            kind,data=knowledge_history_command(
                                {'card': knowledge_cards, 'theme': knowledge_themes,
                                 'frontier': frontier}, cmd, token=token)
                        emit(kind,data)
                        if kind == 'knowledge_undo':
                            state()
                    elif action in ('materials_open','materials_pdf_resolve'):
                        if exiting.is_set():raise CommandError('exiting','Desktop is exiting')
                        package = material_command(materials,cmd,token=token)
                        if package.get('pdf'):
                            import base64
                            original = materials.pdf_original(package['material_id'], token=token)
                            emit('private_pdf', {'id':package['material_id'], 'data':base64.b64encode(original).decode('ascii')})
                        else:
                            emit('private_pdf', None)
                        emit('material_package', package)
                    elif action == 'schedule_command':
                        schedule_request = cmd['command']
                        if not schedule_request.get('schedule_id'):
                            schedule_request = {**schedule_request, 'workspace': schedule_request.get('workspace') or registry['active']}
                        service.schedule_command(schedule_request,token=token)
                        emit('schedule_saved', {'operation_id': schedule_request['operation_id']})
                    elif action in ('pedia_suggestion_decide', 'pedia_update_decide'):
                        raise CommandError('retired_knowledge_approval', '知识库修订请使用会话中的逐卡提问。')
                    elif action == 'set_precision':
                        task_id = cmd.get('task_id')
                        if task_id is None:
                            if current >= 0:
                                raise CommandError('session_changed', '会话已切换，请重新选择精准度。')
                            draft_precision = validate_precision(cmd.get('precision'))
                        else:
                            service.set_precision(task_id, cmd.get('precision'), token=token)
                            refresh_chats()
                    elif action == 'ready':
                        ui_ready.set()
                        missing = locations.missing_pedia()
                        if missing:
                            emit('pedia_missing', missing)
                        try:
                            emit('skill_registry', skill_registry.snapshot())
                        except (OSError, ValueError) as error:
                            emit('skill_registry_error', str(error))
                    elif action == 'export_diagnostics':
                        report = export_report(service.home, code=code, tasks=service.list_turns(token=token))
                        emit('notice', '诊断报告已导出：' + str(report))
                    elif action == 'exit':
                        exiting.set()
                        lark_adapter.stop()
                        scheduler.stopped=True
                        for turn in service.recoverable_turns(token=token):
                            while turn['status'] == 'running':
                                try:
                                    service.transition_turn({'schema_version':1,'operation_id':str(uuid.uuid4()),'turn_id':turn['turn_id'],'expected_version':turn['version'],'action':'pause'},token=token)
                                    break
                                except CommandError as exc:
                                    if exc.code != 'version_conflict': raise
                                    turn = next(t for t in service.list_turns(token=token) if t['turn_id'] == turn['turn_id'])
                        app.stop()
                        emit('exit_ready')
                        break
                    elif action in ('stop','resume_turn','cancel_turn'):
                        if action == 'stop' and cmd.get('task_id') and (current < 0 or cmd['task_id'] != chats[current]['task_id'] or cmd['task_id'] != getattr(app, 'task_id', None)):
                            raise CommandError('session_changed', '运行会话已切换。')
                        if action == 'stop' and app.busy and not getattr(app, 'turn', None):
                            app.stop()
                            continue
                        turn_id = cmd.get('turn_id') or (getattr(app,'turn',None) or {}).get('turn_id')
                        target = next(t for t in service.list_turns(token=token) if t['turn_id'] == turn_id)
                        service.transition_turn({'schema_version':1,'operation_id':cmd.get('operation_id') or str(uuid.uuid4()),'turn_id':turn_id,'expected_version':target['version'],'action':'resume' if action == 'resume_turn' else 'cancel'},token=token)
                        record_event(service.home, 'task_transition', turn_id=turn_id, status='running' if action == 'resume_turn' else 'cancelled')
                        if action != 'resume_turn':
                            for scheduled_worker, scheduled_thread in list(scheduler.workers.values()):
                                if scheduled_worker.turn['turn_id']==turn_id:scheduled_worker.stop()
                            if (getattr(app,'turn',None) or {}).get('turn_id') == turn_id: app.stop()
                    elif action == 'console': app.answers.put(str(cmd['text']))
                    elif action in ('question_draft', 'question_submit'):
                        task_id = chats[current]['task_id'] if current >= 0 else None
                        if not task_id or cmd.get('task_id') != task_id:
                            raise CommandError('session_changed', 'The conversation has changed')
                        if action == 'question_draft':
                            service.change_questions(task_id, 'draft', cmd.get('progress'), token=token)
                            refresh_chats()
                        else:
                            if app.busy:
                                raise CommandError('busy', 'Wait until the current turn finishes')
                            from hostrun.desktop_services.knowledge_questions import KnowledgeQuestions
                            owner = service.locate('task', task_id, token=token)
                            turn = KnowledgeQuestions(owner, knowledge.library, token).submit({
                                'schema_version': 1, 'task_id': task_id,
                                'operation_id': cmd.get('operation_id'),
                                'expected_version': cmd.get('expected_version'),
                                'question_round_id': cmd.get('round_id'),
                            })
                            if any(t['turn_id'] == turn['turn_id'] and t['status'] == 'running'
                                   for t in service.list_turns(task_id, token=token)):
                                start_turn(turn)
                            refresh_chats()
                    elif action == 'send' and app.busy:
                        raise CommandError('busy', '请等待当前任务结束再发送。')
                    elif not app.busy:
                        if action in ('new', 'select') and cmd.get('workspace') and cmd['workspace'] != registry['active']:
                            directory = cmd['workspace']
                            if directory not in registry['views'] or not Path(directory).is_dir():
                                raise CommandError('invalid_workspace', '工作区不可用。')
                            if action == 'select' and not any(row['task_id'] == cmd.get('task_id') for row in task_snapshot(service, None, token=token, workspace=directory)[0]):
                                raise CommandError('invalid_session', '会话不可用。')
                            registry['active'] = directory
                            chats, current = restore_view()
                            draft_precision = 'serious'
                        if action == 'new':
                            current = -1
                            if registry['active']: remember_view()
                            draft_precision = 'serious'
                        elif action == 'select':
                            index = next((i for i,t in enumerate(chats) if t['task_id']==cmd['task_id']),-1) if 'task_id' in cmd else int(cmd['index'])
                            if not 0 <= index < len(chats): raise ValueError('Invalid session')
                            current = index
                            remember_view()
                        elif action == 'test_model_service':
                            threading.Thread(target=test_model_service, args=(dict(cmd),), daemon=True).start()
                        elif action in ('configure', 'refresh_models'):
                            configuring.set()
                            threading.Thread(target=discover_models, args=(dict(cmd),), daemon=True).start()
                        elif action == 'compact':
                            if current < 0 or chats[current]['task_id'] != cmd.get('task_id'):
                                raise CommandError('invalid_session', '请选择要压缩的会话')
                            chat = chats[current]
                            app.busy = True
                            app.cancelled.clear()
                            app.task_id, app.turn = chat['task_id'], None
                            threading.Thread(target=app.run_agent, args=('/compact', chat['session_id']),
                                             kwargs={'compact': True}, daemon=True).start()
                        elif action == 'select_service':
                            embedded_agent.select_service(app.home, cmd['provider'])
                        elif action == 'select_model':
                            embedded_agent.select_model(app.home, cmd['model'])
                        elif action == 'open_chat_file':
                            identity = cmd.get('id')
                            for turn in service.list_turns(chats[current]['task_id'],token=token) if chats and current >= 0 else []:
                                digest = turn.get('attachments')
                                if not digest: continue
                                turn_home = service.turn_home(turn['turn_id'], token=token)
                                manifest = turn_home / 'agent' / 'attachments' / (digest+'.json')
                                files = json.loads(manifest.read_text(encoding='utf8'))
                                selected = next((item for item in files if item['id']==identity), None)
                                if selected:
                                    target_workspace = turn.get('workspace')
                                    data = local_workspace_data(target_workspace)
                                    selected = {**selected, 'path': relocate_path(selected['path'], data.get('origins', []), target_workspace)}
                                if selected:
                                    emit('open_selected_chat_path', selected['path'])
                                    break
                        elif action == 'send':
                            viewed = chats[current]['task_id'] if current >= 0 else None
                            stale_task = 'task_id' in cmd and cmd['task_id'] != viewed
                            if stale_task and cmd.get('draft') and cmd['task_id'] is None and viewed:
                                # Retry of the first send after its draft became the selected task.
                                stale_task = not any(turn['turn_id'] == cmd.get('operation_id')
                                                     for turn in service.list_turns(viewed, token=token))
                            if stale_task or ('workspace' in cmd and cmd['workspace'] != registry['active']):
                                raise CommandError('session_changed', '会话已切换，请核对后重新发送。')
                            if not registry['active']:
                                raise CommandError('workspace_required', '请先选择工作区。')
                            if registry['active'] in pending_workspace_upgrades:
                                raise CommandError('workspace_upgrade_pending', '该旧工作区尚未迁移。重新启动 Horizon 后可重试。')
                            if not isinstance(cmd.get('operation_id'), str) or not cmd['operation_id'].strip() or type(cmd.get('expected_version')) is not int:
                                raise CommandError('invalid_command', 'operation_id and expected_version are required')
                            text = str(cmd['text']).strip()
                            files = (cmd.get('files') or []) + referenced_files(registry['active'], text)
                            files.extend(archive_images(archive, text, selected_locations['archive']['identity'], token=token))
                            extras = {}
                            target = {'draft': True, 'precision': draft_precision, 'workspace': registry['active']} if current < 0 or cmd.get('draft') is True else {'task_id': chats[current]['task_id']}
                            if files:
                                from hostrun.desktop_services.conversation_files import stage
                                if any(item['mime'].startswith('image/') for item in files):
                                    from hostrun.desktop_worker import _agent_environment
                                    check = subprocess.run(embedded_agent.argv(app.home,'check',kind='agent',code=code)+['--check-image'],
                                        cwd=code,env=_agent_environment(),capture_output=True,text=True,timeout=25,
                                        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                                    if check.returncode or not json.loads(check.stdout).get('images'):
                                        raise CommandError('unsupported_images','请切换支持图片的模型或移除图片。')
                                owner = service.for_workspace(registry['active'], create=True) if target.get('draft') else service.locate("task", target['task_id'], token=token)
                                extras['attachments'] = stage(owner.home, files)
                                if not text: text = ' '.join(item['name'] for item in files)
                            if not text: continue
                            turn = service.begin_turn({'schema_version':1,'operation_id':cmd['operation_id'],**target,'expected_version':cmd['expected_version'],'text':text,**extras},token=token)
                            if files: emit('attachments_accepted',cmd['operation_id'])
                            latest = next(t for t in service.list_turns(turn['task_id'],token=token) if t['turn_id'] == turn['turn_id'])
                            if latest['status'] == 'running': start_turn(latest)
                    state()
                except CommandError as exc:
                    refresh_chats()
                    state()
                    error = {'schema_version': 1, 'operation_id': cmd.get('operation_id'),
                             'code': exc.code, 'message': str(exc)}
                    details = getattr(exc, 'details', None)
                    if details is not None:
                        error['details'] = details
                    if cmd.get('action') in ('source_register_file', 'source_register_content'):
                        emit('document_intake_error', str(exc))
                    else:
                        emit('command_error', error)
                        emit('notice', str(exc))
                except Exception as exc:
                    if cmd.get('action') in ('schedule_command', 'send', 'set_precision'):
                        emit('command_error', {'operation_id': cmd.get('operation_id'), 'message': str(exc)})
                    emit('document_intake_error' if cmd.get('action') in ('source_register_file', 'source_register_content') else 'notice', str(exc))
    state()
    if locations.archive_unavailable:
        emit('notice', '旧资料库暂未连接。重新连接后重启 Horizon 并重试迁移。')
    threading.Thread(target=commands, daemon=True).start()
    emit('console_done', None)
    from hostrun.managed_desktop import consume_activation
    exit_code = 0
    try:
        while child.poll() is None:
            with dispatch_lock:
                if not exiting.is_set() and not app.busy and ui_ready.is_set():
                    pending_turns = [t for t in service.recoverable_turns(token=token) if t['task_id'] not in scheduler.task_ids()]
                    if pending_turns:
                        start_turn(pending_turns[0]); state()
                if ui_ready.is_set() and scheduler.step():
                    refresh_chats();state()
            if consume_activation(app.home):
                emit('activate')
            try: kind, data = app.events.get(timeout=.1)
            except queue.Empty: continue
            if kind == 'plan_changed':
                with dispatch_lock:
                    refresh_chats()
                    state()
                continue
            if kind == 'frontier_changed':
                with dispatch_lock:
                    state()
                continue
            if kind == 'card_changed':
                with dispatch_lock:
                    state()
                continue
            if kind == 'theme_changed':
                with dispatch_lock:
                    state()
                continue
            if kind == 'children':
                state()
            if kind == 'agent':
                if getattr(app, 'turn', None):
                    data = {**data, 'turn_id': app.turn['turn_id']}
                if data['type'] == 'text': response += data['text']
                elif data['type'] == 'error': response += '\n错误：' + data['message']
            elif kind == 'term_confirmation_changed':
                state()
            elif kind == 'done':
                if not data or not data.get('durable'):
                    if getattr(app, 'turn', None):
                        turn = app.turn
                        if service.read_turn(turn['turn_id'], token=token)['status'] == 'running':
                            service.commit_turn({'schema_version':1,'operation_id':str(uuid.uuid5(uuid.UUID(turn['task_id']),turn['turn_id']+':complete')),'turn_id':turn['turn_id'],'expected_version':turn['version'],'status':'completed','result':response,'error':''},token=token)
                    else: message('Horizon', response)
                refresh_chats()
                app.busy = False; state()
            emit(kind, data)
        exit_code = child.returncode
    finally:
        outgoing.close()
        incoming.close()
        connection.close()
        lark_adapter.stop()
        scheduler.stop()
        app.closed = True; app.stop(); app.answers.put(None)
        if exit_code:
            record_event(service.home, 'error', code='renderer_exit', exit_code=exit_code)
            raise RuntimeError(f'Electron exited before completing desktop session (exit {exit_code:#x})')
        if os.name == 'nt':
            record_event(service.home, 'desktop_exit', pid=os.getpid(), exit_code=0,
                         status='explicit_exit' if exiting.is_set() else 'renderer_closed')
            os._exit(0)
