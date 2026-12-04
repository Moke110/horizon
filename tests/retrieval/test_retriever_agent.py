import json
from pathlib import Path
import queue
import shutil
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hostrun import embedded_agent
from automation.agent_scheduling import command
from hostrun.agent_service import AgentService
from hostrun.desktop_worker import DesktopWorker
from automation.schedule_runtime import ScheduleRuntime


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(not shutil.which("node") or not (ROOT / "src/agent/pi/dist/main.js").exists(), reason="build Pi first")
@pytest.mark.parametrize("entry,choice", [
    ("manual", "default"), ("schedule", "default"),
    ("manual", "explicit"), ("schedule", "explicit"), ("manual", "empty"),
    ("manual", "recover"), ("manual", "removed"),
])
def test_retriever_search_uses_selected_sources_and_keeps_provider_failures_local(tmp_path, monkeypatch, entry, choice):
    from information_sources import operations, registry

    catalog = [
        {"id": "alpha", "name": "Alpha", "enabled": choice != "empty"},
        {"id": "beta", "name": "Beta", "enabled": choice != "empty"},
        {"id": "gamma", "name": "Gamma", "enabled": choice in ("explicit", "removed")},
    ]
    monkeypatch.setattr(registry, "list_sources", lambda home: catalog)
    monkeypatch.setattr(operations, "list_sources", lambda home: catalog)
    source_calls = []

    def search_source(home, source, query):
        source_calls.append((source, query))
        if source == "alpha":
            raise RuntimeError("synthetic-source-secret")
        return {"results": [{"title": "graph spectra", "url": "https://example.com/result"}]}

    monkeypatch.setattr(operations, "search_source", search_source)
    monkeypatch.setattr(operations, "fetch_original", lambda url: (b"%PDF-test", "application/pdf"))
    exchanges = []
    expected = {"default": [("alpha", "graphs"), ("beta", "graphs")],
                "explicit": [("gamma", "graphs")], "empty": [], "recover": [("beta", "graphs")],
                "removed": [("gamma", "graphs")]}[choice]
    report = "Search complete."
    steps = [("retriever_operation", {"action":"list"})]
    if choice in ("recover", "removed"):
        steps.append(None)
    if choice != "empty":
        steps.append(("update_plan", {"action":"create","id":"search","text":"Search graphs","acceptance":"Return search results"}))
        steps.append(("delegate", {"itemId":"search","role":"char-executor", "input":"Search graphs for the selected sources."}))
        if choice == "removed":
            steps.append(("retriever_operation", {"action":"search", "source":"beta","queries":["graphs"]}))
        for source, query in expected:
            steps.append(("retriever_operation", {"action":"search", "source":source,"queries":[query]}))
        steps.append("child_done")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            step = len(exchanges)
            exchanges.append(request)
            if step < len(steps) and steps[step] == "child_done":
                delta, finish = {"role":"assistant","content":json.dumps([False, "Child search complete."])}, "stop"
            elif step < len(steps):
                if steps[step] is None:
                    self.send_response(401)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"error":{"message":"invalid key","type":"authentication"}}')
                    return
                name, arguments = steps[step]
                delta = {"role": "assistant", "tool_calls": [{
                    "index": 0, "id": f"call-{step}", "type": "function",
                    "function": {"name": name, "arguments": json.dumps(arguments)},
                }]}
                finish = "tool_calls"
            else:
                content = report if entry == "manual" else json.dumps({
                    "schema_version": 1, "result": report, "coverage": {
                        "from_at": 100, "until_at": 160, "covered_until": 160, "status": "complete",
                    },
                })
                delta = {"role": "assistant", "content": content}
                finish = "stop"
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for data, reason in [(delta, None), ({}, finish)]:
                chunk = {
                    "id": "test", "object": "chat.completion.chunk", "created": 1,
                    "model": "test-model", "choices": [{"index": 0, "delta": data, "finish_reason": reason}],
                }
                self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
            self.wfile.write(b"data: [DONE]\n\n")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    service = AgentService(tmp_path, token="s")
    embedded_agent.configure(tmp_path, provider="horizon-test", model="test-model",
                             api_key="local-only", base_url=f"http://127.0.0.1:{server.server_port}/v1")
    registry.configure_source(tmp_path, "brave", "synthetic-source-secret")
    resolved = {"code": str(ROOT)}
    runtime = ScheduleRuntime(service, "s", resolved, lambda: {})
    scope = {
        "explicit": "Only use Gamma to search graphs.",
        "removed": "Only use Beta and Gamma to search graphs.",
    }.get(choice, "Search graphs.")
    try:
        if entry == "schedule":
            command(service, {
                "schema_version": 1, "operation_id": "schedule", "title": "Search",
                "scope": scope, "interval_seconds": 60, "start_at": 100, "next_at": 160,
            }, token="s")
            runtime.step(now=160)
            deadline = time.monotonic() + 20
            while runtime.workers and time.monotonic() < deadline:
                time.sleep(.05)
                runtime.step(now=160)
            assert not runtime.workers
        else:
            task = service.create_task({"schema_version": 1, "operation_id": "task", "title": "Search"}, token="s")
            turn = service.begin_turn({
                "schema_version": 1, "operation_id": "turn", "task_id": task["task_id"], "expected_version": 1,
                "text": scope,
            }, token="s")
            worker = DesktopWorker()
            worker.home, worker.resolved = tmp_path, resolved
            worker.events, worker.answers = queue.Queue(), queue.Queue()
            worker.closed, worker.cancelled, worker.process = False, threading.Event(), None
            worker.service, worker.service_token = service, "s"
            worker.task_id, worker.input_version = task["task_id"], turn["input_version"]
            worker.turn, worker.version_provider = turn, lambda: {}
            worker.run_agent(scope, turn["session_id"])
            if choice in ("recover", "removed"):
                failed, = service.list_turns(token="s")
                assert failed["status"] == "recovery_required"
                assert failed["failure"]["category"] == "authentication"
                if choice == "removed":
                    catalog[:] = [source for source in catalog if source["id"] != "beta"]
                worker.turn = service.transition_turn({
                    "schema_version": 1, "operation_id": "resume", "turn_id": failed["turn_id"],
                    "expected_version": failed["version"], "action": "resume",
                }, token="s")
                worker.run_agent(scope, turn["session_id"])
        trace = service.list_trace(service.list_turns(token="s")[0]["task_id"], token="s")
        assert any(record["type"] == "model_end" for record in trace)
        if choice != "empty":
            delegate_ids = {record["toolCallId"] for record in trace
                            if record["type"] == "tool_call" and record["name"] == "delegate"}
            assert any(record["type"] == "tool_result" and record["parent"] in delegate_ids
                       for record in trace)
        assert source_calls == expected
        assert len(exchanges) == len(steps) + 1
        main_tools = {tool["function"]["name"] for tool in exchanges[0]["tools"]}
        assert "delegate" in main_tools and "retriever_operation" not in main_tools
        assert not any(name.endswith("_search") for name in main_tools)
        assert "synthetic-source-secret" not in json.dumps(exchanges)
        secret_files = [file for file in tmp_path.rglob("*")
                        if file.is_file() and b"synthetic-source-secret" in file.read_bytes()]
        assert secret_files == [tmp_path / "agent" / "model.json"]
        if choice != "empty":
            child_request = exchanges[steps.index("child_done")]
            child_tools = {tool["function"]["name"] for tool in child_request["tools"]}
            assert {"retriever_operation", "dictionary", "hpedia_question"} <= child_tools
            assert "delegate" not in child_tools
            assert any("independently search and read relevant encyclopedia entries" in message.get("content", "")
                       for message in child_request["messages"] if message["role"] == "system")
            results = [message["content"] for message in child_request["messages"] if message["role"] == "tool"]
            assert any("downloaded" in value and "cache:" in value for value in results)
            if choice == "default":
                assert any("search_failed" in value for value in results)
            if choice == "removed":
                assert any("disabled_source" in value for value in results)
        turn, = service.list_turns(token="s")
        assert turn["status"] == "completed"
        assert (turn["result"] if entry == "manual" else json.loads(turn["result"])["result"]) == report
        assert [item["enabled"] for item in registry.list_sources(tmp_path)] == (
            [True, True] if choice == "removed" else [choice != "empty", choice != "empty", choice == "explicit"]
        )
    finally:
        runtime.stop()
        server.shutdown()
        server.server_close()
        thread.join()
