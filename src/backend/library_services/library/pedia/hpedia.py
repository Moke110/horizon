"""Store Hpedia questions and their explicit Dictionary references."""

import json
import re
from library.pedia.database import pedia_execute, pedia_executemany
from library.pedia.hpedia_identity import allocate, import_version, mark_deleted
from library.pedia.writing import SOURCE_SECTION, validate_qna

from hostrun.agent_service import CommandError
from hostrun.library_tags import new_test_tags
from hostrun.convergence import attributes, compatibility_state, validate


_TERM_LINK = re.compile(r"\[\[term:([^\[\]\s]+)\]\]")
_RETIRED_THEME_TABLES = ("knowledge_themes", "knowledge_theme_operations", "knowledge_theme_events")


def initialize_database(db):
    db.execute("CREATE TABLE IF NOT EXISTS hpedia_questions(question_id TEXT PRIMARY KEY, result TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS hpedia_term_references(
        question_id TEXT NOT NULL, term_id TEXT NOT NULL, PRIMARY KEY(question_id, term_id))""")
    db.execute("""CREATE INDEX IF NOT EXISTS hpedia_references_by_term
        ON hpedia_term_references(term_id)""")


def migrate_legacy_themes(db):
    """Cut over once on the same transaction as the new desktop schema."""
    initialize_database(db)
    db.execute("CREATE TABLE IF NOT EXISTS hpedia_migrations(name TEXT PRIMARY KEY)")
    applied = db.execute("INSERT OR IGNORE INTO hpedia_migrations VALUES('retire_themes')").rowcount
    if not applied:
        return
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    for table in _RETIRED_THEME_TABLES:
        if table in tables:
            db.execute(f"DELETE FROM {table}")
    if "keeper_proposals" in tables:
        db.execute("""UPDATE keeper_proposals SET result=json_set(result,'$.status','cancelled')
            WHERE json_extract(result,'$.status') IN ('pending','revising','returned')
              AND EXISTS(SELECT 1 FROM json_each(result,'$.changes')
                         WHERE json_extract(value,'$.kind')='theme')""")


def check_term_removal(db, term_id):
    exists = pedia_execute(db, """SELECT 1 FROM {pedia}.sqlite_schema
        WHERE type='table' AND name='hpedia_term_references'""").fetchone()
    if exists and pedia_execute(db, "SELECT 1 FROM {pedia}.hpedia_term_references WHERE term_id=? LIMIT 1",
                             (term_id,)).fetchone():
        raise CommandError("term_referenced", "请先移除百科中对该术语的引用")


def read(db, question_id):
    if not isinstance(question_id, str) or not question_id:
        raise CommandError("invalid_question", "需要百科问题标识")
    row = pedia_execute(db, "SELECT result FROM {pedia}.hpedia_questions WHERE question_id=?", (question_id,)).fetchone()
    if row is None:
        raise CommandError("not_found", "百科问题不存在")
    question = json.loads(row[0])
    return _project(question)


def _project(question):
    term_ids = dict.fromkeys([*question.get("term_ids", []), *referenced_terms(question["prompt"], question["answer"])])
    return {**question, **attributes(question), "kind": "qna", "question": question["prompt"],
            "term_ids": list(term_ids)}


def referenced_terms(*texts):
    return list(dict.fromkeys(term for text in texts for term in _TERM_LINK.findall(text)))


def plain_question_text(text, title_for_term):
    """Render old inline references as ordinary text."""
    return _TERM_LINK.sub(lambda match: title_for_term(match[1]), text)


def list_questions(db):
    rows = pedia_execute(db, "SELECT result FROM {pedia}.hpedia_questions ORDER BY rowid DESC").fetchall()
    questions = [json.loads(encoded) for (encoded,) in rows]
    return [_project(question) for question in questions]


def _text(value, label, *, preserve=False):
    if not isinstance(value, str) or not value.strip() or len(value.encode("utf-8")) > 24000:
        raise CommandError("invalid_question", f"{label}必填且最多 24000 字节")
    if not preserve and "[[question:" in value.casefold():
        raise CommandError("invalid_question", "只有白板可以链接百科问题")
    return value if preserve else value.strip()


def _question_terms(command, question, prompt, answer):
    if "term_ids" in command:
        ids = command["term_ids"]
        if not isinstance(ids, list) or any(not isinstance(term_id, str) or not term_id.strip()
                                             for term_id in ids):
            raise CommandError("invalid_question", "术语引用必须为有效标识的列表")
        return list(dict.fromkeys(ids))
    supplied_links = referenced_terms(command.get("question", command.get("prompt", "")), command.get("answer", ""))
    return referenced_terms(prompt, answer) if supplied_links else question.get("term_ids", referenced_terms(prompt, answer))


def apply(db, action, command, *, read_term, check_question_lock, now, import_id=None,
          preserve_historical_content=False):
    if type(command.get("schema_version")) is not int or command["schema_version"] != 1:
        raise CommandError("unsupported_schema", "需使用版本 1 的百科问题命令")
    if action == "create":
        question = {"question_id": allocate(db, "q", import_id), "version": import_version(db, import_id) - 1, "created_at": int(now), **new_test_tags(command)}
    else:
        question = read(db, command.get("question_id"))
        check_question_lock(question["question_id"])
        if type(command.get("expected_version")) is not int or command["expected_version"] != question["version"]:
            raise CommandError("version_conflict", "百科问题已更新，请重新打开")
    identity = question["question_id"]
    pedia_execute(db, "DELETE FROM {pedia}.hpedia_term_references WHERE question_id=?", (identity,))
    if action == "delete":
        mark_deleted(db, identity, question["version"] + 1)
        pedia_execute(db, "DELETE FROM {pedia}.hpedia_questions WHERE question_id=?", (identity,))
        return {**question, "status": "deleted"}
    prompt = _text(command.get("question", command.get("prompt", question.get("prompt"))), "题干",
                   preserve=preserve_historical_content)
    previous_answer = question.get("answer")
    input_answer = command.get("answer", previous_answer)
    answer_changed = input_answer != previous_answer
    answer = (_text(input_answer, "解答", preserve=preserve_historical_content)
              if answer_changed or action == "create" else previous_answer)
    term_ids = _question_terms(command, question, prompt, answer)
    if not term_ids:
        raise CommandError("invalid_question", "问答需关联至少一个有效术语")
    term_titles = {}
    for term_id in term_ids:
        try:
            term = read_term(term_id)
        except CommandError as error:
            raise CommandError("invalid_question", "引用的词典术语不存在") from error
        if term["status"] != "active":
            raise CommandError("invalid_question", "只可引用有效的词典术语")
        term_titles[term_id] = term["title"]

    def title_for_term(term_id):
        if term_id in term_titles:
            return term_titles[term_id]
        try:
            return read_term(term_id)["title"]
        except CommandError:
            return term_id

    if not preserve_historical_content:
        prompt = _text(plain_question_text(prompt, title_for_term), "题干")
        if answer_changed or action == "create":
            answer = _text(plain_question_text(answer, title_for_term), "解答")
            validate_qna({"answer": answer}, question)
            old_sources = SOURCE_SECTION.search(previous_answer or "")
            if old_sources is not None:
                question["legacy_sources"] = previous_answer[old_sources.start():]
        elif term_ids != question.get("term_ids", []) and referenced_terms(answer):
            # An intentional relation edit must not reintroduce removed IDs from old inline markup.
            answer = plain_question_text(answer, title_for_term)
    if preserve_historical_content and "legacy_sources" in command:
        sources = command["legacy_sources"]
        if not isinstance(sources, str) or len(sources.encode("utf-8")) > 24000:
            raise CommandError("invalid_question", "历史资料来源格式无效。")
        question["legacy_sources"] = sources
    question.update(version=question["version"] + 1, updated_at=int(now),
                    prompt=prompt, question=prompt, kind="qna", answer=answer, term_ids=term_ids)
    question.update(attributes(question, command))
    if "validity" in command or "tracked" in command:
        question["convergence"] = compatibility_state(question)
    elif "convergence" in command:
        question["convergence"] = validate(command["convergence"])
    pedia_execute(db, """INSERT INTO {pedia}.hpedia_questions VALUES(?,?)
        ON CONFLICT(question_id) DO UPDATE SET result=excluded.result""",
               (identity, json.dumps(question)))
    pedia_executemany(db, "INSERT INTO {pedia}.hpedia_term_references VALUES(?,?)",
                   [(identity, term_id) for term_id in term_ids])
    return question
