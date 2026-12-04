import json

import pytest

from common import stable_id
from hostrun import cli
from hostrun.base import save_base_config
from library.base import LibraryBaseError
from library.offline import JsonBase
from tests.conftest import cli_locations


@pytest.fixture
def legacy_feedback_base(offline_home):
    base=JsonBase(offline_home / "library" / "offline-base.json")
    fields={
        "questions":["问题 ID","推送 ID","类型","状态","提议快照","创建时间"],
        "submissions":["反馈 ID","问题 ID","答案","处理状态","提交时间"],
        "corrections":["更正 ID","问题 ID","原因","状态","提交时间"],
    }
    tables={key:base.create_table(key,[{"name":name} for name in names]) for key,names in fields.items()}
    save_base_config(offline_home, {"base_token":"synthetic", "tables":{**tables,"cards":"tblcards"}})
    stamp="2026-10-22T08:00:00+08:00"
    question="q_reading_1_rating"
    base.create(tables["questions"], [
        {"问题 ID":question,"推送 ID":"Reading-1","类型":"rating","状态":"已处理","提议快照":"[]","创建时间":stamp},
        {"问题 ID":"custom","推送 ID":"","类型":"manual","状态":"保留","提议快照":"[]","创建时间":stamp},
    ])
    base.create(tables["submissions"], [
        {"反馈 ID":f"fb_01_{stable_id('s',question,'great||')}", "问题 ID":question, "答案":'{"verdict":"great"}',
         "处理状态":"已处理","提交时间":stamp},
        {"反馈 ID":"","问题 ID":question,"答案":'{"verdict":"ok"}',"处理状态":"待处理","提交时间":stamp},
        {"反馈 ID":"manual","问题 ID":"custom","答案":"Archived note","处理状态":"保留","提交时间":stamp},
    ])
    base.create(tables["corrections"], [
        {"更正 ID":stable_id("fix",question,stamp),"问题 ID":question,"原因":"旧评分修正","状态":"待处理","提交时间":stamp},
        {"更正 ID":"custom","问题 ID":"custom","原因":"Retain my record","状态":"保留","提交时间":stamp},
    ])
    base.create("tblcards", [{"卡片 ID":"formal","标题":"正式知识条目"}])
    return offline_home, base.path, tables


def test_retire_feedback_previews_then_deletes_only_identified_rows(legacy_feedback_base,capsys):
    home, path, tables=legacy_feedback_base
    argv=[*cli_locations(home),"--offline","install","retire-feedback"]
    before=path.read_bytes()
    assert cli.main(argv)==0
    preview=json.loads(capsys.readouterr().out)
    assert preview["dry_run"]
    assert preview["matched"]=={"questions":1,"submissions":2,"corrections":1}
    assert path.read_bytes()==before

    for expected in (preview["matched"], {"questions":0,"submissions":0,"corrections":0}):
        assert cli.main([*argv,"--apply"])==0
        result=json.loads(capsys.readouterr().out)
        assert result["deleted"]==expected
        assert result["preserved"]==dict.fromkeys(tables,1)
        stored=JsonBase(path)
        assert [row["fields"] for row in stored.list("tblcards")]==[{"卡片 ID":"formal","标题":"正式知识条目"}]
        assert set(tables.values()).issubset({table["id"] for table in stored.list_tables()})


def test_retire_feedback_refuses_a_table_also_configured_as_knowledge(legacy_feedback_base,capsys):
    home, path, tables=legacy_feedback_base
    save_base_config(home, {"base_token":"synthetic","tables":{**tables,"cards":tables["questions"]}})
    before=path.read_bytes()
    assert cli.main([*cli_locations(home),"--offline","install","retire-feedback","--apply"])==1
    assert "shared" in capsys.readouterr().err.lower()
    assert path.read_bytes()==before


def test_interrupted_remote_cleanup_retries_without_losing_question_provenance(legacy_feedback_base,capsys,monkeypatch):
    home, path, tables=legacy_feedback_base
    argv=[*cli_locations(home),"--offline","install","retire-feedback","--apply"]
    original=JsonBase.delete

    def interrupt_after_one_submission(base, table, ids):
        if table==tables["submissions"]:
            original(base,table,ids[:1])
            raise LibraryBaseError("fixture disconnect")
        return original(base,table,ids)

    with monkeypatch.context() as patch:
        patch.setattr(JsonBase,"delete",interrupt_after_one_submission)
        assert cli.main(argv)==1
        assert "rerun" in capsys.readouterr().err
    assert len(JsonBase(path).list(tables["questions"]))==2
    assert cli.main(argv)==0
    assert json.loads(capsys.readouterr().out)["deleted"]=={"questions":1,"submissions":1,"corrections":1}
