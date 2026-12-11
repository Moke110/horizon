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
from hostrun.desktop_services import pdf_tools

LIBRARY_READS = {
    "term_request": {"list", "view"},
    "source_request": {"list", "view", "open"},
    "report_request": {"list", "view", "open"},
    "tracking_request": {"list", "view"},
    "question_request": {"list", "view"},
    "test_cleanup_request": {"preview"},
}
MODULE_TOOL_EVENTS = {*pdf_tools.EVENTS, "assignment_context_request", "assignment_validate_request", "schedule_request", "conversation_question_request", "knowledge_maintenance_request", "strict_output_request", *LIBRARY_READS, "task_cache_request", "workspace_view_request", "retriever_operation_request"}


def _stage_prompt(home, task):
    """Publish a complete content-addressed prompt before passing its path to Pi."""
    import hashlib
    import tempfile

    data = task.encode("utf-8")
    path = home / "agent" / "prompts" / (hashlib.sha256(data).hexdigest() + ".txt")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_bytes() == data:
        return path
    fd, staged = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        try:
            if os.name == "nt":
                # Windows rename publishes once without replacing a concurrent reader's file.
                try:
                    os.rename(staged, path)
                except FileExistsError:
                    if path.read_bytes() != data:
                        os.replace(staged, path)
            else:
                os.replace(staged, path)
        except PermissionError:
            if not path.is_file() or path.read_bytes() != data:
                raise
    finally:
        Path(staged).unlink(missing_ok=True)
    return path


def _observed_pedia_read(event, reply):
    if event.get("type") not in ("term_request", "question_request"):
        return False
    if event.get("action") == "list":
        return isinstance(reply, list)
    return (event.get("action") == "view" and isinstance(reply, dict)
            and not reply.get("error_code") and bool(reply.get("card_id") or reply.get("question_id")))


def _agent_environment(home):
    # Adapters execute in this owner. Pi and its descendants only need the configured model.
    source_credentials = {
        "BRAVE_API_KEY", "EXA_API_KEY", "NCBI_API_KEY", "OPENALEX_API_KEY",
        "SEMANTIC_SCHOLAR_API_KEY", "SERPAPI_API_KEY", "TAVILY_API_KEY",
    }
    return {**{key: value for key, value in os.environ.items() if key not in source_credentials},
            "HORIZON_HOME": str(home), "HORIZON_RUNTIME": str(home), "HORIZON_PYTHON": sys.executable}


class DesktopWorker:
    def __init__(self):
        self._children = set()
        self.library_locations = None
        self._children_cancelled = threading.Event()
        self._child_lock = threading.Lock()
        self._reply_lock = threading.Lock()

    def _reply(self, request_id, result):
        with self._reply_lock:
            self.process.stdin.write(json.dumps({'requestId': request_id, 'result': result}) + '\n')
            self.process.stdin.flush()

    def _delegate_reply(self, event):
        try:
            from hostrun.desktop_services.term_review import ReviewRequired
            from hostrun.desktop_services.strict_delivery import StrictDelivery
            turn = getattr(self, 'turn', None) or {}
            delivery = StrictDelivery(self, turn) if turn.get('precision') == 'strict' else None
            if event.get('type') == 'term_review_request':
                if delivery is None:
                    raise ReviewRequired('仅严格模式审核交付物。')
                result = delivery.review(event.get('writerChildId'))
            else:
                from hostrun.role_communication import assignment
                envelope = assignment(event.get('input', ''))
                candidate_id = envelope.get('verifies')
                if candidate_id:
                    raise ReviewRequired('旧百科差异审核已停用。请修正拟议交付版本，或先通过逐卡提问审核明确的知识库修订。')
                else:
                    child = self.delegate(event)
                    result = delivery.stage(child) if delivery is not None else child
        except ReviewRequired as error:
            result = {'status':'failed','error':str(error)}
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
        turn = getattr(self, 'turn', None) or {}
        maintenance = bool(turn.get('turn_id')) and getattr(self, '_maintenance_turn', None) == turn['turn_id']
        if kind in pdf_tools.EVENTS:
            if maintenance and not pdf_tools.EVENTS[kind]['maintenance']:
                raise CommandError('role_forbidden', '本轮不可使用该工具')
            return pdf_tools.pdf_request(self, role, event)
        if maintenance and kind not in ('knowledge_maintenance_request', 'conversation_question_request'):
            raise CommandError("role_forbidden", "知识维护只允许在固定范围内审核和提问。")
        strict = turn.get('precision') == 'strict' and not maintenance
        if kind == "strict_output_request":
            from hostrun.desktop_services.strict_output import StrictOutput
            from hostrun.desktop_services.strict_delivery import StrictDelivery
            from hostrun.desktop_services.term_review import ReviewRequired
            if role != "char-main" or not strict:
                raise CommandError("role_forbidden", "Strict release requires the Strict main agent")
            output = StrictOutput(self, turn)
            try:
                if action == "files":
                    return output.release(event.get("files"))
                text = event.get("text")
                if action not in ("conclusion", "plan", "final") or not isinstance(text,str) or not text.strip():
                    raise CommandError("invalid_command", "Choose a file group or a substantive conclusion")
                if action == 'final' and StrictDelivery(self,turn).has_registered_delivery():
                    return {'status':'approved'}
                receipt = output.review_text(text,kind='chat' if action == 'final' else action)
                if action == 'final':
                    self._strict_final_receipt = turn['turn_id'], text
                if action == "conclusion":
                    operation = event.get("requestId")
                    if not any(row.get('type') == 'reviewed_stage' and row.get('toolCallId') == operation
                               for row in self.service.list_trace(self.task_id, token=self.service_token)):
                        review = {'type':'reviewed_stage','name':receipt['reviewer'],'toolCallId':operation,'output':text}
                        saved = self.service.append_trace(turn['turn_id'], review, token=self.service_token)
                        self.events.put(('trace',{**saved,'task_id':self.task_id}))
                return {**receipt,'status':'approved'}
            except ReviewRequired as error:
                raise CommandError("review_returned", str(error)) from error
        if kind == "knowledge_maintenance_request":
            if role != "char-main":
                raise CommandError("role_forbidden", "只有主代理可以运行知识维护。")
            from hostrun.desktop_services.knowledge_maintenance import maintain_knowledge
            return maintain_knowledge(self, event)
        if kind == "conversation_question_request":
            if role != "char-main" or action not in ("start", "withdraw", "propose_knowledge", "clarify"):
                raise CommandError("role_forbidden", "Only the main agent can ask or withdraw questions")
            if maintenance and action in ('start', 'clarify'):
                from hostrun.desktop_services.knowledge_maintenance import maintenance_context
                scope = maintenance_context(self.service.read_task(self.task_id, token=self.service_token)) or {}
                if scope.get('initialization_authorized'):
                    raise CommandError('invalid_maintenance', '初始化已获确认，请继续处理已绑定的资料。')
            if action == "propose_knowledge":
                from hostrun.desktop_services.knowledge_questions import KnowledgeQuestions
                from hostrun.domain_operations import KnowledgeOperations
                from library.pedia.knowledge_cards import KnowledgeCardService
                token = self.service_token
                if self.library_locations is None:
                    raise CommandError("invalid_pedia_target", "Knowledge changes require a workspace")
                cards = KnowledgeCardService(self.home, token=token, locations=self.library_locations)
                library = KnowledgeOperations(cards, token=token, locations=self.library_locations).library
                from hostrun.desktop_services.strict_output import StrictOutput
                from hostrun.desktop_services.term_review import ReviewRequired
                try:
                    from hostrun.desktop_services.knowledge_maintenance import maintenance_context
                    context = maintenance_context(self.service.read_task(self.task_id, token=token))
                    locate = getattr(self.service, 'locate', None)
                    owner = locate('task', self.task_id, token=token) if locate else self.service
                    result = KnowledgeQuestions(owner, library, token).start(
                        self.task_id, event.get("requestId"), event.get("changes"),
                        review=StrictOutput(self, turn).review_proposal if strict and context is None else None,
                        maintenance=context)
                except ReviewRequired as error:
                    raise CommandError("review_returned", str(error)) from error
            elif action == "clarify":
                clarifications = {"scope":"请说明希望本轮处理的范围。", "location":"请说明要处理的路径或工作区。",
                                  "format":"请说明希望采用的交付格式。", "priority":"请说明应优先处理什么。"}
                topic = event.get("topic")
                if not isinstance(topic,str) or topic not in clarifications:
                    raise CommandError("invalid_questions", "Unknown clarification topic")
                result = self.service.change_questions(self.task_id, "start", {
                    "id":event.get("requestId"), "questions":[{"kind":"text","text":clarifications[topic]}],
                }, token=self.service_token)
            else:
                fields = {"id": event.get("requestId") if action == "start" else event.get("id"),
                          "questions": event.get("questions")}
                if strict and action == "start":
                    from hostrun.desktop_services.strict_output import StrictOutput
                    from hostrun.desktop_services.term_review import ReviewRequired
                    try:
                        StrictOutput(self, turn).review_text(json.dumps(fields["questions"], ensure_ascii=False), kind="question")
                    except ReviewRequired as error:
                        raise CommandError("review_returned", str(error)) from error
                result = self.service.change_questions(self.task_id, action, fields, token=self.service_token)
            self.events.put(("plan_changed", self.task_id))
            return result
        if kind == "schedule_request":
            if role != "char-main":
                raise CommandError("role_forbidden", "只有主代理可以维护定时任务")
            fields = event.get("fields")
            if not isinstance(fields, dict) or action not in ("create", "edit", "pause", "resume"):
                raise CommandError("invalid_command", "需要有效的定时任务操作")
            shared = {"title", "scope", "interval_seconds", "next_at", "precision"}
            allowed = shared if action == "create" else {"schedule_id", "expected_version"}
            if action == "edit":
                allowed = allowed | shared
            if (fields.keys() - allowed or (action != "create" and not fields.get("schedule_id"))):
                raise CommandError("invalid_command", "定时任务字段无效")
            command = {**fields, "schema_version":1, "operation_id":event.get("requestId"), "action":action}
            if action == "create":
                command["scope_kind"] = "main_task"
                workspace = (getattr(self, "turn", None) or {}).get("workspace")
                if workspace:
                    command["workspace"] = workspace
            return self.service.schedule_command(command, token=self.service_token)
        if kind == "workspace_view_request":
            return self._workspace_view(event.get("module"))
        if kind == "task_cache_request":
            if role != "char-executor" and action != "read":
                raise CommandError("role_forbidden", "只有 Executor 可以写入任务缓存")
            return self._cache_request(event)
        if kind == "retriever_operation_request":
            from information_sources.operations import role_request
            return role_request(self.home, role, event, task=getattr(self, "turn", None))
        if kind not in LIBRARY_READS:
            raise CommandError("unknown_tool", "未知业务工具")
        if action not in LIBRARY_READS[kind] and role != "char-executor":
            raise CommandError("role_forbidden", "只有 Executor 可提交知识库或资料库变更")
        progress = kind == "tracking_request" and event.get("entity") == "progress"
        if (turn and kind in ("term_request", "question_request", "tracking_request")
                and action not in LIBRARY_READS[kind] and (strict or not progress)):
            raise CommandError("review_required", "Report the proposed Knowledge change to Main for reviewed proposal and approval")
        if strict and action not in LIBRARY_READS[kind]:
            from hostrun.desktop_services.strict_output import StrictOutput
            from hostrun.desktop_services.term_review import ReviewRequired
            try:
                StrictOutput(self, turn).review_text(json.dumps(event, ensure_ascii=False), kind="plan")
            except ReviewRequired as error:
                raise CommandError("review_returned", str(error)) from error
        return self._term_request(event)

    def _workspace_view(self, module):
        if module == "sources":
            from information_sources.registry import list_sources
            return [{key:row[key] for key in ("id","name","enabled","description")}
                    for row in list_sources(self.home)]
        if module == "schedules":
            from automation.agent_scheduling import list_schedules
            return list_schedules(self.service, token=self.service_token)
        if module == "board":
            from library.pedia.knowledge_cards import KnowledgeCardService
            from hostrun.domain_operations import KnowledgeOperations
            token = self.service_token
            return KnowledgeOperations(KnowledgeCardService(self.home, token=token, locations=self.library_locations), token=token, locations=self.library_locations).bulletin_links(token=token)
        from hostrun.agent_service import CommandError
        raise CommandError("unknown_module", "未知业务模块")

    def _cache_request(self, event):
        from hostrun.agent_service import CommandError
        from cache.task_cache import TaskCache, artifact_page
        cache = TaskCache(self.home, task=getattr(self, "turn", None))
        action = event.get("action")
        if action == "clear":
            return cache.clear(operation_id=event.get("requestId"))
        if action == "write" and isinstance(event.get("text"), str):
            return cache.put(event["text"].encode("utf-8"), event.get("mediaType"),
                             operation_id=event.get("requestId"), file_backed=True)
        if action == "read":
            data, media = cache.read(event.get("cacheRef"))
            offset = event.get("offset", 0)
            return artifact_page(data, media, offset)
        raise CommandError("invalid_cache_artifact", "缓存操作或字段无效")

    def _role_result(self, role, event, *, context=None):
        from hostrun.agent_service import CommandError
        try:
            if context is not None:
                if (role == "char-executor" and event.get("type") in ("term_request", "question_request")
                        and event.get("action") in ("list", "view")):
                    return self._role_request(role, event)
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

    def active_pedias(self):
        locations = self.library_locations
        workspace = (getattr(self, "turn", None) or {}).get("workspace")
        if workspace and hasattr(locations, "active_pedias"):
            return locations.active_pedias(workspace)
        return None

    @staticmethod
    def pedia_status(pedias, *, changed=False):
        if pedias is None:
            return ""
        scope = "、".join(item["name"] for item in pedias) or "没有已激活百科可供核对"
        return ("工作区已激活百科发生变更：" if changed else "工作区已激活百科：") + scope + "。"

    def notify_pedia_scope(self, workspace, before):
        turn = getattr(self, "turn", None) or {}
        if turn.get("workspace") != workspace or not getattr(self, "busy", True):
            return
        pedias = self.active_pedias()
        if pedias is None or {item["identity"] for item in pedias} == {item["identity"] for item in before}:
            return
        message = self.pedia_status(pedias, changed=True)
        self.events.put(("notice", message))
        if getattr(self, "_maintenance_turn", None):
            return
        with self._reply_lock:
            process = getattr(self, "process", None)
            if process is not None and process.poll() is None:
                try:
                    process.stdin.write(json.dumps({"type": "pedia_scope", "message": message}) + "\n")
                    process.stdin.flush()
                except (BrokenPipeError, OSError, ValueError):
                    pass

    def _scoped_pedia_read(self, event, pedias):
        from hostrun.agent_service import CommandError

        results = []
        listing = event["action"] == "list"
        progress = listing and event["type"] == "tracking_request" and event.get("entity") == "progress"
        for pedia in pedias:
            with self.library_locations.read_pedia(pedia["identity"]):
                try:
                    result = self._term_request(event, scoped=False)
                except CommandError as error:
                    if (not listing or progress) and error.code == "not_found":
                        continue
                    raise
                if not listing:
                    return {**result, "pedia_identity": pedia["identity"]}
                results.extend({**item, "pedia_identity": pedia["identity"]} for item in result)
                if progress:
                    return results
        if listing and not progress:
            return results
        raise CommandError("not_found", "已激活百科中没有这个条目")

    def _term_request(self, event, *, scoped=True):
        from hostrun.agent_service import CommandError
        from library.pedia.knowledge_cards import KnowledgeCardService
        from hostrun.domain_operations import ArchiveOperations, KnowledgeOperations, MaintenanceOperations
        if (scoped and event["type"] in ("term_request", "question_request", "tracking_request")
                and event.get("action") in ("list", "view")):
            pedias = self.active_pedias()
            if pedias is not None:
                return self._scoped_pedia_read(event, pedias)
        token = self.service_token
        domain, handler = {
            "report_request": (ArchiveOperations, self._report_request),
            "source_request": (ArchiveOperations, self._source_request),
            "tracking_request": (KnowledgeOperations, self._tracking_request),
            "question_request": (KnowledgeOperations, self._question_request),
            "test_cleanup_request": (MaintenanceOperations, self._test_cleanup_request),
        }.get(event["type"], (KnowledgeOperations, None))
        cards = KnowledgeCardService(self.home, token=token, locations=self.library_locations)
        operations = domain(cards, token=token, locations=self.library_locations)
        operation = event.get("action")
        if handler:
            return handler(operations, operation, event, token=token)
        if operation == "list":
            return operations.list(token=token)
        if operation == "view":
            return operations.view(event.get("termId"), token=token)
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
            card = operations.request_batch(request_id, commands, token=token, origin=origin)
        elif operation in ("create", "update"):
            command = {**self._development_fields(event, operation, payload),
                       "operation_id": request_id, "schema_version": 1}
            card = operations.request(operation, command, token=token, origin=origin)
        else:
            raise CommandError("invalid_command", "不支持的术语操作")
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    def _report_request(self, operations, operation, event, *, token):
        from hostrun.agent_service import CommandError

        origin = "agent:" + self.task_id
        if operation == "list":
            return operations.list_reports(token=token)
        if operation == "view":
            return operations.view_report(event.get("reportId"), token=token)
        if operation == "open":
            return operations.open_report(event.get("reportId"), token=token)
        if operation == "stage":
            return operations.stage_report(event.get("html"), token=token, origin=origin)
        fields = event.get("fields")
        request_id = event.get("requestId")
        if not isinstance(fields, dict) or not isinstance(request_id, str) or not 1 <= len(request_id) <= 256:
            raise CommandError("invalid_report", "需要有效的报道请求")
        command = {**fields, "operation_id": request_id}
        turn = getattr(self, "turn", None) or {}
        if turn.get("precision") == "strict" and operation in ("create", "replace", "publish_reviewed"):
            from hostrun.desktop_services.strict_delivery import StrictDelivery
            from hostrun.desktop_services.term_review import ReviewRequired
            try:
                if operation == "publish_reviewed":
                    StrictDelivery(self, turn).require_archive_review(review_id=fields.get("review_id"))
                else:
                    StrictDelivery(self, turn).require_archive_review(digest=fields.get("draft_id"))
            except ReviewRequired as error:
                raise CommandError("review_required", str(error)) from error
        if operation == "publish_reviewed":
            from hostrun.report_review import receipt
            from cache.task_cache import TaskCache
            if set(fields) - {"review_id", "title", "summary", "covered_docs"}:
                raise CommandError("invalid_report", "Unsupported reviewed publication fields")
            reviewed = receipt(self.home, fields.get("review_id"))
            command.update(review_id=reviewed["review_id"], draft_id=reviewed["sha256"])
            command.setdefault("covered_docs", [ref["material_ref"] for ref in reviewed["coverage"]])
            try:
                # The durable request may already have completed before the child received its reply.
                card = operations.request_report("create", command, token=token, origin=origin)
            except CommandError as error:
                if error.code != "report_unavailable":
                    raise
                data, _ = TaskCache(self.home, task=getattr(self, "turn", None)).read(reviewed["draft_ref"])
                operations.stage_report(data.decode("utf-8"), token=token, origin=origin)
                card = operations.request_report("create", command, token=token, origin=origin)
            self.events.put(("term_confirmation_changed", self.task_id))
            return card
        if "precision_turn_id" in fields:
            raise CommandError("invalid_report", "任务精准度由运行时绑定。")
        if operation in ("create", "replace") and turn.get("precision") in ("casual", "serious"):
            command["precision_turn_id"] = turn["turn_id"]
        if operation == "assess":
            command["report_id"] = event.get("reportId")
        card = operations.request_report(operation, command, token=token, origin=origin)
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    def _source_request(self, operations, operation, event, *, token):
        from hostrun.agent_service import CommandError

        source_id = event.get("sourceId")
        if operation == "list":
            return operations.list_sources(token=token)
        if operation == "view":
            return operations.view_source(source_id, token=token)
        if operation == "open":
            package = operations.open_source(source_id, token=token, task_id=self.task_id)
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
            return operations.download_source(fields["url"], token=token)
        request_id = event.get("requestId")
        if not isinstance(fields, dict) or not isinstance(request_id, str) or not 1 <= len(request_id) <= 256:
            raise CommandError("invalid_command", "需要有效的资料库来源变更")
        command = {**self._development_fields(event, operation, fields), "operation_id": request_id}
        if operation == "create":
            from cache.task_cache import TaskCache
            path = command.pop("file_path", None)
            card = operations.request_document_file(path, command, token=token,
                                                   origin="agent:" + self.task_id, shared_cache=TaskCache(self.home, task=getattr(self, "turn", None)))
        elif operation in ("restore", "update", "delete"):
            if source_id:
                command["source_id"] = source_id
            card = operations.request_source(operation, command, token=token, origin="agent:" + self.task_id)
        else:
            raise CommandError("invalid_command", "未知的文档变更操作")
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    def _tracking_request(self, operations, operation, event, *, token):
        from hostrun.agent_service import CommandError

        entity = event.get("entity")
        if entity not in ("frontier", "progress"):
            raise CommandError("invalid_command", "请选择前沿或进展")
        frontier_id = event.get("frontierId")
        if operation == "list":
            return (operations.list_frontiers(token=token) if entity == "frontier"
                    else operations.list_progress(frontier_id, token=token))
        if operation == "view" and entity == "frontier":
            return operations.view_frontier(frontier_id, token=token)
        fields, request_id = event.get("fields"), event.get("requestId")
        if not isinstance(fields, dict) or not isinstance(request_id, str) or not 1 <= len(request_id) <= 256:
            raise CommandError("invalid_command", "需要有效的前沿或进展变更")
        command = {**self._development_fields(event, operation, fields),
                   "operation_id": request_id, "schema_version": 1}
        if frontier_id is not None:
            command["frontier_id"] = frontier_id
        submit = operations.request_frontier if entity == "frontier" else operations.request_progress
        card = submit(operation, command, token=token, origin="agent:" + self.task_id)
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    @staticmethod
    def _development_fields(event, action, fields):
        if action == "create" and event.get("testData") is True:
            return {**fields, "test_data": True}
        return fields

    def _question_request(self, operations, operation, event, *, token):
        from hostrun.agent_service import CommandError

        question_id = event.get("questionId")
        if operation == "list":
            return operations.list_questions(token=token)
        if operation == "view":
            return operations.view_question(question_id, token=token)
        fields, request_id = event.get("fields"), event.get("requestId")
        if not isinstance(fields, dict) or not isinstance(request_id, str) or not 1 <= len(request_id) <= 256:
            raise CommandError("invalid_command", "需要有效的百科问题变更")
        command = {**self._development_fields(event, operation, fields),
                   "operation_id": request_id, "schema_version": 1}
        if question_id is not None:
            command["question_id"] = question_id
        card = operations.request_question(operation, command, token=token, origin="agent:" + self.task_id)
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    def _test_cleanup_request(self, operations, operation, event, *, token):
        from hostrun.agent_service import CommandError

        selection = event.get("selection")
        if operation == "preview":
            return operations.preview_test_cleanup(token=token, selection=selection)
        request_id = event.get("requestId")
        if operation != "request" or not isinstance(request_id, str) or not 1 <= len(request_id) <= 256:
            raise CommandError("invalid_command", "需要有效的测试内容清理请求")
        card = operations.request_test_cleanup(request_id, token=token, origin="agent:" + self.task_id,
                                             selection=selection)
        self.events.put(("term_confirmation_changed", self.task_id))
        return card

    def run_agent(self, task, session_id=None, history=None, *, compact=False):
        completed_text = None
        failure = None
        turn = getattr(self, 'turn', None)
        self._children_cancelled.clear()
        pool = ThreadPoolExecutor(max_workers=32)
        committed = False
        compacted = False
        self._maintenance_turn = None
        self._maintenance_attempt = str(uuid.uuid4())
        try:
            prompt_file = _stage_prompt(self.home, task) if turn and len(task) > 4000 else None
            argv = embedded_agent.argv(self.home, '会话' if prompt_file else task, kind='agent', code=Path(self.resolved['code']), session_id=session_id)
            turn = getattr(self, 'turn', None)
            if compact:
                argv.append('--compact')
            if prompt_file:
                argv.extend(['--prompt-file',str(prompt_file)])
            service = getattr(self, 'service', None)
            resolve_turn_home = getattr(service, 'turn_home', None)
            state_home = self.home
            if turn and resolve_turn_home:
                state_home = resolve_turn_home(turn['turn_id'], token=self.service_token)
            elif compact and getattr(service, 'locate', None):
                state_home = service.locate('task', self.task_id, token=self.service_token).home
            if turn and turn.get('attachments'):
                argv.extend(['--attachments-file', str(state_home / 'agent' / 'attachments' / (turn['attachments'] + '.json'))])
            if turn:
                argv.extend(['--turn-id', turn['turn_id']])
                self._attempt(turn)
            if session_id is not None and history:
                argv.append('--history-stdin')
            env = _agent_environment(self.home)
            env['HORIZON_SESSION_HOME'] = str(state_home)
            env.pop('HORIZON_TERM_CHECKPOINT', None)
            if turn:
                env['HORIZON_TASK_PRECISION'] = turn.get('precision', 'serious')
                from hostrun.desktop_services.knowledge_maintenance import maintenance_context, selected_maintenance_command
                from hostrun.skill_registry import SkillRegistry

                read_task = getattr(getattr(self, 'service', None), 'read_task', None)
                task_id = getattr(self, 'task_id', None)
                conversation = read_task(task_id, token=self.service_token) if callable(read_task) and task_id else None
                maintenance = maintenance_context(conversation) if turn.get('turn_id') and conversation else None
                if maintenance:
                    env['HORIZON_KNOWLEDGE_MAINTENANCE'] = '1'
                    self._maintenance_turn = turn['turn_id']
                    if (maintenance.get('initialization_authorized') and not maintenance.get('cancelled')
                            and maintenance.get('command') in ('init-term', 'init-terms')):
                        applied = sum(len(r['applied_knowledge_changes'])
                                      for r in conversation.get('automatic_knowledge_rounds', {}).values()
                                      if r.get('origin') == maintenance['origin'])
                        env['HORIZON_TERM_CHECKPOINT'] = json.dumps({
                            'turn_id':turn['turn_id'], 'owner':maintenance['owner'], 'directory':maintenance['directory'],
                            'formal':maintenance['formal'], 'committed_count':applied}, ensure_ascii=False)
                else:
                    env.pop('HORIZON_KNOWLEDGE_MAINTENANCE', None)
                if not compact:
                    registry = SkillRegistry(self.home, Path(self.resolved['code']))
                    try:
                        chosen = registry.maintenance_paths(selected_maintenance_command(conversation, maintenance)) \
                            if maintenance else registry.invocations(turn.get('text', task))
                    except ValueError as error:
                        failure = {'category': 'configuration', 'retryable': True,
                                   'attempts': 0, 'message': str(error)}
                        self.events.put(('notice', str(error)))
                        raise
                    for skill in chosen:
                        argv.extend(['--skill-file', str(skill)])
                if turn.get('precision') == 'strict' and not self._maintenance_turn:
                    from hostrun.desktop_services.strict_delivery import StrictDelivery
                    delivery = StrictDelivery(self, turn)
                    declined = delivery.declined_candidates()
                    if declined:
                        env['HORIZON_DECLINED_UPDATES'] = json.dumps(declined, ensure_ascii=False)
                    refreshed = [delivery.review(child_id) for child_id in delivery.refreshed_candidates()]
                    differences = [{'writer_child_id': receipt['writer_child_id']} for receipt in refreshed
                                   if receipt['term_review']['decision'] == 'differences']
                    if differences:
                        env['HORIZON_REFRESHED_REVIEWS'] = json.dumps(differences, ensure_ascii=False)
                from information_sources.registry import list_sources
                env['HORIZON_RETRIEVER_SOURCES'] = json.dumps([
                    {key: card[key] for key in ('id', 'name', 'enabled')}
                    for card in list_sources(self.home)
                ], ensure_ascii=False)
            with self._reply_lock:
                if turn and not self._maintenance_turn:
                    scope = self.pedia_status(self.active_pedias())
                    if scope:
                        env['HORIZON_PEDIA_SCOPE'] = scope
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
                if event.get("type") == "plan_changed":
                    self.events.put(("plan_changed", self.task_id))
                    continue
                self._record_trace(event)
                if event.get('type') in MODULE_TOOL_EVENTS:
                    reply = self._role_result('char-main', event)
                    if event['type'] == 'knowledge_maintenance_request' and reply.get('failure'):
                        detail = reply['failure']
                        message = (f"资料复核{'部分成功' if reply['files'] else '失败'}，"
                                   f"已审 {len(reply['files'])} 份。{detail['reason']}（{detail['call_id']}）")
                        failure = {'category': 'transient' if detail['retryable'] else 'configuration',
                                   'retryable': detail['retryable'], 'attempts': 1, 'message': message}
                        self.record_diagnostic('review_failed', call_id=detail['call_id'],
                                               stage=detail['stage'], retryable=detail['retryable'])
                        raise RuntimeError(message)
                    self._reply(event['requestId'], reply)
                    continue
                if event.get('type') in ('delegate_request','term_review_request'):
                    pool.submit(self._delegate_reply, event)
                    continue
                if event.get('type') in ('retry','error'):
                    self.record_diagnostic(event['type'], **{k:v for k,v in event.items() if k != 'type'})
                if compact and event.get('type') == 'compacted':
                    compacted = True
                if compact and event.get('type') in ('error', 'compacted'):
                    self.events.put(('notice', event.get('message') or '会话上下文已压缩'))
                if event.get('type') == 'error':
                    failure = {key:event.get(key) for key in ('category','retryable','attempts','message')}
                    if failure.get('category') not in ('authentication','configuration','quota','transient','permanent','cancelled'):
                        failure['category'] = 'permanent'
                if event.get('type') == 'final':
                    completed_text = event.get('text', '')
                if turn and turn.get('precision') == 'strict':
                    from hostrun.desktop_services.strict_output import public_trace
                    if event.get('type') in ('tool_call','tool_result'):
                        self.events.put(('agent', public_trace(event)))
                    elif event.get('type') == 'retry':
                        self.events.put(('agent', {key:event[key] for key in ('type','attempt','delayMs') if key in event}))
                else:
                    self.events.put(('agent', event))
            code = self.process.wait()
            if not code and compacted:
                committed = True
            if not code and completed_text is not None and turn:
                if self._maintenance_turn:
                    from hostrun.desktop_services.knowledge_maintenance import maintenance_context
                    task_state = self.service.read_task(self.task_id, token=self.service_token)
                    scope = maintenance_context(task_state) or {}
                    if scope.get('coverage') and scope.get('initialization_authorized'):
                        rounds = [r for r in task_state.get('automatic_knowledge_rounds', {}).values()
                                  if r.get('origin') == scope['origin']]
                        submitted = max((r.get('through_evidence', -1) for r in rounds), default=-1)
                        if scope.get('has_more') or submitted < scope.get('through_evidence', -1):
                            failure = {'category':'transient', 'retryable':True, 'attempts':1,
                                       'message':'术语初始化尚有未完成批次，进度已保存，可继续本轮。'}
                            raise RuntimeError(failure['message'])
                if turn.get('precision') == 'strict' and not self._maintenance_turn:
                    from hostrun.desktop_services.strict_delivery import StrictDelivery
                    delivery = StrictDelivery(self, turn)
                    from hostrun.desktop_services.strict_output import StrictOutput
                    reviewed = getattr(self, '_strict_final_receipt', None) == (turn['turn_id'], completed_text)
                    if completed_text.strip() and not reviewed and not delivery.has_registered_delivery():
                        StrictOutput(self, turn).review_text(completed_text)
                    completed_text = delivery.result(completed_text)
                    self._commit_result(turn, completed_text, pedia_updates=delivery.executed_updates())
                    self.events.put(('agent', {'type': 'final', 'text': completed_text}))
                else:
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
            from hostrun.desktop_services.term_review import ReviewRequired
            if isinstance(exc, ReviewRequired):
                failure = {'category':'transient', 'retryable':True, 'attempts':1, 'message':str(exc)}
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
                    self.events.put(('done', {'durable': True} if turn or compact else None))

    def _record_trace(self, event, parent=None):
        turn = getattr(self, 'turn', None)
        if turn and event.get('type') in ('model_start', 'model_end', 'tool_call', 'tool_result'):
            if turn.get('precision') == 'strict':
                from hostrun.desktop_services.strict_output import public_trace
                event = public_trace(event)
            record = self.service.append_trace(turn['turn_id'], event, parent=parent, token=self.service_token)
            self.events.put(('trace', {**record, 'task_id':turn.get('task_id')}))

    def _attempt(self, turn):
        self.current_snapshots = self.version_provider()
        self.service.attempt_turn({
            'schema_version': 1, 'operation_id': str(uuid.uuid4()), 'turn_id': turn['turn_id'],
            'snapshots': self.current_snapshots,
        }, token=self.service_token)

    def _commit_result(self, turn, result, *, pedia_updates=None):
        if getattr(self, '_maintenance_turn', None) == turn['turn_id']:
            from hostrun.desktop_services.knowledge_maintenance import maintenance_context
            task = self.service.read_task(self.task_id, token=self.service_token)
            scope = maintenance_context(task) or {}
            if scope.get('initialization_authorized'):
                count = sum(len(record['applied_knowledge_changes'])
                            for record in task.get('automatic_knowledge_rounds', {}).values()
                            if record.get('origin') == scope['origin'])
                result += f'\n\n实际写入 {count} 项。[查看本会话知识库变更](#horizon-knowledge-history)'
        self.service.commit_turn({
            'schema_version': 1, 'operation_id': str(uuid.uuid5(uuid.UUID(self.task_id), turn['turn_id'] + ':complete')),
            'turn_id': turn['turn_id'], 'expected_version': turn['version'],
            'status': 'completed', 'result': result, 'error': '',
            **({'pedia_updates': pedia_updates} if pedia_updates else {}),
        }, token=self.service_token)

    def delegate(self, event):
        if self._children_cancelled.is_set():
            raise RuntimeError("Child cancelled before execution")
        return self._delegate(event)

    def _delegate(self, event, *, research_sources=None):
        request_id = str(event.get('requestId', ''))
        if not request_id or len(request_id) > 256:
            raise ValueError('Invalid delegation request')
        from hostrun.role_communication import assignment, bind_context, contract
        if event.get('role') not in contract()['roles'] or event['role'] == 'char-main':
            raise ValueError('Unsupported child role')
        precision = (getattr(self, 'turn', None) or {}).get('precision')
        if event['role'] == 'char-reviewer' and precision:
            raise ValueError('Reviewer requires a registered Strict delivery receipt')
        identity = [self.input_version, request_id]
        basis = assignment(event.get('input', '')).get('auditBasis')
        if basis:
            identity.append(basis)
        operation = str(uuid.uuid5(uuid.UUID(self.task_id), json.dumps(identity)))
        children = {item.get('start_operation_id'):item
                    for item in self.service.list_children(self.task_id, token=self.service_token)}
        existing = children.get(operation)
        # A resumed Pi call repeats its request ID. Keep failed receipts and start a
        # new Writer attempt for a pending runtime review, reusing any successful retry.
        while (existing and existing['role'] == 'char-executor' and existing['status'] == 'failed'
               and (existing.get('failure') or {}).get('review_required')):
            if existing['input_text'] != event.get('input') or event.get('role') != 'char-executor':
                raise ValueError('Delegation identity conflicts with committed input')
            operation = str(uuid.uuid5(uuid.UUID(operation), 'review-retry'))
            existing = children.get(operation)
        if existing:
            if existing['role'] != event.get('role') or existing['input_text'] != event.get('input'):
                raise ValueError('Delegation identity conflicts with committed input')
            if existing['status'] != 'running':
                self.record_diagnostic('child_reused', child_id=existing['child_id'], status=existing['status'])
                return existing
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
        child_process = None
        instances = None
        candidate = None
        task_acceptance = None
        context_percent = None
        replies = None
        from hostrun.desktop_services.term_review import ReviewRequired
        try:
            if self.cancelled.is_set() or self._children_cancelled.is_set():
                raise RuntimeError('Task cancelled')
            envelope = assignment(child['input_text'])
            bound_context = bind_context(self.home, self.service_token, child['role'], envelope, child=child, task=getattr(self, "turn", None),
                                         library_locations=self.library_locations)
            auditing = bool(envelope.get('verifies'))
            acceptance = envelope.get('taskAcceptance') or {}
            acceptance_only = acceptance.get('mode') == 'independent'
            verified_sources = {}
            pedia_read = False
            if precision == 'strict' and envelope.get('finalWork'):
                from hostrun.desktop_services.strict_delivery import StrictDelivery
                StrictDelivery(self, self.turn).wait_for_pedia_edits()
            if precision == 'strict' and (auditing or envelope.get('supersedes')):
                from hostrun.desktop_services.strict_delivery import StrictDelivery
                delivery = StrictDelivery(self, self.turn)
                if auditing:
                    envelope['strictAudit'], _ = delivery.audit_context(envelope['verifies'])
                else:
                    envelope['strictRebuild'] = delivery.rebuild_context(envelope['supersedes'])
            task = json.dumps(envelope, ensure_ascii=False)
            prompt_file = _stage_prompt(self.home, task) if len(task) > 4000 else None
            argv = embedded_agent.argv(self.home, '指派' if prompt_file else task, kind='agent',
                code=Path(self.resolved['code']), session_id=child['session_id'])
            if prompt_file:
                argv.extend(['--prompt-file', str(prompt_file)])
            argv.extend(['--child-role', child['role']])
            env = _agent_environment(self.home)
            if precision:
                env['HORIZON_TASK_PRECISION'] = precision
                scope = self.pedia_status(self.active_pedias())
                if scope:
                    env['HORIZON_PEDIA_SCOPE'] = scope
            child_process = subprocess.Popen(argv, cwd=self.resolved['code'],
                env=env, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            with self._child_lock:
                self._children.add(child_process)
            self.record_diagnostic('child_started', child_id=child['child_id'], session_id=child['session_id'],
                                   pid=getattr(child_process, 'pid', None), parent_pid=os.getpid())
            threading.Thread(target=lambda p=child_process: p.stderr.read(), daemon=True).start()
            if self.cancelled.is_set() or self._children_cancelled.is_set():
                child_process.terminate()
            # Read stdout while the child consumes large or parallel tool replies.
            # Otherwise a full pipe in each direction can leave both owners blocked.
            replies = ThreadPoolExecutor(max_workers=1)
            def write_reply(payload):
                child_process.stdin.write(payload)
                child_process.stdin.flush()
            for line in child_process.stdout:
                try: item = json.loads(line)
                except ValueError: continue
                trace = item
                if precision == 'strict' and item.get('type') == 'model_end' and child['role'] == 'char-executor':
                    trace = {**item, 'output': ''}
                self._record_trace(trace, event.get('toolCallId') or child['child_id'])
                if item.get('type') in MODULE_TOOL_EVENTS:
                    research_read = ((item['type'] == 'retriever_operation_request' and item.get('action') in ('list', 'search')) or
                                     (item['type'] == 'task_cache_request' and item.get('action') == 'read' and
                                      item.get('cacheRef') in (research_sources or {})))
                    audit_read = (research_read or item['type'] in pdf_tools.EVENTS or item.get('action') in LIBRARY_READS.get(item['type'], ())
                                  or (item['type'] == 'task_cache_request' and item.get('action') == 'read'))
                    if acceptance_only and not audit_read:
                        reply = {'status':'returned', 'error_code':'role_forbidden',
                                 'message':'Independent task acceptance may only inspect evidence.'}
                    elif auditing and not audit_read:
                        reply = {'status': 'returned', 'error_code': 'role_forbidden', 'message': '差异核查为只读任务。'}
                    elif research_sources is not None and not research_read:
                        reply = {'status':'returned', 'error_code':'role_forbidden',
                                 'message':'临时释义仅可检索公开来源并读取本次获取的原件'}
                    else:
                        reply = self._role_result(child['role'], item, context=bound_context)
                    if research_sources is not None and item['type'] == 'retriever_operation_request':
                        for outcome in reply.get('outcomes', []):
                            if outcome.get('url') and outcome.get('excerpt'):
                                research_sources[outcome['url']] = outcome['excerpt']
                            if outcome.get('status') == 'downloaded':
                                research_sources[outcome['cache_ref']] = outcome['url']
                    pedia_read |= _observed_pedia_read(item, reply)
                    if auditing:
                        if item['type'] == 'retriever_operation_request':
                            for outcome in reply.get('outcomes', ()):
                                if outcome.get('cache_ref') and outcome.get('url'):
                                    verified_sources[outcome['cache_ref']] = outcome['url']
                        elif audit_read and item.get('action') in ('open', 'view') and not reply.get('error_code'):
                            from cache.task_cache import TaskCache
                            evidence = TaskCache(self.home, task=self.turn).put(
                                json.dumps(reply, ensure_ascii=False).encode('utf-8'), 'application/json',
                                operation_id=child['child_id'] + ':' + item['requestId'] + ':audit-evidence')
                            cache_ref = evidence['cache_ref']
                            verified_sources[cache_ref] = None
                            reply = {**reply, 'audit_evidence_ref': cache_ref}
                    replies.submit(write_reply, json.dumps({'requestId':item['requestId'], 'result':reply}) + '\n')
                    continue
                if item.get('type') in ('retry', 'error'):
                    self.record_diagnostic(item['type'], child_id=child['child_id'],
                                           **{k:v for k,v in item.items() if k != 'type'})
                if item.get('type') == 'error':
                    child_failure = {key:item.get(key) for key in ('category','retryable','attempts','message')}
                if item.get('type') == 'final':
                    candidate = item.get('candidate')
                    if acceptance and child['role'] == 'char-executor':
                        value = item.get('task_acceptance')
                        if (isinstance(value, dict) and value.get('status') in ('completed','failed')
                                and isinstance(value.get('evidence'), str) and 0 < len(value['evidence'].strip()) <= 4000):
                            task_acceptance = {'status':value['status'], 'evidence':value['evidence'].strip()}
                        value = item.get('context_percent')
                        if type(value) in (int, float) and 0 <= value <= 100:
                            context_percent = value
                    output = str(item.get('text', ''))
                    if len(output) > 100000 and child['role'] == 'char-executor' and (candidate or envelope.get('finalWork')):
                        raise ReviewRequired('最终作品超过回执长度，请通过完整稿件缓存引用重新提交')
                    output = output[:100000]
                    if auditing:
                        try:
                            checks = json.loads(output)['checks']
                            for check in checks:
                                if check.get('hard_error') is not True:
                                    continue
                                evidence = check['evidence']
                                ref = evidence['cache_ref']
                                if ref not in verified_sources or (evidence['kind'] == 'original'
                                        and verified_sources[ref] != evidence.get('source')):
                                    raise ReviewRequired('硬错误依据必须来自本次核查读取的可核验原件。')
                        except (KeyError, TypeError, AttributeError, json.JSONDecodeError) as exc:
                            raise ReviewRequired('核查报告的证据格式无效。') from exc
                    instances = item.get('instances')
                if item.get('type') == 'tool_result':
                    self.events.put(('agent', {'type': 'tool_result', 'name': child['role'] + ': ' + str(item.get('name')), 'isError': item.get('isError', False)}))
            exit_code = child_process.wait()
            if exit_code or self.cancelled.is_set() or self._children_cancelled.is_set() or not (output.strip() or instances):
                raise RuntimeError('Child failed or cancelled')
            if acceptance_only and (candidate is not False or instances):
                raise ValueError('Independent acceptance cannot submit a delivery')
            article = any(item['type'] == 'article-draft' for item in instances or ())
            final_work = candidate is True or (candidate is None and (article or envelope.get('finalWork')))
            if precision in ('serious', 'strict') and final_work and not pedia_read and self.active_pedias() != []:
                raise ReviewRequired('Executor 必须先检索并读取相关百科。若无匹配项，请报告检索情况。')
            if precision == 'strict' and final_work:
                from hostrun.desktop_services.strict_delivery import StrictDelivery
                StrictDelivery(self, self.turn).wait_for_pedia_edits()
            if bound_context is not None:
                from hostrun.role_communication import validate_delivery
                validate_delivery("char-main", instances)
                bound_context.validate(instances)
            status = 'succeeded'
        except ReviewRequired as exc:
            error = str(exc)
            output, instances = '', None
            child_failure = {'category':'transient','retryable':True,'attempts':1,'message':error,'review_required':True}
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
            if replies is not None:
                replies.shutdown(wait=True, cancel_futures=True)
        acceptance_fields = {}
        if status == 'succeeded' and task_acceptance is not None:
            acceptance_fields['task_acceptance'] = task_acceptance
        if status == 'succeeded' and context_percent is not None:
            acceptance_fields['context_percent'] = context_percent
        completed = self.service.finish_child({'schema_version': 1,
            'operation_id': str(uuid.uuid5(uuid.UUID(operation), 'finish:'+str(child['version']))),
            'child_id': child['child_id'], 'expected_version': child['version'], 'status': status, 'result': output, **({'instances': instances} if instances is not None else {}), 'error': error, 'failure': child_failure, **acceptance_fields, **({'candidate': candidate} if status == 'succeeded' and type(candidate) is bool else {})}, token=self.service_token)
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
