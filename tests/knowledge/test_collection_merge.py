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
