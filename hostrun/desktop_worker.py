"""Headless console and agent worker for the TypeScript desktop."""
import json
import os
import subprocess
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from hostrun import console, console_events, embedded_agent
from hostrun.diagnostics import record_event

LIBRARY_READS = {
    "term_request": {"list", "view"},
    "source_request": {"list", "view", "open"},
    "report_request": {"list", "view", "open"},
    "tracking_request": {"list", "view"},
    "question_request": {"list", "view"},
    "test_cleanup_request": {"preview"},
    "writer_reference_request": {"list", "open_example"},
}
MODULE_TOOL_EVENTS = {"assignment_context_request", "assignment_validate_request", "schedule_request", *LIBRARY_READS, "task_cache_request", "workspace_view_request", "retriever_operation_request"}


def _agent_environment():
    # Adapters execute in this owner. Pi and its descendants only need the configured model.
    source_credentials = {
        "BRAVE_API_KEY", "EXA_API_KEY", "NCBI_API_KEY", "OPENALEX_API_KEY",
        "SEMANTIC_SCHOLAR_API_KEY", "SERPAPI_API_KEY", "TAVILY_API_KEY",
    }
    return {**{key: value for key, value in os.environ.items() if key not in source_credentials},
            "HORIZON_PYTHON": sys.executable}


class DesktopWorker:
    def __init__(self):
        self._children = set()
        self._children_cancelled = threading.Event()
        self._child_lock = threading.Lock()
        self._reply_lock = threading.Lock()

    def _reply(self, request_id, result):
        with self._reply_lock:
            self.process.stdin.write(json.dumps({'requestId': request_id, 'result': result}) + '\n')
            self.process.stdin.flush()

    def _delegate_reply(self, event):
        try:
            result = self.delegate(event)
        except Exception:
            result = {'status': 'failed', 'error': 'Delegation rejected by the Agent service'}
        try:
            self._reply(event['requestId'], result)
        except (BrokenPipeError, OSError, ValueError):
            pass

    def _stop_children(self):
        with self._child_lock:
            for process in self._children:
                if process.poll() is None:
                    process.terminate()

    def record_diagnostic(self, event, **metadata):
        metadata.update(task_id=getattr(self, 'task_id', ''),
                        turn_id=(getattr(self, 'turn', None) or {}).get('turn_id', ''))
        record_event(self.home, event, **metadata)

    def _role_request(self, role, event):
        from hostrun.agent_service import CommandError
        from hostrun.role_communication import contract
        if role not in contract()["roles"]:
            raise CommandError("role_forbidden", "此角色不能访问业务工具")
        kind, action = event.get("type"), event.get("action")
        if kind == "schedule_request":
            if role != "char-main":
                raise CommandError("role_forbidden", "只有主代理可以维护定时任务")
            fields = event.get("fields")
            if not isinstance(fields, dict) or action not in ("create", "edit", "pause", "resume"):
                raise CommandError("invalid_command", "需要有效的定时任务操作")
            shared = {"title", "scope", "interval_seconds", "next_at"}
            allowed = shared if action == "create" else {"schedule_id", "expected_version"}
            if action == "edit":
                allowed = allowed | shared
            if (fields.keys() - allowed or (action != "create" and not fields.get("schedule_id"))):
                raise CommandError("invalid_command", "定时任务字段无效")
            command = {**fields, "schema_version":1, "operation_id":event.get("requestId"), "action":action}
            if action == "create":
                command["scope_kind"] = "main_task"
            return self.service.schedule_command(command, token=self.service_token)
        if kind == "workspace_view_request":
            return self._workspace_view(event.get("module"))
        if kind == "task_cache_request":
            return self._cache_request(event)
        if kind == "retriever_operation_request":
            from retriever.operations import role_request
            return role_request(self.home, role, event)
        if kind not in LIBRARY_READS:
            raise CommandError("unknown_tool", "未知业务工具")
        if action not in LIBRARY_READS[kind] and role != "char-librarian":
            raise CommandError("role_forbidden", "只有 Librarian 可写入图书馆")
        if kind == "writer_reference_request":
            from hostrun.editor_preferences import PreferenceService
            service = PreferenceService(self.home, token=self.service_token)
            from hostrun.writer_reference import add_example, list_examples, open_example
            if action == "list":
                return {**service.list(token=self.service_token, task_id=self.task_id), "examples":list_examples(self.home)}
            fields = event.get("fields", {})
            if not isinstance(fields, dict):
                raise CommandError("invalid_preference", "需要写作偏好字段")
            if action == "open_example":
                return open_example(self.home, fields.get("reference_id"), fields.get("offset", 0))
            if action == "add_example":
                return add_example(self.home, event.get("requestId"), fields)
            return service.change({**fields,"action":action,"operation_id":event.get("requestId")},
                                  token=self.service_token, task_id=self.task_id)
        return self._term_request(event)

    def _workspace_view(self, module):
        if module == "sources":
            from retriever.registry import list_sources
            return [{key:row[key] for key in ("id","name","enabled","description")}
                    for row in list_sources(self.home)]
        if module == "schedules":
            from hostrun.agent_scheduling import list_schedules
            return list_schedules(self.service, token=self.service_token)
        if module == "board":
            from hostrun.knowledge_cards import KnowledgeCardService
            from hostrun.librarian import Librarian
            token = self.service_token
            return Librarian(KnowledgeCardService(self.home, token=token), token=token).bulletin_links(token=token)
        from hostrun.agent_service import CommandError
        raise CommandError("unknown_module", "未知业务模块")

    def _cache_request(self, event):
        from hostrun.agent_service import CommandError
        from hostrun.task_cache import TaskCache, artifact_page
        cache = TaskCache(self.home)
        action = event.get("action")
        if action == "clear":
            return cache.clear(operation_id=event.get("requestId"))
        if action == "write" and isinstance(event.get("text"), str):
            return cache.put(event["text"].encode("utf-8"), event.get("mediaType"),
                             operation_id=event.get("requestId"))
        if action == "read":
            data, media = cache.read(event.get("cacheRef"))
            offset = event.get("offset", 0)
            return artifact_page(data, media, offset)
        raise CommandError("invalid_cache_artifact", "缓存操作或字段无效")

    def _role_result(self, role, event, *, context=None):
        from hostrun.agent_service import CommandError
        try:
            if context is not None:
                if event["type"] == "assignment_context_request":
                    return context.context(event)
                if event["type"] == "assignment_validate_request":
                    from hostrun.role_communication import validate_delivery
                    validate_delivery("char-main", event.get("instances"))
                    context.validate(event["instances"])
                    return {"accepted":True}
                raise CommandError("role_forbidden", "此指派只能读取绑定的上下文并返回结果")
            return self._role_request(role, event)
        except CommandError as error:
            return {"status":"returned", "error_code":error.code, "message":str(error)}
        except Exception:
            return {"status":"returned", "error_code":"source_failed" if event["type"] == "retriever_operation_request"
                    else "tool_failed", "message":"业务工具暂时不可用"}

    def _term_request(self, event):
        from hostrun.agent_service import CommandError
        from hostrun.knowledge_cards import KnowledgeCardService
        from hostrun.librarian import Librarian
        token = self.service_token
        librarian = Librarian(KnowledgeCardService(self.home, token=token), token=token)
        operation = event.get("action")
        if event.get("type") == "report_request":
            return self._report_request(librarian, operation, event, token=token)
        if event.get("type") == "source_request":
            return self._source_request(librarian, operation, event, token=token)
        if event.get("type") == "tracking_request":
            return self._tracking_request(librarian, operation, event, token=token)
        if event.get("type") == "question_request":
            return self._question_request(librarian, operation, event, token=token)
        if event.get("type") == "test_cleanup_request":
            return self._test_cleanup_request(librarian, operation, event, token=token)
        if operation == "list":
            return librarian.list(token=token)
        if operation == "view":
            return librarian.view(event.get("termId"), token=token)
        payload = event.get("fields")
        if not isinstance(payload, dict):
            raise CommandError("invalid_command", "需要术语变更内容")
        request_id = event.get("requestId")
        if not isinstance(request_id, str) or not request_id or len(request_id) > 256:
            raise CommandError("invalid_command", "无效的术语请求标识")
        origin = "agent:" + self.task_id
        if operation == "batch":
            changes = payload.get("changes")
            if not isinstance(changes, list) or not 1 <= len(changes) <= 100:
                raise CommandError("invalid_command", "批量写入需要 1 至 100 项变更")
            commands = []
            for index, item in enumerate(changes):
                if not isinstance(item, list) or len(item) != 2 or not isinstance(item[1], dict):
                    raise CommandError("invalid_command", "无效的术语变更")
                action, fields = item
                commands.append((action, {**self._development_fields(event, action, fields), "operation_id": f"{request_id}:{index}",
                                          "schema_version": 1}))
            card = librarian.request_batch(request_id, commands, token=token, origin=origin)
        elif operation in ("create", "update", "archive"):
            command = {**self._development_fields(event, operation, payload),
                       "operation_id": request_id, "schema_version": 1}
            card = librarian.request(operation, command, token=token, origin=origin)
        else:
            raise CommandError("invalid_command", "不支持的术语操作")
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    def _report_request(self, librarian, operation, event, *, token):
        from hostrun.agent_service import CommandError

        origin = "agent:" + self.task_id
        if operation == "list":
            return librarian.list_reports(token=token)
        if operation == "view":
            return librarian.view_report(event.get("reportId"), token=token)
        if operation == "open":
            return librarian.open_report(event.get("reportId"), token=token)
        if operation == "stage":
            return librarian.stage_report(event.get("html"), token=token, origin=origin)
        fields = event.get("fields")
        request_id = event.get("requestId")
        if not isinstance(fields, dict) or not isinstance(request_id, str) or not 1 <= len(request_id) <= 256:
            raise CommandError("invalid_report", "需要有效的报道请求")
        command = {**fields, "operation_id": request_id}
        if operation == "publish_reviewed":
            from hostrun.report_review import receipt
            from hostrun.task_cache import TaskCache
            if set(fields) - {"review_id", "title", "summary", "covered_docs"}:
                raise CommandError("invalid_report", "Unsupported reviewed publication fields")
            reviewed = receipt(self.home, fields.get("review_id"))
            data, _ = TaskCache(self.home).read(reviewed["draft_ref"])
            staged = librarian.stage_report(data.decode("utf-8"), token=token, origin=origin)
            command.update(review_id=reviewed["review_id"], draft_id=staged["draft_id"])
            command.setdefault("covered_docs", [ref["material_ref"] for ref in reviewed["coverage"]])
            operation = "create"
        if operation == "assess":
            command["report_id"] = event.get("reportId")
        card = librarian.request_report(operation, command, token=token, origin=origin)
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    def _source_request(self, librarian, operation, event, *, token):
        from hostrun.agent_service import CommandError

        source_id = event.get("sourceId")
        if operation == "list":
            return librarian.list_sources(token=token)
        if operation == "view":
            return librarian.view_source(source_id, token=token)
        if operation == "open":
            package = librarian.open_source(source_id, token=token, task_id=self.task_id)
            if "document" in package:
                return package
            if "source_url" in package:
                return package
            text = package["original_text"]
            return {"material_id": package["material_id"], "title": package["title"],
                    "original_text": text[:16000], "original_text_truncated": len(text) > 16000,
                    "pdf": bool(package.get("pdf"))}
        fields = event.get("fields")
        if operation == "cache" and isinstance(fields, dict) and set(fields) == {"url"}:
            return librarian.download_source(fields["url"], token=token)
        if operation == "late_fulltext":
            from hostrun.voyager_late_fulltext import bound_material_id
            from hostrun.voyager_materials import MaterialsService

            material_id = bound_material_id(getattr(self, "turn", None))
            if not material_id:
                raise CommandError("invalid_document", "本轮没有绑定的补交全文")
            if not isinstance(fields, dict) or set(fields) - {"offset"}:
                raise CommandError("invalid_document", "需要有效的全文阅读位置")
            offset = fields.get("offset", 0)
            materials = MaterialsService(self.home, token=token)
            package = materials.get_package(material_id, token=token, task_id=self.task_id)
            body = package["original_text"]
            if (package.get("archived") or package.get("academic", {}).get("status") != "available"
                    or type(offset) is not int or not 0 <= offset < len(body)):
                raise CommandError("invalid_document", "全文原件或阅读位置不可用")
            page = body[offset:offset + 16000]
            next_offset = offset + len(page)
            cached = librarian.cache_source(materials.pdf_original(material_id, token=token), "application/pdf",
                                            token=token) if offset == 0 else {}
            return {**cached, "title": package["title"], "original_text": page,
                    "next_offset": next_offset if next_offset < len(body) else None}
        request_id = event.get("requestId")
        if not isinstance(fields, dict) or not isinstance(request_id, str) or not 1 <= len(request_id) <= 256:
            raise CommandError("invalid_command", "需要有效的资料库来源变更")
        development_action = "create" if operation == "import" else operation
        command = {**self._development_fields(event, development_action, fields), "operation_id": request_id}
        if operation == "create" and "cache_ref" in command:
            from hostrun.task_cache import TaskCache
            data, media_type = TaskCache(self.home).read(command.pop("cache_ref"))
            command["source_files"] = [librarian.cache_source(data, media_type, token=token)["file_id"]]
        if source_id:
            command["source_id"] = source_id
        action = "register" if operation == "create" else operation
        card = librarian.request_source(action, command, token=token, origin="agent:" + self.task_id)
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    def _tracking_request(self, librarian, operation, event, *, token):
        from hostrun.agent_service import CommandError

        entity = event.get("entity")
        if entity not in ("frontier", "progress"):
            raise CommandError("invalid_command", "请选择前沿或进展")
        frontier_id = event.get("frontierId")
        if operation == "list":
            return (librarian.list_frontiers(token=token) if entity == "frontier"
                    else librarian.list_progress(frontier_id, token=token))
        if operation == "view" and entity == "frontier":
            return librarian.view_frontier(frontier_id, token=token)
        fields, request_id = event.get("fields"), event.get("requestId")
        if not isinstance(fields, dict) or not isinstance(request_id, str) or not 1 <= len(request_id) <= 256:
            raise CommandError("invalid_command", "需要有效的前沿或进展变更")
        command = {**self._development_fields(event, operation, fields),
                   "operation_id": request_id, "schema_version": 1}
        if frontier_id is not None:
            command["frontier_id"] = frontier_id
        submit = librarian.request_frontier if entity == "frontier" else librarian.request_progress
        card = submit(operation, command, token=token, origin="agent:" + self.task_id)
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    @staticmethod
    def _development_fields(event, action, fields):
        if action == "create" and event.get("testData") is True:
            return {**fields, "test_data": True}
        return fields

    def _question_request(self, librarian, operation, event, *, token):
        from hostrun.agent_service import CommandError

        question_id = event.get("questionId")
        if operation == "list":
            return librarian.list_questions(token=token)
        if operation == "view":
            return librarian.view_question(question_id, token=token)
        fields, request_id = event.get("fields"), event.get("requestId")
        if not isinstance(fields, dict) or not isinstance(request_id, str) or not 1 <= len(request_id) <= 256:
            raise CommandError("invalid_command", "需要有效的百科问题变更")
        command = {**self._development_fields(event, operation, fields),
                   "operation_id": request_id, "schema_version": 1}
        if question_id is not None:
            command["question_id"] = question_id
        card = librarian.request_question(operation, command, token=token, origin="agent:" + self.task_id)
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    def _test_cleanup_request(self, librarian, operation, event, *, token):
        from hostrun.agent_service import CommandError

        selection = event.get("selection")
        if operation == "preview":
            return librarian.preview_test_cleanup(token=token, selection=selection)
        request_id = event.get("requestId")
        if operation != "request" or not isinstance(request_id, str) or not 1 <= len(request_id) <= 256:
            raise CommandError("invalid_command", "需要有效的测试内容清理请求")
        card = librarian.request_test_cleanup(request_id, token=token, origin="agent:" + self.task_id,
                                             selection=selection)
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    def run_agent(self, task, session_id=None, history=None):
        completed_text = None
        failure = None
        turn = getattr(self, 'turn', None)
        self._children_cancelled.clear()
        pool = ThreadPoolExecutor(max_workers=32)
        committed = False
        try:
            if turn and turn.get('late_editor_input'):
                from hostrun.voyager_late_fulltext import bound_material_id, newsroom_prompt

                task = newsroom_prompt(bound_material_id(turn))
            argv = embedded_agent.argv(self.home, task, kind='agent', code=Path(self.resolved['code']), session_id=session_id)
            turn = getattr(self, 'turn', None)
            if turn:
                argv.extend(['--turn-id', turn['turn_id']])
                self._attempt(turn)
            if session_id is not None and history:
                argv.append('--history-stdin')
            env = _agent_environment()
            if turn:
                from retriever.registry import list_sources
                env['HORIZON_RETRIEVER_SOURCES'] = json.dumps([
                    {key: card[key] for key in ('id', 'name', 'enabled')}
                    for card in list_sources(self.home)
                ], ensure_ascii=False)
            self.process = subprocess.Popen(argv, cwd=self.resolved['code'], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            self.record_diagnostic('task_started', pid=getattr(self.process, 'pid', None), parent_pid=os.getpid())
            # Drain stderr without exposing provider credentials in UI logs.
            threading.Thread(target=lambda p=self.process: p.stderr.read(), daemon=True).start()
            if session_id is not None and history:
                self.process.stdin.write(json.dumps({'type': 'history', 'messages': history}, ensure_ascii=False) + '\n')
                self.process.stdin.flush()
            if self.cancelled.is_set():
                self.process.terminate()
            for line in self.process.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get('type') in MODULE_TOOL_EVENTS:
                    self._reply(event['requestId'], self._role_result('char-main', event))
                    continue
                if event.get('type') == 'delegate_request':
                    pool.submit(self._delegate_reply, event)
                    continue
                if event.get('type') in ('retry','error'):
                    self.record_diagnostic(event['type'], **{k:v for k,v in event.items() if k != 'type'})
                if event.get('type') == 'error':
                    failure = {key:event.get(key) for key in ('category','retryable','attempts','message')}
                    if failure.get('category') not in ('authentication','configuration','quota','transient','permanent','cancelled'):
                        failure['category'] = 'permanent'
                if event.get('type') == 'final':
                    completed_text = event.get('text', '')
                self.events.put(('agent', event))
            code = self.process.wait()
            if not code and completed_text is not None and turn:
                self._commit_result(turn, completed_text)
                committed = True
            if code:
                self.events.put(('agent', {'type': 'error', 'message': f'Agent 退出 ({code})'}))
        except embedded_agent.ModelConfigurationMissing:
            failure = {'category':'configuration','retryable':False,'attempts':0,
                       'message':'请在 Horizon 初始化流程中配置模型 API Key'}
            self.record_diagnostic('error', **failure)
            self.events.put(('agent', {'type':'error', **failure}))
        except Exception as exc:
            self.record_diagnostic('error', code=type(exc).__name__)
            self.events.put(('agent', {'type': 'error', 'message': str(exc)}))
        finally:
            self.record_diagnostic('task_finished', status='completed' if committed else 'interrupted')
            try:
                if turn and not committed:
                    self.service.commit_turn({'schema_version':1,'operation_id':str(uuid.uuid5(uuid.UUID(self.task_id),turn['turn_id']+':incomplete:'+str(turn['version']))),'turn_id':turn['turn_id'],'expected_version':turn['version'],'status':'cancelled' if self.cancelled.is_set() else 'recovery_required','result':'','error':(failure or {}).get('message') or 'Execution interrupted; review before retrying','failure':failure},token=self.service_token)
            except Exception:
                self.events.put(('agent', {'type':'error','message':'Could not persist execution state; recovery will consult the committed ledger'}))
            finally:
                try:
                    self._children_cancelled.set()
                    self._stop_children()
                    pool.shutdown(wait=True, cancel_futures=True)
                    process = self.process
                    if process and hasattr(process, 'poll') and process.poll() is None:
                        try:
                            process.terminate()
                            process.wait(timeout=10)
                        except Exception:
                            process.kill()
                            process.wait(timeout=10)
                finally:
                    self.process = None
                    self.events.put(('done', {'durable': True} if turn else None))

    def _attempt(self, turn):
        self.current_snapshots = self.version_provider()
        self.service.attempt_turn({
            'schema_version': 1, 'operation_id': str(uuid.uuid4()), 'turn_id': turn['turn_id'],
            'snapshots': self.current_snapshots,
        }, token=self.service_token)

    def _commit_result(self, turn, result):
        self.service.commit_turn({
            'schema_version': 1, 'operation_id': str(uuid.uuid5(uuid.UUID(self.task_id), turn['turn_id'] + ':complete')),
            'turn_id': turn['turn_id'], 'expected_version': turn['version'],
            'status': 'completed', 'result': result, 'error': '',
        }, token=self.service_token)

    def delegate(self, event):
        from hostrun.agent_capacity import child_slot
        with child_slot(self.service, self.service_token, self._children_cancelled):
            return self._delegate(event)

    def _delegate(self, event):
        request_id = str(event.get('requestId', ''))
        if not request_id or len(request_id) > 256:
            raise ValueError('Invalid delegation request')
        operation = str(uuid.uuid5(uuid.UUID(self.task_id), json.dumps([self.input_version, request_id])))
        existing = next((item for item in self.service.list_children(self.task_id, token=self.service_token) if item.get('start_operation_id') == operation), None)
        if existing:
            if existing['role'] != event.get('role') or existing['input_text'] != event.get('input'):
                raise ValueError('Delegation identity conflicts with committed input')
            if existing['status'] != 'running':
                self.record_diagnostic('child_reused', child_id=existing['child_id'], status=existing['status'])
                return existing
        voyager_context = None
        if event.get('role') == 'voyager':
            from hostrun.voyager_child import child_evidence
            from hostrun.voyager_service import VoyagerService
            voyager_context = child_evidence(VoyagerService(self.home, token=self.service_token),
                event.get('input'), self.task_id, token=self.service_token)
        editor_context = None
        saved_report = None
        if event.get('role') == 'editor':
            from hostrun.editor_reports import (DEFAULT_PREFERENCE_VERSION, ReportService, build_editor_context,
                                                read_report_response, report_evidence)
            from hostrun.editor_synthesis import commit_synthesis, confirmed_knowledge, prepare_synthesis, synthesis_input
            from hostrun.knowledge_cards import KnowledgeCardService
            from hostrun.librarian import Librarian
            from hostrun.editor_preferences import PreferenceService

            reports = ReportService(self.home, token=self.service_token)
            material_id = event.get('input')
            synthesis = synthesis_input(material_id)
            if synthesis and {'report_id', 'base_version'} & synthesis.keys():
                raise ValueError('Invalid initial synthesis')
            writing = synthesis or {}
            if synthesis is None and isinstance(material_id, str) and material_id.lstrip().startswith('{'):
                command = json.loads(material_id)
                if (isinstance(command, dict) and 'report_id' not in command
                        and isinstance(command.get('material_id'), str)
                        and command.keys() <= {'material_id', 'once', 'frontier_id'}):
                    material_id = command['material_id']
                    writing = command
                else:
                    raise ValueError('Invalid Editor input')
            selected = synthesis['material_ids'] if synthesis else material_id
            saved_report = reports.get_by_operation(operation, self.task_id, selected, token=self.service_token)
            if saved_report is None and synthesis:
                editor_context, evidence, versions, reposts = prepare_synthesis(
                    reports, self.home, self.task_id, synthesis, token=self.service_token)
            elif saved_report is None:
                evidence = report_evidence(reports.materials, material_id, self.task_id,
                                           token=self.service_token)
                known = confirmed_knowledge(self.home, token=self.service_token)
                versions = {'knowledge': [{key: item[key] for key in ('kind', 'id', 'version')}
                                          for item in known],
                            'preferences': [DEFAULT_PREFERENCE_VERSION]}
                editor_context = build_editor_context(evidence, known)
            if editor_context is not None:
                frontier_id = writing.get('frontier_id')
                effective = PreferenceService(self.home, token=self.service_token).effective(
                    token=self.service_token, frontier_id=frontier_id, once=writing.get('once'))
                editor_context['writing_style'] = {key: row['value'] for key, row in effective.items()}
                versions['preferences'] = [{**row, 'key': key} for key, row in effective.items()]
                if frontier_id:
                    versions['writing_frontier_id'] = frontier_id
                    frontier = Librarian(KnowledgeCardService(self.home, token=self.service_token),
                                         token=self.service_token).view_frontier(frontier_id, token=self.service_token)
                    editor_context['frontier'] = {key: frontier[key] for key in ('frontier_id', 'version', 'question')}
                    versions['knowledge'].append({'kind': 'frontier', 'id': frontier_id, 'version': frontier['version']})
        child_context = voyager_context if voyager_context is not None else editor_context
        if existing:
            child = existing
        else:
            child = self.service.start_child({'schema_version': 1, 'operation_id': operation,
                'task_id': self.task_id, 'role': event.get('role'), 'input_text': event.get('input'),
                'input_version': self.input_version, 'snapshots': getattr(self, 'current_snapshots', {})}, token=self.service_token)
            child = next(item for item in self.service.list_children(self.task_id, token=self.service_token) if item['child_id'] == child['child_id'])
        if child['status'] != 'running':
            self.record_diagnostic('child_reused', child_id=child['child_id'], status=child['status'])
            return child
        child = self.service.attempt_child({'schema_version':1,'operation_id':str(uuid.uuid4()),'child_id':child['child_id'],'expected_version':child['version'],'snapshots':getattr(self,'current_snapshots',{})},token=self.service_token)
        self.events.put(('children', None))
        output = ''
        status, error = 'failed', ''
        child_failure = None
        saw_voyager_context = False
        saw_editor_context = False
        child_process = None
        instances = None
        try:
            if self.cancelled.is_set() or self._children_cancelled.is_set():
                raise RuntimeError('Task cancelled')
            if saved_report is not None:
                output = json.dumps({'report_id': saved_report['report_id'],
                                     'version': saved_report['version']})
            else:
                task = ('Use voyager_context to return an evidence package for this retrieval.'
                        if voyager_context is not None else 'Read editor_context and return the report JSON.'
                        if editor_context is not None else child['input_text'])
                bound_context = None
                if child['role'].startswith('char-'):
                    from hostrun.role_communication import assignment, bind_context
                    envelope = assignment(task)
                    bound_context = bind_context(self.home, self.service_token, child['role'], envelope)
                    task = json.dumps(envelope, ensure_ascii=False)
                argv = embedded_agent.argv(self.home, task, kind='agent',
                    code=Path(self.resolved['code']), session_id=child['session_id'])
                argv.extend(['--child-role', child['role']])
                context_pipe = subprocess.PIPE if child_context is not None or child['role'].startswith('char-') else subprocess.DEVNULL
                child_process = subprocess.Popen(argv, cwd=self.resolved['code'],
                    env=_agent_environment(), stdin=context_pipe,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8',
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                with self._child_lock:
                    self._children.add(child_process)
                self.record_diagnostic('child_started', child_id=child['child_id'], session_id=child['session_id'],
                                       pid=getattr(child_process, 'pid', None), parent_pid=os.getpid())
                threading.Thread(target=lambda p=child_process: p.stderr.read(), daemon=True).start()
                if child_context is not None:
                    child_process.stdin.write(json.dumps(child_context, ensure_ascii=False) + '\n')
                    child_process.stdin.close()
                if self.cancelled.is_set() or self._children_cancelled.is_set():
                    child_process.terminate()
                for line in child_process.stdout:
                    try: item = json.loads(line)
                    except ValueError: continue
                    if item.get('type') in MODULE_TOOL_EVENTS:
                        reply = self._role_result(child['role'], item, context=bound_context)
                        child_process.stdin.write(json.dumps({'requestId':item['requestId'], 'result':reply}) + '\n')
                        child_process.stdin.flush()
                        continue
                    if item.get('type') in ('retry', 'error'):
                        self.record_diagnostic(item['type'], child_id=child['child_id'],
                                               **{k:v for k,v in item.items() if k != 'type'})
                    if item.get('type') == 'error':
                        child_failure = {key:item.get(key) for key in ('category','retryable','attempts','message')}
                    if item.get('type') == 'final':
                        output = str(item.get('text', ''))[:100000]
                        instances = item.get('instances')
                    if item.get('type') == 'tool_result':
                        if item.get('name') == 'voyager_context' and not item.get('isError'):
                            saw_voyager_context = True
                        if item.get('name') == 'editor_context' and not item.get('isError'):
                            saw_editor_context = True
                        self.events.put(('agent', {'type': 'tool_result', 'name': child['role'] + ': ' + str(item.get('name')), 'isError': item.get('isError', False)}))
                exit_code = child_process.wait()
                if exit_code or self.cancelled.is_set() or self._children_cancelled.is_set() or not (output.strip() or instances):
                    raise RuntimeError('Child failed or cancelled')
                if bound_context is not None:
                    from hostrun.role_communication import validate_delivery
                    validate_delivery("char-main", instances)
                    bound_context.validate(instances)
                if voyager_context is not None:
                    if not saw_voyager_context:
                        raise RuntimeError('Voyager did not read the bound retrieval')
                    output = json.dumps({'evidence': voyager_context, 'analysis': output[:12000]}, ensure_ascii=False)
                if editor_context is not None:
                    if not saw_editor_context:
                        raise RuntimeError('Editor did not read the bound material')
                    reviewed = read_report_response(output, synthesis=True)
                    if synthesis:
                        receipt = commit_synthesis(
                            reports, operation, self.task_id, synthesis, editor_context, evidence, versions,
                            reposts, reviewed, token=self.service_token, task_version=self.input_version)
                    else:
                        report = reports.save(operation, self.task_id, evidence, versions,
                                              reviewed['claims'], token=self.service_token,
                                              keeper_proposals=reviewed.get('keeper_proposals'),
                                              task_version=self.input_version)
                        receipt = {'report_id': report['report_id'], 'version': report['version']}
                    output = json.dumps(receipt, ensure_ascii=False)
            status = 'succeeded'
        except Exception:
            error = 'Child execution failed or was cancelled; completed sibling results are retained.'
        finally:
            if child_process and child_process.poll() is None:
                child_process.terminate()
                try:
                    child_process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child_process.kill()
                    child_process.wait(timeout=10)
            with self._child_lock:
                self._children.discard(child_process)
        completed = self.service.finish_child({'schema_version': 1,
            'operation_id': str(uuid.uuid5(uuid.UUID(operation), 'finish:'+str(child['version']))),
            'child_id': child['child_id'], 'expected_version': child['version'], 'status': status, 'result': output, **({'instances': instances} if instances is not None else {}), 'error': error, 'failure': child_failure}, token=self.service_token)
        self.record_diagnostic('child_finished', child_id=child['child_id'], status=status)
        self.events.put(('children', None))
        return completed

    def stop(self):
        self.cancelled.set()
        self._children_cancelled.set()
        self._stop_children()
        if self.process and self.process.poll() is None:
            self.process.terminate()

    def read(self, prompt=''):
        if self.closed:
            raise EOFError
        self.events.put(('prompt', prompt))
        value = self.answers.get()
        if value is None:
            raise EOFError
        return value

    def write(self, text):
        self.events.put(('log', text))

    def flush(self):
        pass

    def run_console(self):
        try:
            from hostrun import update_kb_review
            result = console.serve(self.home, resolved=self.resolved, isatty=lambda: True, reader=self.read, out=self, set_title=lambda _: True, events=console_events.live,
                review=lambda home, service=None: update_kb_review.run(home, service=service, out=self, isatty=lambda: True, key_reader=lambda: self.read('审阅选项：')))
            self.write('\nConsole: ' + str(result.get('reason', 'stopped')) + '\n')
        except Exception as exc:
            self.write('\nConsole error: ' + str(exc) + '\n')
        finally:
            self.events.put(('console_done', None))
