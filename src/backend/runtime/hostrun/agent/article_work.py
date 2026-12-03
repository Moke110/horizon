"""Per-article material selection and cache-only drafting for assigned roles."""
from io import BytesIO

from hostrun.agent_service import CommandError
from hostrun.writing_basis import WritingBasis
from library.pedia.knowledge_cards import KnowledgeCardService
from hostrun.librarian import Librarian
from cache.task_cache import TaskCache, artifact_page


class ArticleMaterials:
    def __init__(self, home, token, refs, *, locations=None, task=None):
        self.home, self.token = home, token
        self.refs = refs
        self.library = Librarian(KnowledgeCardService(home, token=token, locations=locations), token=token, locations=locations)
        self.cache = TaskCache(home, task=task)
        self.opened = set()

    def read_material(self, event):
        index = event.get("index")
        if type(index) is not int or not 0 <= index < len(self.refs):
            raise CommandError("unknown_material", "请选择本次指派中的材料")
        ref = self.refs[index]
        offset = event.get("offset", 0)
        if ref.startswith("cache:"):
            original, media = self.cache.read(ref)
        else:
            package, original = self.library.source_original(ref, token=self.token)
            media = package.get("document", {}).get("media_type", "application/pdf")
            if not original and package.get("original_text"):
                original, media = package["original_text"].encode("utf-8"), "text/plain"
            if not original:
                raise CommandError("source_unavailable", "此材料的原件暂不可用")
        if media == "application/pdf" and "pdfPage" in event:
            from pypdf import PdfReader
            page = event["pdfPage"]
            try:
                reader = PdfReader(BytesIO(original), strict=True)
                if reader.is_encrypted or type(page) is not int or not 0 <= page < len(reader.pages):
                    raise ValueError("Unavailable PDF page")
                text = (reader.pages[page].extract_text() or "").encode("utf-8")
                if not text:
                    raise ValueError("No readable text")
                data = {**artifact_page(text, "text/plain", offset), "pdf_page":page, "pdf_pages":len(reader.pages)}
            except Exception as exc:
                raise CommandError("source_unavailable", "指定 PDF 页没有可读取的文本") from exc
        else:
            data = artifact_page(original, media, offset)
        self.opened.add(ref)
        return {"material_ref":ref, **data}


class ArticleSelection(ArticleMaterials):
    def __init__(self, home, token, instances, *, locations=None, task=None):
        materials = next(item["value"] for item in instances if item["type"] == "material-list")
        super().__init__(home, token, materials["ids"], locations=locations, task=task)

    def context(self, event):
        if event.get("action") != "read_material":
            raise CommandError("invalid_action", "选材指派仅接受读取材料操作")
        return self.read_material(event)

    def validate(self, instances):
        if not instances:
            raise CommandError("invalid_selection", "Editor 需要按篇返回选材单")
        topics = set()
        for row in instances:
            if row["type"] != "article-selection":
                raise CommandError("invalid_selection", "Editor 需要返回选材单")
            article = row["value"]
            topic = article["topic"].strip()
            if not topic or topic in topics or not article["materials"]:
                raise CommandError("invalid_selection", "每篇选材单需有独立主题和材料")
            topics.add(topic)
            used = set()
            for item in article["materials"]:
                ref = item["material_ref"]
                if ref not in self.opened or ref in used or not item["reason"].strip() or not item["summary"].strip():
                    raise CommandError("invalid_selection", "每份采用材料需有已读原件、选用理由与纪要")
                used.add(ref)


class ArticleWriting(ArticleMaterials):
    def __init__(self, home, token, instances, *, child=None, locations=None, task=None):
        article = next(item["value"] for item in instances if item["type"] == "article-selection")
        super().__init__(home, token, [item["material_ref"] for item in article["materials"]], locations=locations, task=task)
        choices = [i["value"] for i in instances if i["type"] == "reference-choice"]
        scopes = [i["value"]["frontier_id"] for i in instances if i["type"] == "writing-frontier"]
        if len(choices) > 1 or len(scopes) > 1:
            raise CommandError("invalid_selection", "每版写作只能指定一个前沿和一次选择")
        scope = next(iter(scopes), None)
        self.turn = child["input_version"] if child else 0
        self.basis = (WritingBasis.resume(home, article, choices[0], child, scope) if choices
                      else WritingBasis.start(home, article, frontier=scope,
                                              task_id=child["task_id"] if child else None,
                                              child_id=child["child_id"] if child else None,
                                              locations=locations,
                                              read_frontier=(lambda frontier: self.library.view_frontier(frontier, token=token))
                                              if locations is not None else None))
        self.conflict = None
        self.topic = article["topic"]
        self.drafts = {}

    def context(self, event):
        action = event.get("action")
        if action == "read_material":
            return self.read_material(event)
        if action in ("writing_references", "open_example"):
            return self.basis.read(event)
        if action == "request_choice":
            self.conflict = self.basis.request_choice(event.get("codeIds"), self.turn)
            return {"instances":[self.conflict]}
        if action == "open_reference_report":
            report = self.library.open_report(event.get("referenceId"), token=self.token)
            if report["html"] is None:
                raise CommandError("report_unavailable", "参考报道原文暂不可用")
            return artifact_page(report["html"].encode("utf-8"), "text/html", event.get("offset", 0))
        if action != "stage_draft":
            raise CommandError("invalid_action", "未知的按篇写作操作")
        html, indices = event.get("html"), event.get("coveredIndices")
        if not isinstance(html, str) or not html.strip() or not isinstance(indices, list) or not indices:
            raise CommandError("invalid_draft", "草稿需要 HTML 原文和实际采用的材料")
        covered = []
        for index in indices:
            if type(index) is not int or not 0 <= index < len(self.refs):
                raise CommandError("invalid_draft", "草稿覆盖材料必须来自本篇选材单")
            ref = self.refs[index]
            if ref not in self.opened or ref in covered:
                raise CommandError("invalid_draft", "需打开实际采用的材料原件，每份材料仅列一次")
            covered.append(ref)
        self.basis.require_resolved()
        self.basis.require_consulted()
        operation = event.get("requestId")
        receipt = self.cache.put(html.encode("utf-8"), "text/html",
                                 operation_id=f"{self.basis.version_id}:{operation}" if operation else None)
        self.basis.bind_draft(receipt["cache_ref"])
        draft = {"topic":self.topic, "cache_ref":receipt["cache_ref"], "covered_materials":covered}
        self.drafts[draft["cache_ref"]] = draft
        return {"instances":[{"type":"article-draft", "value":draft}]}

    def validate(self, instances):
        if len(instances) == 1:
            item = instances[0]
            value = item["value"]
            if item == self.conflict:
                return
            self.basis.require_resolved()
            if item["type"] == "evidence-gap" and value["question"].strip():
                return
            if item["type"] == "article-draft" and self.drafts.get(value["cache_ref"]) == value:
                self.cache.read(value["cache_ref"])
                return
        raise CommandError("invalid_draft", "请返回本次写作缓存中的草稿，或向主代理明确说明证据缺口")
