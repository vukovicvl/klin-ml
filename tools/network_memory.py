"""Opt-in, per-network query bookmarks. Recompute facts on each recall."""
from contextlib import closing
import hashlib
import json
import re
import sqlite3

from language import INTENTS, check

FILE="local/network-memory.sqlite3"


def fingerprint(network):
    # Order and provenance matter. Reused local IDs on a different graph must
    # never point a saved question at a different set of endpoints.
    content=json.dumps([network.nodes,network.sections,network.links],sort_keys=True)
    return hashlib.sha256(content.encode()).hexdigest()


def command(workspace,engine,action,name="",intent=None,slots=()):
    source=hashlib.sha256(str(engine.source.resolve()).encode()).hexdigest()
    if action!="memory":
        check(re.fullmatch(r"[\w-]{1,48}",name),"Use a name of 1–48 letters, digits, underscores or hyphens.")
    file=workspace/FILE
    if action=="remember":
        check(intent in INTENTS[:-1] and slots,"Run a successful query before saving it.")
        file.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    elif not file.exists():
        check(action=="memory","No saved query with that name for this network.")
        return []
    with closing(sqlite3.connect(file)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS bookmarks (
            network TEXT, name TEXT, topology TEXT, intent TEXT, slots TEXT,
            PRIMARY KEY(network,name))""")
        if action=="memory":
            return [row[0] for row in db.execute(
                "SELECT name FROM bookmarks WHERE network=? ORDER BY name",(source,))]
        db.execute("BEGIN IMMEDIATE")
        found=db.execute("SELECT topology,intent,slots FROM bookmarks WHERE network=? AND name=?",
                         (source,name)).fetchone()
        if action=="remember":
            check(not found,"That name is in use. Choose another or use /forget first.")
            db.execute("INSERT INTO bookmarks VALUES (?,?,?,?,?)",
                       (source,name,fingerprint(engine.net),intent,json.dumps(slots)))
            return
        check(found,"No saved query with that name for this network.")
        if action=="forget":
            db.execute("DELETE FROM bookmarks WHERE network=? AND name=?",(source,name))
            return
        check(action=="recall" and found[0]==fingerprint(engine.net),
              "Network topology has changed. Check the objects and run a new query.")
        label=found[1]
        check(label in INTENTS[:-1],"Unknown saved operation.")
        return label,tuple((k,v) for k,v in json.loads(found[2]))
