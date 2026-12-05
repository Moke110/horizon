"""Read-only Librarian comparison of one assigned Archive report against Hpedia."""
from html.parser import HTMLParser

from hostrun.agent_service import CommandError
from library.pedia.knowledge_cards import KnowledgeCardService
from hostrun.domain_operations import KnowledgeOperations, ArchiveOperations


class VisibleReportText(HTMLParser):
    blocks = {"article", "section", "p", "div", "br", "li", "td", "tr",
              "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"}
    hidden = {"head", "style", "script", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.depth += 1
        elif not self.depth and tag in self.blocks:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in self.hidden:
            self.depth = max(0, self.depth - 1)
        elif not self.depth and tag in self.blocks:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.depth:
            self.parts.append(data)


class Reconciliation:
    def __init__(self, home, token, instances, *, locations=None):
        requests = [item["value"] for item in instances if item["type"] == "report-reconciliation-request"]
        if len(requests) != 1:
            raise CommandError("invalid_assignment", "每次核对需要一篇指定报道")
        self.report_id = requests[0]["report_id"]
        cards = KnowledgeCardService(home, token=token, locations=locations)
        self.archive = ArchiveOperations(cards, token=token, locations=locations)
        self.knowledge = KnowledgeOperations(cards, token=token, locations=locations)
        self.token = token
        self.text = None
        self.candidates = []
        self.seen_text = set()
        self.seen_candidates = set()

    def _load(self):
        original = self.archive.open_report(self.report_id, token=self.token)
        if not original["html"]:
            raise CommandError("report_unavailable", "指定报道原文不可用")
        reader = VisibleReportText()
        reader.feed(original["html"])
        reader.close()
        text = " ".join("".join(reader.parts).split())
        if not text:
            raise CommandError("report_unavailable", "指定报道没有可核对的正文")
        questions, frontiers = self.knowledge.reconciliation_candidates(token=self.token)
        candidates = [
            {"kind":"question","id":q["question_id"],"question":q["prompt"],"context":q["answer"]}
            for q in questions if q.get("status") != "deleted"
        ]
        candidates.extend(
            {"kind":"frontier","id":f["frontier_id"],"question":f["question"],"context":f["description"]}
            for f in frontiers if f["status"] != "deleted")
        self.text, self.candidates = text, candidates

    def context(self, params):
        if self.text is None:
            self._load()
        text_page = params.get("textPage", 0)
        candidate_page = params.get("candidatePage", 0)
        text_pages = (len(self.text) + 11999) // 12000
        candidate_pages = max(1, (len(self.candidates) + 9) // 10)
        if (type(text_page) is not int or not 0 <= text_page < text_pages or
                type(candidate_page) is not int or not 0 <= candidate_page < candidate_pages):
            raise CommandError("invalid_page", "无效的原文或百科候选页码")
        self.seen_text.add(text_page)
        self.seen_candidates.add(candidate_page)
        return {"report_id":self.report_id, "text":self.text[text_page*12000:(text_page+1)*12000],
                "text_page":text_page, "text_pages":text_pages,
                "candidates":self.candidates[candidate_page*10:(candidate_page+1)*10],
                "candidate_page":candidate_page,"candidate_pages":candidate_pages}

    def validate(self, instances):
        if self.text is None or not self.seen_text:
            raise CommandError("unread_report", "请先读取指定报道和百科候选")
        if len(instances) != 1 or instances[0].get("type") != "report-reconciliation":
            raise CommandError("invalid_return", "需要一份结构化报道核对结果")
        value = instances[0]["value"]
        rows = value["matches"]
        if value["report_id"] != self.report_id or value["outcome"] != ("matched" if rows else "no_match"):
            raise CommandError("invalid_return", "核对状态或报道 ID 与指派不符")
        if not rows and (len(self.seen_text)*12000 < len(self.text) or
                         len(self.seen_candidates)*10 < len(self.candidates)):
            raise CommandError("incomplete_comparison", "确认无匹配前请读完指定报道和百科候选")
        available = {(row["kind"],row["id"]) for row in self.candidates}
        for row in rows:
            if ((row["kind"],row["id"]) not in available or not row["finding"].strip()
                    or not row["quote"].strip() or row["quote"] not in self.text):
                raise CommandError("invalid_evidence", "核对结果需要既有问题或前沿、报道原文引句和对应解答或进展")
