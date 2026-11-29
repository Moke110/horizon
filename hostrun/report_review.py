"""Reviewer receipts bind immutable draft content and its ordered source coverage."""
import hashlib
import json

from hostrun.agent_service import CommandError
from library.archive.archive_documents import DOCUMENT_ID
from hostrun.article_work import ArticleMaterials
from hostrun.report_reconciliation import VisibleReportText
from hostrun.managed_database import database_connection
from cache.task_cache import TaskCache


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS article_reviews(
        review_id TEXT PRIMARY KEY, draft_ref TEXT NOT NULL, sha256 TEXT NOT NULL, coverage TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS article_reviews_sha256 ON article_reviews(sha256)")


def require_review(db, digest, documents, review_id=None):
    initialize(db)
    if review_id is None:
        rows = db.execute("SELECT review_id,coverage FROM article_reviews WHERE sha256=? ORDER BY rowid DESC", (digest,))
    elif isinstance(review_id, str):
        rows = db.execute("SELECT review_id,coverage FROM article_reviews WHERE sha256=? AND review_id=?",
                          (digest, review_id.removeprefix("agent-child:")))
    else:
        raise CommandError("invalid_review", "需要有效的审稿凭据")
    for identity, encoded in rows:
        references = json.loads(encoded)
        if len(references) == len(documents) and all(
            (ref["material_ref"] == doc["source_id"] if DOCUMENT_ID.fullmatch(ref["material_ref"])
             else ref["sha256"] == doc.get("sha256")) for ref,doc in zip(references,documents)
        ):
            return identity
    raise CommandError("review_required", "当前稿件原文及实际覆盖材料须经 Reviewer 审阅")


def receipt(home, review_id):
    if not isinstance(review_id, str) or not review_id:
        raise CommandError("invalid_review", "需要成功的 Reviewer 子会话回执")
    with database_connection(home) as db, db:
        initialize(db)
        row = db.execute("SELECT review_id,draft_ref,sha256,coverage FROM article_reviews WHERE review_id=?",
                         (review_id.removeprefix("agent-child:"),)).fetchone()
    if not row:
        raise CommandError("review_required", "找不到成功的审稿凭据")
    return {"review_id":row[0], "draft_ref":row[1],"sha256":row[2],"coverage":json.loads(row[3])}


def record_review(db, envelope, instances, child_id):
    """Called inside the successful Reviewer child commit; rolled back with the child on error."""
    draft = next(item["value"] for item in envelope["instances"] if item["type"] == "article-draft")
    if len(instances) != 1 or instances[0]["type"] != "article-review" or instances[0]["value"]["draft_ref"] != draft["cache_ref"]:
        raise CommandError("invalid_review", "审稿结果必须对应本次指派的稿件")
    writer_rows = db.execute("""
        SELECT instance.value FROM agent_children AS child,
               json_each(child.result, '$.instances') AS instance
        WHERE json_extract(child.result, '$.role') = 'char-writer'
          AND json_extract(child.result, '$.status') = 'succeeded'
          AND json_extract(instance.value, '$.type') = 'article-draft'
          AND json_extract(instance.value, '$.value.cache_ref') = ?
        """, (draft["cache_ref"],))
    if any(json.loads(encoded)["value"] != draft for encoded, in writer_rows):
        raise CommandError("invalid_review", "审稿材料必须与 Writer 交付的原稿一致")
    TaskCache.initialize(db)
    row = db.execute("SELECT data FROM role_task_cache WHERE ref=? AND media_type='text/html'", (draft["cache_ref"],)).fetchone()
    if not row:
        raise CommandError("cache_unavailable", "待审稿件的缓存原文不可用")
    from library.pedia.knowledge_cards import KnowledgeCardService
    validate_feedback(instances[0]["value"], visible_text(row[0]),
                      lambda key: KnowledgeCardService.read_in_transaction(db, key))
    digest = hashlib.sha256(row[0]).hexdigest()
    coverage = []
    for ref in draft["covered_materials"]:
        if DOCUMENT_ID.fullmatch(ref):
            coverage.append({"material_ref":ref})
        else:
            data = db.execute("SELECT data FROM role_task_cache WHERE ref=?", (ref,)).fetchone()
            if not data:
                raise CommandError("cache_unavailable", "待审材料的缓存原件不可用")
            coverage.append({"material_ref":ref, "sha256":hashlib.sha256(data[0]).hexdigest()})
    if not coverage or len({r["material_ref"] for r in coverage}) != len(coverage):
        raise CommandError("invalid_review", "需要稿件实际覆盖的不同来源")
    initialize(db)
    db.execute("INSERT INTO article_reviews VALUES(?,?,?,?)",(child_id,draft["cache_ref"],digest,json.dumps(coverage)))

def visible_text(data):
    parser = VisibleReportText()
    parser.feed(data.decode("utf-8"))
    parser.close()
    text = " ".join("".join(parser.parts).split())
    if not text:
        raise CommandError("invalid_draft", "审稿需要可读的正文")
    return text


def validate_feedback(value, text, term_lookup):
    for kind in ("issues", "explained_terms", "definition_conflicts"):
        for item in value[kind]:
            sentence = item["sentence"]
            if not sentence.strip() or sentence not in text:
                raise CommandError("invalid_review", "审稿意见必须引用稿件原句")
    for issue in value["issues"]:
        if issue["kind"] not in ("fact", "wording", "style") or not issue["basis"].strip() or not issue["change"].strip():
            raise CommandError("invalid_review", "事实、措辞或风格问题需要依据和修改要求")
    for term in [*value["explained_terms"], *value["definition_conflicts"]]:
        if not term["term"].strip() or term["term"].casefold() not in term["sentence"].casefold():
            raise CommandError("invalid_review", "标注术语必须出现在对应原句")
    for conflict in value["definition_conflicts"]:
        known = term_lookup(conflict["pedia_id"])
        if not known or not conflict["pedia_quote"].strip() or conflict["pedia_quote"] not in known["content"]:
            raise CommandError("invalid_review", "释义冲突必须并列报道原句和百科释义原文")


class ArticleReview(ArticleMaterials):
    def __init__(self, home, token, instances):
        draft = next(row["value"] for row in instances if row["type"] == "article-draft")
        super().__init__(home, token, draft["covered_materials"])
        self.draft_ref = draft["cache_ref"]
        self.text = None
        self.pages = set()
        self.terms = {}

    def context(self, event):
        from library.writer_reference.editor_preferences import PreferenceService
        from library.writer_reference.writer_reference import list_examples, open_example
        action = event.get("action")
        if action == "draft":
            if self.text is None:
                data, media = self.cache.read(self.draft_ref)
                if media != "text/html":
                    raise CommandError("invalid_draft", "Reviewer 需要 HTML 草稿")
                self.text = visible_text(data)
            page = event.get("page", 0)
            count = (len(self.text) + 11999) // 12000
            if type(page) is not int or not 0 <= page < count:
                raise CommandError("invalid_page", "无效的稿件页码")
            self.pages.add(page)
            return {"draft_ref":self.draft_ref, "text":self.text[page*12000:(page+1)*12000],
                    "page":page, "pages":count}
        if action == "read_material":
            return self.read_material(event)
        if action == "writing_references":
            return {"preferences":PreferenceService(self.home,token=self.token).effective(token=self.token),
                    "examples":list_examples(self.home)}
        if action == "open_example":
            return open_example(self.home,event.get("referenceId"),event.get("offset",0))
        if action == "find_terms":
            query = event.get("query")
            if not isinstance(query, str) or not query.strip():
                raise CommandError("invalid_query", "需要术语名称")
            return [{"id":t["card_id"],"title":t["title"]} for t in self.library.list(token=self.token)
                    if any(query.casefold() in name.casefold() for name in [t["title"], *t.get("aliases",[])])][:50]
        if action == "term":
            term = self.library.view(event.get("termId"), token=self.token)
            self.terms[term["card_id"]] = term
            return {"id":term["card_id"], "title":term["title"], "content":term["content"]}
        raise CommandError("invalid_action", "未知审稿读取操作")

    def validate(self, instances):
        if self.text is None or len(self.pages)*12000 < len(self.text):
            raise CommandError("unread_draft", "请先读完整篇稿件")
        if (len(instances) != 1 or instances[0]["type"] != "article-review" or
                instances[0]["value"]["draft_ref"] != self.draft_ref):
            raise CommandError("invalid_review", "需要本篇稿件的结构化审稿结果")
        validate_feedback(instances[0]["value"], self.text, self.terms.get)
