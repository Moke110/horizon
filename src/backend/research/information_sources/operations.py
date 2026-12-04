"""Role operations for locally registered information-source adapters."""
from hostrun.agent_service import CommandError
from library.archive.archive_documents import fetch_original
from hostrun.role_communication import contract
from information_sources.registry import echoes_source_key, list_sources, search_source, toggle_source


def role_request(home, role, request, *, task=None):
    action = request.get("action")
    if role not in contract()["roles"]:
        raise CommandError("forbidden", "此角色不能操作信息源。")
    sources = list_sources(home)
    if action == "list":
        return {"sources": [{key: row[key] for key in ("id", "name", "enabled")} for row in sources]}
    source = request.get("source")
    if role == "char-executor" and action == "set_enabled":
        toggle_source(home, source, request.get("enabled"))
        return {"enabled": request["enabled"]}
    if not any(row['id'] == source and row['enabled'] for row in sources):
        raise CommandError('disabled_source', '请先启用此信息源。')
    if role == "char-executor" and action == "test":
        result = search_source(home, source, "graph theory")
        return {"connected": not bool(result.get("error_code"))}
    if role == "char-executor" and action == "search":
        queries = request.get("queries")
        if not isinstance(queries, list) or not 1 <= len(queries) <= 5 or not all(
            isinstance(query, str) and 0 < len(query.strip()) <= 512 for query in queries
        ):
            raise CommandError("invalid_query", "请输入一至五个有效检索式。")
        from cache.task_cache import TaskCache
        cache = TaskCache(home, task=task)
        outcomes = []
        for query in queries:
            outcomes.extend(_retrieve(home, source, query, cache))
        return {"source": source, "outcomes": outcomes}
    raise CommandError("forbidden", "当前角色不能执行此操作。")


def _retrieve(home, source, query, cache):
    try:
        result = search_source(home, source, query)
    except Exception:
        return [{"query": query, "status": "search_failed"}]
    if result.get("error_code"):
        return [{"query": query, "status": "search_failed"}]
    rows = result.get("results", [])
    if not rows:
        return [{"query": query, "status": "not_found"}]
    outcomes = []
    for row in rows:
        item = {"query": query, "title": row.get("title", ""), "url": row.get("url")}
        snippet = row.get("snippet")
        if isinstance(snippet, str) and snippet.strip() and not echoes_source_key(home, source, snippet.encode()):
            item["excerpt"] = snippet[:750]
        try:
            data, media_type = fetch_original(item["url"])
            if echoes_source_key(home, source, data):
                raise ValueError("private_source_response")
            item.update(cache.put(data, media_type, file_backed=True))
            item["status"] = "downloaded"
        except Exception:
            item["status"] = "download_failed"
        outcomes.append(item)
    return outcomes
