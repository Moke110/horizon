"""One-time development upgrade and repeatable workspace acceptance fixtures."""
import json
import re
import sqlite3
from pathlib import Path

from common import write_json
from hostrun.agent_service import AgentService, desktop_home
from hostrun.managed_desktop import desktop_lock

# Owned database state only. Library records, originals and provider settings stay in place.
SESSION_TABLES = ('agent_schedules', 'agent_children', 'agent_trace', 'agent_deliveries', 'agent_turns',
                  'agent_tasks', 'agent_events', 'agent_operations', 'role_cache_pending_unlinks',
                  'role_cache_originals', 'role_cache_owners', 'role_task_cache', 'role_cache_clears',
                  'article_reviews', 'library_report_drafts', 'library_source_cache')
GENERATED = (('agent/pi/sessions', r'[a-fA-F0-9-]{36}'), ('agent/attachments', r'[a-f0-9]{64}\.json'),
             ('agent/prompts', r'[a-f0-9]{64}\.txt'), ('task-originals', r'[a-f0-9]{32}\.[a-z0-9]+'))


def _purge_orphaned_writer_snapshots(db):
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'writing_versions' not in tables:
        return
    # The registered Writer Reference library has its own storage. These are
    # per-assignment copies. Keep unbound versions and every surviving task.
    orphaned = "SELECT version_id FROM writing_versions WHERE task_id IS NOT NULL"
    if 'agent_tasks' in tables:
        orphaned += " AND NOT EXISTS (SELECT 1 FROM agent_tasks WHERE agent_tasks.task_id=writing_versions.task_id)"
    for table in ('writing_choices', 'writing_draft_versions', 'writing_versions'):
        if table in tables:
            db.execute(f"DELETE FROM {table} WHERE version_id IN ({orphaned})")


def upgrade(home):
    home = Path(home).resolve()
    home.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(home / 'horizon.sqlite3') as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS workspace_upgrade(version INTEGER PRIMARY KEY, pending TEXT NOT NULL)')
        prior = db.execute('SELECT pending FROM workspace_upgrade WHERE version=1').fetchone()
        if prior:
            pending = json.loads(prior[0])
        else:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'agent_tasks' in tables and db.execute("SELECT 1 FROM agent_tasks WHERE json_extract(result,'$.workspace') IS NOT NULL LIMIT 1").fetchone():
                raise ValueError('已有工作区会话，不能执行旧版清理。')
            pending = []
            for relative, pattern in GENERATED:
                parent = home / relative
                if not parent.is_dir() or parent.resolve() != parent:
                    continue
                for path in parent.iterdir():
                    if not re.fullmatch(pattern, path.name) or path.resolve() != path:
                        continue
                    files = path.glob('*.jsonl') if path.is_dir() and relative == 'agent/pi/sessions' else [path]
                    for file in files:
                        if file.is_file() and file.resolve() == file:
                            stat = file.stat()
                            pending.append([str(file.relative_to(home)), stat.st_ino, stat.st_mtime_ns, stat.st_size])
            for table in SESSION_TABLES:
                if table in tables:
                    db.execute('DELETE FROM ' + table)
            db.execute('INSERT INTO workspace_upgrade VALUES(1,?)', (json.dumps(pending),))
        if not db.execute('SELECT 1 FROM workspace_upgrade WHERE version=2').fetchone():
            _purge_orphaned_writer_snapshots(db)
            db.execute("INSERT INTO workspace_upgrade VALUES(2,'[]')")
    for relative, inode, modified, size in pending:
        path = home / relative
        if path.resolve() != path or not path.is_relative_to(home):
            raise ValueError('旧缓存路径已改变，请检查后重试。')
        if path.is_file():
            stat = path.stat()
            if (stat.st_ino, stat.st_mtime_ns, stat.st_size) == (inode, modified, size):
                path.unlink()
        if path.parent.parent == home / 'agent' / 'pi' / 'sessions':
            try:
                path.parent.rmdir()
            except (FileNotFoundError, OSError):
                pass
    if pending:
        with sqlite3.connect(home / 'horizon.sqlite3') as db:
            db.execute("UPDATE workspace_upgrade SET pending='[]' WHERE version=1")


def prepare_workspaces(code, home):
    from automation import agent_scheduling
    from library.locations import LibraryLocations
    from library.pedia.knowledge_cards import KnowledgeCardService
    from hostrun.domain_operations import ArchiveOperations, KnowledgeOperations
    marker = home / 'workspace-sample-v1.ready'
    if marker.exists():
        return
    sample_root = code / 'test-workspace'
    places = [sample_root / name for name in ('甲湾东岸', '甲湾西岸')]
    for place, reading in zip(places, ('2.4', '1.8')):
        place.mkdir(parents=True, exist_ok=True)
        (place / '.horizon-agent').mkdir(exist_ok=True)
        original = place / '观测记录.txt'
        if not original.exists():
            original.write_text(f'{place.name}潮位读数 {reading} 米。虚构观测样例。', encoding='utf8')
    token = 'workspace-sample'
    service = AgentService(home, token=token)
    locations = LibraryLocations(code)
    for kind in ('archive','pedia'):
        locations.current(kind)
    cards = KnowledgeCardService(home, token=token, locations=locations)
    archive = ArchiveOperations(cards, token=token, locations=locations)
    knowledge = KnowledgeOperations(cards, token=token, locations=locations)
    title = '甲湾东岸潮位记录（工作区样例）'
    gui = dict(token=token, origin='gui')
    archive.request_document_file(places[0]/'观测记录.txt', dict(operation_id='workspace25-document',
        title=title, summary='甲湾东岸虚构的潮位观测。'), **gui)
    if archive.decide('workspace25-document','confirm',**gui)['status'] != 'confirmed':
        raise ValueError('样例资料未入库')
    cards.create(dict(schema_version=1, operation_id='workspace25-term', title='甲湾潮位标尺（样例）',
                      content='在同一基准面读取虚构甲湾水位的观测标尺。'),token=token)
    knowledge.request_frontier('create', dict(schema_version=1, operation_id='workspace25-frontier',
                           question='甲湾东西岸的潮位读数如何比较？（样例）',
                           description='关注在同一基准和时刻比较甲湾两岸潮位的方法。'), **gui)
    frontier = knowledge.decide('workspace25-frontier','confirm',**gui)['results'][0]['frontier_id']
    article = '补充术语\n双岸差读：本篇将同一时刻两岸标尺的读数差称为双岸差读。\n\n甲湾潮位观测\n本次虚构样例的双岸差读为 0.6 米。'
    views = {}
    for i, (place, prompt) in enumerate(((places[0],'比较甲湾东西岸观测'), (places[0],'归档往期潮位记录'), (places[1],'西岸观测交接'))):
        turn = service.begin_turn(dict(schema_version=1, operation_id=f'workspace25-turn-{i}', draft=True,
            expected_version=1, workspace=str(place), text=prompt),token=token)
        service.commit_turn(dict(schema_version=1, operation_id=f'workspace25-reply-{i}', turn_id=turn['turn_id'],
            expected_version=1, status='completed', result=article if i==0 else '已保存甲湾样例观测记录。'),token=token)
        if i==1:
            service.set_archived(turn['task_id'], str(place), True, token=token)
        else:
            views[str(place)] = turn['task_id']
    agent_scheduling.command(service, dict(schema_version=1, operation_id='workspace25-timer',
        title='甲湾东岸潮位复核（样例）', scope='核对东岸工作区观测记录。', scope_kind='main_task',
        action='pause', interval_seconds=86400, next_at=0, workspace=str(places[0])),token=token)
    registry_file = home/'workspaces.json'
    registry = json.loads(registry_file.read_text(encoding='utf8')) if registry_file.exists() else {'active':str(places[0]), 'views':{}}
    for key,value in views.items():
        registry['views'].setdefault(key,value)
    write_json(registry_file,registry)
    marker.touch()


if __name__ == '__main__':
    from argparse import ArgumentParser
    parser = ArgumentParser()
    parser.add_argument('--code', required=True, type=Path)
    args = parser.parse_args()
    profile = desktop_home().resolve()
    with desktop_lock(profile) as acquired:
        if not acquired:
            raise SystemExit('请先从托盘退出 Horizon，再重试开发版升级。')
        upgrade(profile)
        prepare_workspaces(args.code.resolve(), profile)
