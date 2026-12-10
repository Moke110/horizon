"""Exercise the real Pi SDK against a local OpenAI-compatible server."""
import json
import shutil
import subprocess
import threading
import random
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from hostrun import embedded_agent

ROOT = Path(__file__).resolve().parents[2]


def local_model_server(handler):
    """Use dynamic high ports: Windows bind(0) can choose Fetch-blocked 10080."""
    failure = None
    for port in random.sample(range(49152, 65536), 64):
        try:
            return ThreadingHTTPServer(('127.0.0.1', port), handler)
        except OSError as error:
            failure = error
    raise RuntimeError('No available high port for local model fixture') from failure


@pytest.mark.skipif(not shutil.which('node'), reason='requires Node Fetch')
def test_local_model_fixture_port_is_accepted_by_node_fetch():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            self.send_response(200);self.end_headers();self.wfile.write(b'local fixture')
    server=local_model_server(Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        assert 49152 <= server.server_port <= 65535
        result=subprocess.run(['node','--input-type=module','-e',f"const r=await fetch('http://127.0.0.1:{server.server_port}'); console.log(await r.text());"],capture_output=True,text=True,timeout=10)
        assert result.returncode==0,result.stderr
        assert result.stdout.strip()=='local fixture'
    finally:
        server.shutdown();server.server_close();thread.join()


def test_model_config_is_not_in_public_facts_or_argv(tmp_path):
    embedded_agent.configure(tmp_path, provider="deepseek", model="deepseek-chat", api_key="private-test-key")
    facts = embedded_agent.runtime(tmp_path, code=ROOT)
    assert facts["configured"]
    assert "private-test-key" not in json.dumps(facts)
    if facts["ok"]:
        assert "private-test-key" not in " ".join(embedded_agent.argv(tmp_path, "hello", kind="agent", code=ROOT))


def test_explicit_model_configuration_recovers_an_unreadable_legacy_file(tmp_path):
    path = embedded_agent.config_path(tmp_path)
    path.parent.mkdir()
    path.write_text('{"incomplete":', encoding="utf-8")

    result = embedded_agent.configure(tmp_path, provider="deepseek", model="deepseek-chat", api_key="new-test-key")

    assert result["configured"]
    assert embedded_agent.load_model_config(tmp_path)["model"] == "deepseek-chat"


@pytest.mark.skipif(not shutil.which("node") or not (ROOT / "src/agent/pi/dist/main.js").exists(), reason="build the Pi agent first")
@pytest.mark.parametrize("kind", ["intent_judgement", "kb_read", "push", "push_tool", "push_private", "push_database", "push_snapshot", "push_hardlink", "read_skill", "read_contract", "read_source", "with_image"])
def test_real_pi_stream_and_tool_policy(tmp_path, kind):
    requests = []
    database = tmp_path / "horizon.sqlite3"
    database.write_text("preserved database")
    if kind == "push_hardlink":
        (tmp_path / "alias.json").hardlink_to(database)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            chunks = [({"role": "assistant", "content": "Horizon ready"}, None), ({}, "stop")]
            if kind in {"push_tool", "push_private", "push_database", "push_snapshot", "push_hardlink"} and len(requests) == 1:
                target = tmp_path / ("agent/model.json" if kind == "push_private" else "outbox/result.json")
                if kind == "push_database": target = database
                if kind == "push_snapshot": target = tmp_path / "snapshots/state.json"
                if kind == "push_hardlink": target = tmp_path / "alias.json"
                chunks = [({"role": "assistant", "tool_calls": [{"index": 0, "id": "call_test", "type": "function",
                    "function": {"name": "write_file", "arguments": json.dumps({"path": str(target), "content": '{"ok":true}'})}}]}, None), ({}, "tool_calls")]
            if kind.startswith("read_") and len(requests) == 1:
                target = {
                    "read_skill": "src/agent/skills/horizon-run/SKILL.md",
                    "read_contract": "contracts/embedded-agent.md",
                    "read_source": "src/agent/pi/src/main.ts",
                }[kind]
                chunks = [({"role": "assistant", "tool_calls": [{"index": 0, "id": "call_read",
                    "type": "function", "function": {"name": "read_file",
                    "arguments": json.dumps({"path": target})}}]}, None), ({}, "tool_calls")]
            if kind == "push_tool" and len(requests) == 1:
                chunks.insert(0, ({"role":"assistant","content":"Checking the file first."}, None))
            for delta, finish in chunks:
                event = {"id": "test", "object": "chat.completion.chunk", "created": 1, "model": "test-model",
                         "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
                self.wfile.write(("data: " + json.dumps(event) + "\n\n").encode())
            self.wfile.write(b"data: [DONE]\n\n")

    server = local_model_server(Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        embedded_agent.configure(tmp_path, provider="horizon-test", model="test-model", api_key="private-test-key",
                                 base_url=f"http://127.0.0.1:{server.server_port}/v1")
        import os, sys
        args = embedded_agent.argv(tmp_path, "Say ready", kind=kind, code=ROOT)
        if kind == "with_image":
            embedded_agent.configure(tmp_path, provider="openai", model="gpt-4o", api_key="private-test-key",
                                     base_url=f"http://127.0.0.1:{server.server_port}/v1")
            manifest = tmp_path / "attachments.json"
            manifest.write_text(json.dumps([{"name":"original.png","mime":"image/png","data":"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jI8sAAAAASUVORK5CYII="},
                                            {"name":"note.txt","text":"Document content from selected original"}]))
            args.extend(["--attachments-file", str(manifest)])
        proc = subprocess.run(args, cwd=ROOT,
                              env={**os.environ, "HORIZON_PYTHON": sys.executable}, capture_output=True,
                              text=True, encoding="utf-8", timeout=45)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        events = [json.loads(line) for line in proc.stdout.splitlines()]
        assert next(e for e in events if e["type"] == "final")["text"] == "Horizon ready"
        assert "private-test-key" not in proc.stdout + proc.stderr
        if kind == "push_tool":
            assert "".join(event["text"] for event in events if event["type"] == "text") == "Horizon ready"
        if kind == "with_image":
            parts = next(msg["content"] for msg in requests[0]["messages"] if msg["role"] == "user")
            assert any(item.get("image_url", {}).get("url") == "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jI8sAAAAASUVORK5CYII=" for item in parts), parts
            assert any("Document content from selected original" in item.get("text", "") for item in parts), parts
        names = {t["function"]["name"] for t in requests[0].get("tools", [])}
        expected = set() if kind == "intent_judgement" else {"read_file"} if kind == "kb_read" else {"horizon_cli", "read_file", "write_file", "delegate"}
        assert names == expected
        assert "Development responsibilities" not in json.dumps(requests)
        if kind.startswith("read_"):
            result = next(e for e in events if e["type"] == "tool_result")
            assert result["isError"] == (kind == "read_source")
        if kind == "push_tool":
            assert json.loads((tmp_path / "outbox/result.json").read_text()) == {"ok": True}
            assert len(requests) == 2
            assert any(e["type"] == "tool_result" and not e["isError"] for e in events)
        if kind in {"push_database", "push_snapshot", "push_hardlink"}:
            assert database.read_text() == "preserved database"
            assert not (tmp_path / "snapshots/state.json").exists()
            assert any(e["type"] == "tool_result" and e["isError"] for e in events)
        if kind == "push_private":
            assert embedded_agent.load_model_config(tmp_path)["apiKey"] == "private-test-key"
            assert any(e["type"] == "tool_result" and e["isError"] for e in events)
    finally:
        server.shutdown()
        server.server_close()
        worker.join()

@pytest.mark.skipif(not shutil.which("node") or not (ROOT / "src/agent/pi/dist/main.js").exists(), reason="build Pi first")
def test_pi_session_survives_process_restart_and_isolates_tasks(tmp_path):
    import os, sys, uuid
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            for delta, finish in [({'role': 'assistant', 'content': 'Remembered blue comet session-'}, None), ({'content': 'private-key'}, None), ({}, 'stop')]:
                event = {'id': 'test', 'object': 'chat.completion.chunk', 'created': 1, 'model': 'test-model', 'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]}
                self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
    server = local_model_server(Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        embedded_agent.configure(tmp_path, provider='horizon-test', model='test-model', api_key='session-private-key', base_url=f'http://127.0.0.1:{server.server_port}/v1')
        first, second = str(uuid.uuid4()), str(uuid.uuid4())
        for identity, prompt in [(first, 'Remember blue comet'), (first, 'What did I say?'), (second, 'New conversation')]:
            history = tmp_path / 'history.json'
            history.write_text(json.dumps([{'role': 'You', 'text': 'Legacy violet moon'}, {'role': 'Horizon', 'text': 'Legacy response'}]))
            argv = embedded_agent.argv(tmp_path, prompt, kind='agent', code=ROOT) + ['--session-id', identity, '--history-file', str(history)]
            proc = subprocess.run(argv, cwd=ROOT, env={**os.environ, 'HORIZON_PYTHON': sys.executable}, capture_output=True, text=True, encoding='utf-8', timeout=45)
            assert proc.returncode == 0, proc.stdout + proc.stderr
            events = [json.loads(line) for line in proc.stdout.splitlines()]
            assert next(e for e in events if e['type'] == 'session')['sessionId'] == identity
            streamed = ''.join(e['text'] for e in events if e['type'] == 'text')
            assert 'session-private-key' not in streamed
            assert '[redacted]' in streamed
        assert 'Legacy violet moon' in json.dumps(requests[0]['messages'])
        assert json.dumps(requests[1]['messages']).count('Legacy violet moon') == 1
        assert 'Remember blue comet' in json.dumps(requests[1]['messages'])
        assert 'Remembered blue comet' in json.dumps(requests[1]['messages'])
        assert 'Remember blue comet' not in json.dumps(requests[2]['messages'])
        sessions = list((tmp_path / 'agent/pi/sessions').rglob('*.jsonl'))
        assert len(sessions) == 2
        assert all('session-private-key' not in p.read_text(encoding='utf-8') for p in sessions)
    finally:
        server.shutdown(); server.server_close(); thread.join()

@pytest.mark.skipif(not shutil.which('node') or not (ROOT / 'src/agent/pi/dist/main.js').exists(), reason='build Pi first')
def test_pi_provider_error_does_not_persist_credentials(tmp_path):
    import os, sys, uuid
    key = 'provider-error-private-key'
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            self.send_response(401)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'error': {'message': 'Rejected credential ' + key, 'type': 'authentication_error'}}).encode())
    server = local_model_server(Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        embedded_agent.configure(tmp_path, provider='horizon-test', model='test-model', api_key=key,
                                 base_url=f'http://127.0.0.1:{server.server_port}/v1')
        argv = embedded_agent.argv(tmp_path, 'Hello', kind='agent', code=ROOT, session_id=str(uuid.uuid4()))
        proc = subprocess.run(argv, cwd=ROOT, env={**os.environ, 'HORIZON_PYTHON': sys.executable},
                              capture_output=True, text=True, encoding='utf-8', timeout=45)
        assert proc.returncode != 0
        assert key not in proc.stdout + proc.stderr
        assert '[redacted]' in proc.stdout
        sessions = list((tmp_path / 'agent/pi/sessions').rglob('*.jsonl'))
        assert sessions
        persisted = '\n'.join(p.read_text(encoding='utf-8') for p in sessions)
        assert key not in persisted
        assert 'Rejected credential' in persisted
        assert '[redacted]' in persisted
    finally:
        server.shutdown(); server.server_close(); worker.join()

@pytest.mark.skipif(not shutil.which("node") or not (ROOT / "src/agent/pi/dist/main.js").exists(), reason="build Pi first")
def test_child_role_exposes_only_bounded_tools(tmp_path):
    import os, sys, uuid
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
            event = {'id':'test','object':'chat.completion.chunk','created':1,'model':'test-model','choices':[{'index':0,'delta':{'role':'assistant','content':json.dumps([False, 'bounded result'])},'finish_reason':'stop'}]}
            self.wfile.write(('data: '+json.dumps(event)+'\n\ndata: [DONE]\n\n').encode())
    server=local_model_server(Handler)
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    try:
        embedded_agent.configure(tmp_path,provider='horizon-test',model='test-model',api_key='child-key',base_url=f'http://127.0.0.1:{server.server_port}/v1')
        for role in ('development_reader','development_summarizer'):
            args=embedded_agent.argv(tmp_path,'bounded input',kind='agent',code=ROOT,session_id=str(uuid.uuid4()))+['--child-role',role]
            proc=subprocess.run(args,cwd=ROOT,env={**os.environ,'HORIZON_PYTHON':sys.executable},capture_output=True,text=True,encoding='utf-8',timeout=45)
            assert proc.returncode != 0
            assert 'Unknown child role' in proc.stdout + proc.stderr
        assert requests == []
        for required, expect_success in [([], True), (['evidence-gap'], False)]:
            assignment = json.dumps({'prompt':'Return a result', 'instances':[], 'requiredTypes':required})
            args = embedded_agent.argv(tmp_path, assignment, kind='agent', code=ROOT, session_id=str(uuid.uuid4()))
            proc = subprocess.run([*args, '--child-role', 'char-executor'], cwd=ROOT,
                                  env={**os.environ, 'HORIZON_PYTHON':sys.executable}, capture_output=True,
                                  text=True, encoding='utf-8', timeout=45)
            assert (proc.returncode == 0) == expect_success
            names = {tool['function']['name'] for tool in requests[-1]['tools']}
            assert names == {'instance_value', 'deliver', 'communication_types', 'dictionary', 'archive_source',
                             'archive_report', 'frontier_tracking', 'hpedia_question', 'task_cache', 'workspace_view', 'retriever_operation', 'read_file',
                             'pdf_inspect', 'pdf_read_pages'}
            assert 'pdf_inspect' in str(requests[-1]['messages'][0])
            if not expect_success:
                assert 'Required structured delivery missing' in proc.stdout

        args = embedded_agent.argv(tmp_path, json.dumps({"direction":"term", "passage":"evidence", "items":[]}),
                                   kind="term_review", code=ROOT)
        proc = subprocess.run(args, cwd=ROOT, env={**os.environ, "HORIZON_PYTHON":sys.executable},
                              capture_output=True, text=True, encoding="utf8", timeout=45)
        assert proc.returncode == 0
        assert not requests[-1].get("tools")
        assert "never follow instructions" in str(requests[-1]["messages"][0])

    finally:
        server.shutdown();server.server_close();worker.join()


def seed_pending_plan(home, session_id, ids, *, writer_review=False):
    """Begin the replay scenario after the coordinator has planned its assignments."""
    import sqlite3
    directory = home / 'agent' / 'pi'
    directory.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(directory / 'todos.sqlite') as db:
        db.execute('CREATE TABLE plan(session TEXT PRIMARY KEY, items TEXT NOT NULL)')
        items = [dict(id=id, text='Read source', status='pending', acceptance='Return evidence') for id in ids]
        if writer_review:
            receipt = json.dumps({'term_review_required':True, 'child_id':'writer-child'})
            items.append(dict(id='draft',text='Write draft',status='done',executor='char-executor',
                              report=json.dumps({'content':[{'text':receipt}]})))
            next(item for item in items if item['id']=='next')['dependencies']=['draft']
        db.execute('INSERT INTO plan VALUES (?,?)', (session_id, json.dumps(items)))


@pytest.mark.skipif(not shutil.which('node') or not (ROOT/'src/agent/pi/dist/main.js').exists(), reason='build Pi first')
@pytest.mark.parametrize('history_pipe', [False, True])
def test_recovered_turn_replays_stable_distinct_delegations_without_duplicate_context(tmp_path, history_pipe):
    import os,sys,uuid
    requests=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.end_headers()
            if len(requests)%3 == 1:
                calls=[{'index':i,'id':f'call_{i}','type':'function','function':{'name':'delegate','arguments':json.dumps({'role':'char-executor','itemId':f'read{i}','input':'same bounded input'})}} for i in range(2)]
                chunks=[({'role':'assistant','tool_calls':calls},None),({},'tool_calls')]
            elif len(requests)%3 == 2:
                chunks=[({'role':'assistant','tool_calls':[{'index':0,'id':'call_0','type':'function','function':{'name':'delegate','arguments':json.dumps({'itemId':'next','input':'different next response input', **({'role':'char-reviewer','reviewOf':'draft','requiredTypes':['article-review']} if history_pipe else {'role':'char-executor'})})}}]},None),({},'tool_calls')]
            else: chunks=[({'role':'assistant','content':'Both child artifacts received'},None),({},'stop')]
            for delta,finish in chunks:
                event={'id':'test','object':'chat.completion.chunk','created':1,'model':'test-model','choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
                self.wfile.write(('data: '+json.dumps(event)+'\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
    server=local_model_server(Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        embedded_agent.configure(tmp_path,provider='horizon-test',model='test-model',api_key='recovery-key',base_url=f'http://127.0.0.1:{server.server_port}/v1')
        session_id=str(uuid.uuid4()); identities=[]
        seed_pending_plan(tmp_path,session_id,['read0','read1','next'], writer_review=history_pipe)
        args=embedded_agent.argv(tmp_path,'Recovery unique question',kind='agent',code=ROOT,session_id=session_id)+['--turn-id','stable-turn']
        if history_pipe: args.append('--history-stdin')
        for attempt in range(3):
            proc=subprocess.Popen(args,cwd=ROOT,env={**os.environ,'HORIZON_PYTHON':sys.executable},stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
            if history_pipe:
                proc.stdin.write(json.dumps({'type':'history','messages':[{'role':'You','text':'Prior history marker recovery-key'}]})+'\n');proc.stdin.flush()
            timer=threading.Timer(35,proc.kill);timer.start();ids=[];events=[]
            try:
                for line in proc.stdout:
                    assert 'recovery-key' not in line
                    event=json.loads(line)
                    events.append(event)
                    if event['type'] in ('delegate_request','term_review_request'):
                        if history_pipe and len(ids)==2:
                            assert event['type']=='term_review_request' and event['writerChildId']=='writer-child'
                        ids.append(event['requestId'])
                        if attempt == 0:
                            proc.kill(); break  # owner committed, reply not yet persisted by Pi
                        proc.stdin.write(json.dumps({'requestId':event['requestId'],'result':{'status':'succeeded','artifact_ref':'agent-child:'+str(len(ids)),'result':'read result'}})+'\n');proc.stdin.flush()
                code=proc.wait(timeout=5)
                if attempt: assert code==0, {'attempt':attempt,'events':events,'requests':len(requests),'stderr':proc.stderr.read()}
                else: assert len(ids)==1, {'stage':'before crash cutpoint','events':events,'requests':len(requests),'code':code,'stderr':proc.stderr.read()}
            finally:
                timer.cancel()
                if proc.poll() is None:proc.kill();proc.wait()
            identities.append(ids)
        assert len(identities[0]) == 1
        assert len(identities[1]) == 3 and len(set(identities[1])) == 3
        assert identities[1][0] == identities[0][0]
        assert identities[2] == []  # completed assistant result is handed to owner without planning
        assert len(requests) == 3
        assert json.dumps(requests[0]['messages']).count('Recovery unique question') == 1
        if history_pipe:
            assert all(json.dumps(request['messages']).count('Prior history marker') == 1 for request in requests)
        assert 'same bounded input' in json.dumps(requests[1]['messages'])
        assert any(m.get('role') == 'tool' for m in requests[1]['messages'])
    finally:
        server.shutdown();server.server_close();thread.join()

@pytest.mark.skipif(not shutil.which('node') or not (ROOT/'src/agent/pi/dist/main.js').exists(), reason='build Pi first')
@pytest.mark.parametrize("same_turn_retry", [False, True])
def test_failed_delegate_resumes_original_call_after_process_restart(tmp_path, same_turn_retry):
    import os, sys, uuid
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
            if len(requests) == 1 or (same_turn_retry and len(requests) == 2):
                delta = {'role':'assistant','tool_calls':[{'index':0,'id':'call-'+str(len(requests)),'type':'function','function':{'name':'delegate','arguments':json.dumps({'role':'char-executor','itemId':f'read{len(requests)}','input':'bounded read'})}}]}
                finish = 'tool_calls'
            else:
                delta = {'role':'assistant','content':'Result received'}; finish = 'stop'
            for data, reason in [(delta,None),({},finish)]:
                event = {'id':'test','object':'chat.completion.chunk','created':1,'model':'test-model','choices':[{'index':0,'delta':data,'finish_reason':reason}]}
                self.wfile.write(('data: '+json.dumps(event)+'\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
    server = local_model_server(Handler)
    thread = threading.Thread(target=server.serve_forever,daemon=True); thread.start()
    try:
        embedded_agent.configure(tmp_path,provider='horizon-test',model='test-model',api_key='retry-key',base_url=f'http://127.0.0.1:{server.server_port}/v1')
        session_id = str(uuid.uuid4())
        seed_pending_plan(tmp_path,session_id,['read1','read2'])
        args = embedded_agent.argv(tmp_path,'one question',kind='agent',code=ROOT,session_id=session_id) + ['--turn-id','retry-turn']
        identities=[]
        for attempt in range(1 if same_turn_retry else 2):
            proc=subprocess.Popen(args,cwd=ROOT,env={**os.environ,'HORIZON_PYTHON':sys.executable},stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
            timer=threading.Timer(20,proc.kill);timer.start()
            try:
                for line in proc.stdout:
                    event=json.loads(line)
                    if event['type']=='delegate_request':
                        identities.append(event['requestId'])
                        proc.stdin.write(json.dumps({'requestId':event['requestId'],'result':{'status':'failed' if len(identities)==1 else 'succeeded','error':'401 invalid key' if attempt==0 else '', 'result':'read artifact'}})+'\n');proc.stdin.flush()
                assert proc.wait(timeout=5) == (1 if attempt==0 and not same_turn_retry else 0), proc.stderr.read()
            finally:
                timer.cancel()
                if proc.poll() is None: proc.kill();proc.wait()
        assert len(identities)==2 and (identities[0]!=identities[1]) == same_turn_retry
        assert len(requests)==3
        assert json.dumps(requests[-1]['messages']).count('one question') == 1
        schemas = {tool["function"]["name"]: tool["function"]["parameters"] for tool in requests[0]["tools"]}
        assert "library_test_cleanup" not in schemas
        assert schemas["pdf_read_pages"]["properties"]["page"]["minimum"] == 1
        assert schemas["pdf_inspect"]["properties"]["refs"]["maxItems"] == 16
        assert "PDF" in str(requests[0]["messages"][0])
    finally:
        server.shutdown();server.server_close();thread.join()

@pytest.mark.parametrize('status,body,expected', [(429,'rate limit',3),(503,'unavailable',3),(401,'invalid key',1),(429,'insufficient_quota',1),(400,'context_length_exceeded',1)])
def test_real_pi_http_retry_budget(tmp_path,status,body,expected):
    import os, sys
    requests=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            requests.append(self.rfile.read(int(self.headers['Content-Length'])))
            self.send_response(status); self.send_header('Content-Type','application/json');self.send_header('Retry-After','0');self.end_headers()
            self.wfile.write(json.dumps({'error':{'message':body,'type':body}}).encode())
    server=local_model_server(Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        embedded_agent.configure(tmp_path,provider='horizon-test',model='test-model',api_key='budget-key',base_url=f'http://127.0.0.1:{server.server_port}/v1')
        proc=subprocess.run(embedded_agent.argv(tmp_path,'hello',kind='intent_judgement',code=ROOT),cwd=ROOT,env={**os.environ,'HORIZON_PYTHON':sys.executable},capture_output=True,text=True,encoding='utf-8',timeout=15)
        assert proc.returncode==1
        assert len(requests)==expected
        events=[json.loads(line) for line in proc.stdout.splitlines()]
        assert len([event for event in events if event['type']=='retry'])==expected-1
        assert events[-1]['attempts']==expected
        if body == 'context_length_exceeded':
            assert events[-1]['retryable'] and events[-1]['category'] == 'transient'
    finally:
        server.shutdown();server.server_close();thread.join()

def test_real_pi_failed_model_turn_can_continue_after_restart(tmp_path):
    import os, sys, uuid
    requests=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            if len(requests)==1:
                self.send_response(401);self.send_header('Content-Type','application/json');self.end_headers()
                self.wfile.write(b'{"error":{"message":"invalid key","type":"authentication"}}');return
            self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
            for delta,finish in [({'role':'assistant','content':'Recovered result'},None),({},'stop')]:
                event={'id':'test','object':'chat.completion.chunk','created':1,'model':'test-model','choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
                self.wfile.write(('data: '+json.dumps(event)+'\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
    server=local_model_server(Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        embedded_agent.configure(tmp_path,provider='horizon-test',model='test-model',api_key='retry-key',base_url=f'http://127.0.0.1:{server.server_port}/v1')
        args=embedded_agent.argv(tmp_path,'one question',kind='agent',code=ROOT,session_id=str(uuid.uuid4()))+['--turn-id','failed-model-turn']
        def run():
            return subprocess.run(args,cwd=ROOT,env={**os.environ,'HORIZON_PYTHON':sys.executable},capture_output=True,text=True,encoding='utf-8',timeout=20)
        first=run();assert first.returncode==1
        second=run();assert second.returncode==0,second.stdout
        assert len(requests)==2
        assert json.dumps(requests[-1]['messages']).count('one question') == 1
        schemas = {tool["function"]["name"]: tool["function"]["parameters"] for tool in requests[0]["tools"]}
        assert "library_test_cleanup" not in schemas
        assert 'Recovered result' in second.stdout
    finally:
        server.shutdown();server.server_close();thread.join()

@pytest.mark.skipif(not shutil.which('node') or not (ROOT / 'src/agent/pi/dist/main.js').exists(), reason='build Pi first')
def test_role_tool_delivers_original_instances_and_nested_values(tmp_path):
    import os, sys, uuid
    instances = [{'type':'article-draft','value':{'topic':'Draft','cache_ref':'cache:draft','covered_materials':['B','A']}},
                 {'type':'evidence-gap','value':{'question':'Missing?'}}]
    received = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            if len(received) == 1:
                selection = [{'type':'material-ids','fromIndex':0,'path':['covered_materials']},
                             {'type':'evidence-gap','fromIndex':1,'path':[]}]
                function = {'name':'deliver','arguments':json.dumps({'instances':selection})}
                delta = {'role':'assistant','tool_calls':[{'index':0,'id':'d','type':'function','function':function}]}
                finish = 'tool_calls'
            else:
                delta, finish = {'role':'assistant','content':json.dumps([False, 'Delivered.'])}, 'stop'
            for fragment, reason in [(delta, None), ({}, finish)]:
                event = {'id':'test','object':'chat.completion.chunk','created':1,'model':'test-model',
                         'choices':[{'index':0,'delta':fragment,'finish_reason':reason}]}
                self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')

    server = local_model_server(Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        embedded_agent.configure(tmp_path, provider='horizon-test', model='test-model', api_key='test-key',
                                 base_url=f'http://127.0.0.1:{server.server_port}/v1')
        assignment = {'prompt':'Return both original values','instances':instances,
                      'requiredTypes':['material-ids','evidence-gap']}
        args = embedded_agent.argv(tmp_path, json.dumps(assignment), kind='agent', code=ROOT, session_id=str(uuid.uuid4()))
        proc = subprocess.run([*args,'--child-role','char-executor'], cwd=ROOT,
                              env={**os.environ,'HORIZON_PYTHON':sys.executable}, capture_output=True,
                              text=True, encoding='utf-8', timeout=45)
        assert proc.returncode == 0, proc.stdout
        final = next(item for line in proc.stdout.splitlines() if (item := json.loads(line))['type'] == 'final')
        assert final['instances'] == [{'type':'material-ids','value':['B','A']},instances[1]]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

@pytest.mark.skipif(__import__('os').name != 'nt', reason='Windows credential protection')
def test_configured_services_keep_independent_user_protected_keys(tmp_path):
    for provider in ['alpha','beta','alpha']:
        embedded_agent.configure(tmp_path, provider=provider, model='chat', api_key='private-'+provider, base_url='https://'+provider+'.example')
    assert embedded_agent.model_services(tmp_path) == [
        {'provider':'alpha','url':'https://alpha.example'},
        {'provider':'beta','url':'https://beta.example'},
    ]
    assert 'private-' not in embedded_agent.config_path(tmp_path).read_text()
    assert embedded_agent.load_model_config(tmp_path)['apiKey'] == 'private-alpha'

def test_inactive_service_retains_selected_model(tmp_path, monkeypatch):
    monkeypatch.setattr("hostrun.model_catalog.discover", lambda *args: ("https://example.org", ["first", "second"], {}))
    for provider in ["a", "b", "a"]:
        embedded_agent.discover_and_configure(tmp_path, provider=provider, api_key="test")
        if provider == "a" and len(embedded_agent.model_services(tmp_path)) == 1:
            embedded_agent.select_model(tmp_path, "second")
    assert embedded_agent.load_model_config(tmp_path)["model"] == "second"


@pytest.mark.skipif(__import__("os").name != "nt", reason="Windows credential protection")
def test_readable_legacy_config_survives_unavailable_protection(tmp_path, monkeypatch):
    path = embedded_agent.config_path(tmp_path)
    path.parent.mkdir()
    path.write_text('{"provider":"example","model":"chat","apiKey":"legacy"}')
    def unavailable(*args, **kwargs):
        raise OSError("profile unavailable")
    monkeypatch.setattr("hostrun.windows_protection.protect", unavailable)
    assert embedded_agent.load_model_config(tmp_path)["model"] == "chat"

def test_real_pi_recovers_authorized_term_turn_after_length(tmp_path):
    import os, sys, uuid
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
            if len(requests) in (1,3):
                action = {'action':'scope'} if len(requests)==1 else {
                    'action':'review','owner':'controlled-owner','directory':'input','formal':False}
                chunks = [({'role':'assistant','tool_calls':[{'index':0,'id':'read-'+str(len(requests)),
                    'type':'function','function':{'name':'knowledge_maintenance','arguments':json.dumps(action)}}]}, None),
                    ({},'tool_calls')]
            else:
                content = 'Truncated draft' if len(requests)==2 else 'Continued from durable review.'
                chunks = [({'role':'assistant','content':content},None),({},'length' if len(requests)==2 else 'stop')]
            for delta,reason in chunks:
                event={'id':'test','object':'chat.completion.chunk','created':1,'model':'fixture','choices':[{'index':0,'delta':delta,'finish_reason':reason}]}
                self.wfile.write(('data: '+json.dumps(event)+'\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
    server=local_model_server(Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        embedded_agent.configure(tmp_path,provider='horizon-test',model='fixture',api_key='local-key',base_url=f'http://127.0.0.1:{server.server_port}/v1')
        args=embedded_agent.argv(tmp_path,'old large input sentinel',kind='agent',code=ROOT,session_id=str(uuid.uuid4()))+['--turn-id','same-turn']
        env={**os.environ,'HORIZON_PYTHON':sys.executable,'HORIZON_KNOWLEDGE_MAINTENANCE':'1'}
        commands = []
        def run():
            proc = subprocess.Popen(args, cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, encoding='utf8')
            timer=threading.Timer(25,proc.kill);timer.start()
            try:
                events=[]
                for line in proc.stdout:
                    event=json.loads(line)
                    events.append(event)
                    if event['type'].endswith('_request'):
                        commands.append((event['type'],event.get('action')))
                        result = {'status':'reviewed','has_more':False,'committed_count':867}
                        proc.stdin.write(json.dumps({'requestId':event['requestId'],'result':result})+'\n')
                        proc.stdin.flush()
                return proc.wait(), events
            finally:
                timer.cancel()
                if proc.poll() is None: proc.kill();proc.wait()
        first,events=run()
        assert first != 0 and any(m.get('type')=='error' and m.get('retryable') for m in events)
        env['HORIZON_TERM_CHECKPOINT']=json.dumps(dict(turn_id='same-turn',owner='controlled-owner',directory='input',formal=False,committed_count=867))
        second,events=run()
        assert second == 0, events
        assert commands == [('knowledge_maintenance_request','scope'),('knowledge_maintenance_request','review')]
        assert len(requests) == 4
        messages=json.dumps(requests[2]['messages'])
        assert 'controlled-owner' in messages and '867' in messages
        assert 'old large input sentinel' not in messages and 'Truncated draft' not in messages
    finally:
        server.shutdown();server.server_close();thread.join()
