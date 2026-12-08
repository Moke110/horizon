import json
import sqlite3

from library.pedia.database import initialize_pedia
from library.pedia.collection_merge import begin_merge


def test_name_matches_are_queued_before_id_collision_remapping(tmp_path):
    src = tmp_path / "source.sqlite3"
    dst = tmp_path / "target.sqlite3"
    first, second, third = ("t-" + char * 32 for char in "abc")
    for path, entries in [(src, [(first, "Independent", []), (second, "Shared", []),
                                 (third, "Related", [first])]), (dst, [(first, "Existing", [])])]:
        with sqlite3.connect(path) as db:
            initialize_pedia(db)
            db.execute("CREATE TABLE library_identity(kind,identity)")
            db.execute("INSERT INTO library_identity VALUES('pedia',?)", (path.stem,))
            for key, title, relations in entries:
                aliases = [" shared "] if path == dst else []
                db.execute("INSERT INTO knowledge_cards VALUES(?,?)", (key, json.dumps(dict(
                    card_id=key,title=title,content="definition",aliases=aliases,relations=relations))))
                db.execute("INSERT INTO hpedia_identities VALUES(?,?)", (key[2:], "t"))
    before = src.read_bytes()
    with sqlite3.connect(dst) as db:
        session = begin_merge(db, src)
        rows = {r["title"]:r for (s,) in db.execute("SELECT result FROM knowledge_cards")
                for r in [json.loads(s)]}
    assert session["conflicts"] == [{"source":second,"target":first}]
    assert rows["Related"]["relations"] == [rows["Independent"]["card_id"]]
    assert rows["Independent"]["card_id"] != first
    assert rows["Related"]["card_id"] == third
    assert "Shared" not in rows
    assert src.read_bytes() == before

def test_confirm_replaces_both_ids_and_restores_pending_incoming_links(tmp_path):
    from library.pedia.collection_merge import confirm_pair
    src, dst = tmp_path / "source", tmp_path / "target"
    old, new, linked = ["t-" + c * 32 for c in "abc"]
    for path, cards in [(src, [(new, "Shared", []), (linked, "Other", [new])]),
                        (dst, [(old, "Shared", [])])]:
        with sqlite3.connect(path) as db:
            initialize_pedia(db)
            db.execute("CREATE TABLE library_identity(kind,identity)")
            db.execute("INSERT INTO library_identity VALUES('pedia',?)", (path.stem,))
            for key, title, refs in cards:
                db.execute("INSERT INTO knowledge_cards VALUES(?,?)", (key, json.dumps(dict(
                    card_id=key,title=title,content="body",relations=refs))))
    with sqlite3.connect(dst) as db:
        session = begin_merge(db, src)
        db.commit()
        db.execute("CREATE TRIGGER reject_replacement BEFORE INSERT ON knowledge_cards "
                   "WHEN NEW.card_id != '" + linked + "' BEGIN SELECT RAISE(ABORT,'blocked'); END")
        import pytest
        with pytest.raises(sqlite3.IntegrityError), db:
            confirm_pair(db, session, ["source"], {})
        assert {key for key, in db.execute("SELECT card_id FROM knowledge_cards")} == {old, linked}
        assert len(session["conflicts"]) == 1
        db.execute("DROP TRIGGER reject_replacement")
        session = confirm_pair(db, session, ["source"], {})
        rows = {k: json.loads(v) for k,v in db.execute("SELECT card_id,result FROM knowledge_cards")}
        merged, = set(rows) - {linked}
        assert merged not in (old, new)
        assert rows[linked]["relations"] == [merged]
        assert session["conflicts"] == []


def test_abandon_after_two_pairs_preserves_confirmed_edges_and_discards_unresolved_edges(tmp_path):
    from library.pedia.collection_merge import confirm_pair
    def key(n):
        return f"t-{n:032x}"
    src, dst = tmp_path / "src", tmp_path / "dst"
    for path, offset in ((src,10),(dst,20)):
        with sqlite3.connect(path) as db:
            initialize_pedia(db)
            db.execute("CREATE TABLE library_identity(kind,identity)")
            db.execute("INSERT INTO library_identity VALUES('pedia',?)", (path.stem,))
            for n in range(6):
                title = str(n) if n < 5 else path.stem
                identity = key(n + offset)
                refs = [key(offset + 5)] if n < 5 else [key(offset), key(offset+4)]
                db.execute("INSERT INTO knowledge_cards VALUES(?,?)", (identity,json.dumps(dict(
                    card_id=identity,title=title,content=path.stem+"\n\ncommon",relations=refs))))
    with sqlite3.connect(dst) as db:
        session = begin_merge(db, src)
        assert len(session["conflicts"]) == 5
        for i in range(2):
            session = confirm_pair(db,session,["source","target"], {"title":"Edited "+str(i)})
            db.commit()
        assert len(session["conflicts"]) == 3
    with sqlite3.connect(dst) as db:
        rows = {k:json.loads(v) for k,v in db.execute("SELECT card_id,result FROM knowledge_cards")}
        merged = next(k for k,v in rows.items() if v["title"] == "Edited 0")
        assert rows[merged]["content"] == "dst\n\ncommon\n\nsrc"
        assert set(rows[merged]["relations"]) == {key(15),key(25)}
        assert rows[key(15)]["relations"] == [merged]
        assert rows[key(25)]["relations"] == [merged,key(24)]
        assert all(key(n) not in rows for n in range(10,15))
        assert all(key(n) in rows for n in range(22,25))

def test_source_hardlink_to_target_rejected(tmp_path):
    import os
    import pytest
    from hostrun.agent_service import CommandError
    target = tmp_path / "target"
    with sqlite3.connect(target) as db:
        initialize_pedia(db)
        db.execute("CREATE TABLE library_identity(kind,identity)")
        db.execute("INSERT INTO library_identity VALUES('pedia','here')")
        db.commit()
        source = tmp_path / "alias"
        os.link(target, source)
        with pytest.raises(CommandError):
            begin_merge(db, source)


def test_frontier_progress_survives_import_and_replacement(tmp_path):
    from library.pedia.collection_merge import confirm_pair
    src, dst = tmp_path / "source", tmp_path / "target"
    for path, offset in [(src, 1), (dst, 3)]:
        with sqlite3.connect(path) as db:
            initialize_pedia(db)
            db.execute("CREATE TABLE library_identity(kind,identity)")
            db.execute("INSERT INTO library_identity VALUES('pedia',?)", (path.stem,))
            for i in range(2 if path == src else 1):
                key = f"f-{offset+i:032x}"
                title = "Shared" if i == 0 else "Independent"
                progress = dict(progress_id=str(i), frontier_id=key, content=path.stem)
                db.execute("INSERT INTO frontiers VALUES (?,?)", (key,json.dumps(dict(
                    frontier_id=key, question=title, description=title))))
                db.execute("INSERT INTO frontier_progress VALUES (?,?,?)", (str(i), key,json.dumps(progress)))
    with sqlite3.connect(dst) as db:
        session = begin_merge(db,src)
        confirm_pair(db,session,["target","source"],{})
    with sqlite3.connect(dst) as db:
        rows = db.execute("SELECT p.progress_id,p.frontier_id,p.result FROM frontier_progress p JOIN frontiers f ON f.frontier_id=p.frontier_id").fetchall()
    assert len(rows) == 3
    assert all((k, f) == (json.loads(v)["progress_id"], json.loads(v)["frontier_id"]) for k,f,v in rows)


def test_confirmation_preserves_inline_edges_across_namespaces_and_types(tmp_path):
    from library.pedia.collection_merge import confirm_pair
    src, dst = tmp_path / "source", tmp_path / "target"
    a,b,c,d,e,external = [f"t-{n:032x}" for n in range(6)]
    question = "q-" + "e"*32
    for path, cards in [(src, [(a,"first",f"[[term:{b}]]"), (b,"second","body")]),
                        (dst, [(c,"first","body"), (e,"untouched",f"[[term:{external}]]")])]:
        with sqlite3.connect(path) as db:
            initialize_pedia(db)
            db.execute("CREATE TABLE library_identity(kind,identity)")
            db.execute("INSERT INTO library_identity VALUES('pedia',?)", (path.stem,))
            for key,title,body in cards:
                db.execute("INSERT INTO knowledge_cards VALUES(?,?)",(key,json.dumps(dict(
                    card_id=key,title=title,content=body))))
            if path == dst:
                db.execute("INSERT INTO hpedia_questions VALUES(?,?)",(question,json.dumps(dict(
                    question_id=question,prompt="second",answer=f"[[term:{c}]]"))))
    with sqlite3.connect(dst) as db:
        session=confirm_pair(db,begin_merge(db,src),["target"],{})
        session=confirm_pair(db,session,["target"],{})
        rows={k:json.loads(v) for k,v in db.execute("SELECT card_id,result FROM knowledge_cards")}
        assert rows[e]["content"] == f"[[term:{external}]]"
        assert rows[session["mapping"][a]]["relations"] == [session["mapping"][b]]
        result=json.loads(db.execute("SELECT result FROM hpedia_questions").fetchone()[0])
        assert result["term_ids"] == [session["mapping"][a]]
