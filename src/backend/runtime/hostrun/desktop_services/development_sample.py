"""Fictional, repeatable material and conversation examples for the development desktop."""
from pathlib import Path

from automation import agent_scheduling
from hostrun.agent_service import AgentService
from hostrun.domain_operations import ArchiveOperations, KnowledgeOperations
from library.locations import LibraryLocations
from library.pedia.knowledge_cards import KnowledgeCardService


class SampleArchive(ArchiveOperations):
    """Supply the fictional station's saved webpage without a network dependency."""
    def download_source(self, url, *, token):
        if url != "https://station.example.invalid/tide":
            raise ValueError("Unexpected sample address")
        return self.cache_source("<p>海岬站虚构潮位记录：甲湾 2.4 米。</p>".encode(),
                                 "text/html", token=token)


def prepare_sample(project: Path):
    marker = project / "sample-v1.ready"
    if marker.is_file():
        return
    home = project / "runtime"
    originals = project / "originals"
    originals.mkdir(parents=True, exist_ok=True)
    token = "sample-fixture"
    locations = LibraryLocations(project)
    for kind in ("archive", "pedia"):
        locations.current(kind)
    cards = KnowledgeCardService(home, token=token, locations=locations)
    archive = SampleArchive(cards, token=token, locations=locations)
    knowledge = KnowledgeOperations(cards, token=token, locations=locations)
    gui = {"token": token, "origin": "gui"}

    def confirm(owner, operation):
        receipt = owner.decide(operation, "confirm", **gui)
        if receipt["status"] != "confirmed":
            raise ValueError(receipt.get("error") or receipt["status"])
        return receipt["results"][0]

    materials = []
    for name, title, judgment in [("log", "海岬站现场札记", "trusted"),
                                 ("chart", "甲湾旧航图", "questionable")]:
        path = originals / (name + ".html")
        path.write_text(f"<h1>{title}</h1><p>虚构样例：甲湾潮位观测。</p>", encoding="utf-8")
        archive.request_document_file(str(path), {"operation_id": name, "title": title,
                                    "summary": "记录海岬站观测条件", "judgment": judgment}, **gui)
        materials.append(confirm(archive, name))
    for kind, title, content, judgment in [
        ("web", "海岬站潮位表", "https://station.example.invalid/tide", "questionable"),
        ("text", "旧校准说明", "甲湾曾使用旧标尺。\n此说明已弃用。", "retired"),
    ]:
        archive.request_content_material({"operation_id": kind, "title": title, "summary": title,
                                       "source_kind": kind, "content": content, "judgment": judgment}, token=token)
        materials.append(confirm(archive, kind))

    terms = []
    for index, (title, meaning) in enumerate([
        ("甲湾标尺", "海岬站用于读取水位的虚构标尺。"),
        ("静潮窗", "甲湾潮流最弱的一段时间。"),
        ("回流带", "海岬站外湾的反向水流区域。"),
    ]):
        terms.append(cards.create({"schema_version": 1, "operation_id": f"term-{index}",
                                  "title": title, "content": meaning, "tracked": True}, token=token))
    term = terms[0]["card_id"]
    knowledge.request_question("create", {"schema_version": 1, "operation_id": "question", "prompt": "甲湾读数怎样校准？",
                           "answer": f"对照 [[term:{term}]] 与海岬站现场札记。", "tracked": True}, **gui)
    confirm(knowledge, "question")
    knowledge.request_frontier("create", {"schema_version": 1, "operation_id": "frontier",
                           "question": "静潮窗会改变甲湾读数吗？",
                           "description": "比较静潮窗内外的甲湾读数，关注观测时段对差值的影响。"}, **gui)
    frontier = confirm(knowledge, "frontier")["frontier_id"]
    knowledge.request_progress("create", {"schema_version": 1, "operation_id": "progress", "frontier_id": frontier,
                           "content": "第一组读数已整理。", "source_ids": [materials[0]["source_id"]]}, **gui)
    confirm(knowledge, "progress")
    service = AgentService(home, token=token)
    agent_scheduling.command(service, {"schema_version": 1, "operation_id": "timer", "title": "复核海岬站读数",
                             "scope": f"跟踪前沿 {frontier}", "scope_kind": "main_task", "action": "pause",
                             "interval_seconds": 86400, "next_at": 0}, token=token)
    chat = service.create_task({"schema_version": 1, "operation_id": "chat", "title": "海岬站观测"}, token=token)
    message = service.append_message({"schema_version": 1, "operation_id": "ask", "task_id": chat["task_id"],
                           "expected_version": 1, "role": "You", "text": "海岬站的虚构观测资料有哪些？"}, token=token)
    service.append_message({"schema_version": 1, "operation_id": "reply", "task_id": chat["task_id"],
                           "expected_version": message["version"], "role": "Horizon",
                           "text": f"现场札记 {materials[0]['horizon_id']} 与潮位表记录了甲湾条件。"}, token=token)
    service.create_task({"schema_version": 1, "operation_id": "empty", "title": "新会话"}, token=token)
    # Leave a matching original available for the manual reconnect exercise.
    (originals / "chart.html").replace(originals / "recovered-chart.html")
    marker.touch()
