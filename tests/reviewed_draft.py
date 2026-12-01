import json
from uuid import uuid4

from hostrun.agent_service import AgentService
from hostrun.report_review import ArticleReview
from cache.task_cache import TaskCache


def review_draft(home, html, covered, *, locations=None):
    token = "review-test"
    service = AgentService(home, token=token)
    ref = TaskCache(home).put(html.encode("utf-8"), "text/html")["cache_ref"]
    operation = uuid4().hex
    task = service.create_task({"schema_version": 1, "operation_id": operation, "title": "Review"}, token=token)
    draft = {"type": "article-draft", "value": {"topic": "Report", "cache_ref": ref, "covered_materials": covered}}
    envelope = {"prompt": "Review", "instances": [draft], "requiredTypes": ["article-review"]}
    child = service.start_child({"schema_version": 1, "operation_id": operation + "-start", "task_id": task["task_id"],
        "role": "char-reviewer", "input_version": 1, "input_text": json.dumps(envelope)}, token=token)
    context = ArticleReview(home, token, [draft], locations=locations)
    context.context({"action": "draft"})
    result = [{"type": "article-review", "value": {"draft_ref": ref, "issues": [], "explained_terms": [],
                                                  "definition_conflicts": []}}]
    context.validate(result)
    service.finish_child({"schema_version": 1, "operation_id": operation + "-finish", "expected_version": 1,
        "child_id": child["child_id"], "status": "succeeded", "result": "Reviewed", "instances": result}, token=token)
    return child["child_id"]
