"""Local, explicit intent reviews. No conversation or GIS results are logged."""
import sqlite3
from contextlib import closing
from pathlib import Path

import dialog_data
from language import INTENTS, ROOT, canonical, check, words

FILE = Path("local/intent-reviews.sqlite3")


def validate(label,phrase,held,limit=11):
    check(label in INTENTS and isinstance(phrase,str) and 0<len(phrase.split())<=limit and len(phrase.encode())<=256
          and canonical(words(phrase))==phrase,"Invalid review.")
    check(phrase not in held,"This evaluation question cannot be used for training.")


def confirm(workspace,label,phrase,dataset=dialog_data.dataset,held_out=dialog_data.held_out,*,path=FILE,limit=11):
    validate(label,phrase,held_out(),limit)
    dialog_data.validate_labels(*dataset(),[(label,phrase)])
    file=workspace/path
    file.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with closing(sqlite3.connect(file)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS confirmed (phrase TEXT PRIMARY KEY, label TEXT NOT NULL)")
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT label FROM confirmed WHERE phrase=?",(phrase,)).fetchone()
        if row:
            check(row[0]==label,"A different intent is already confirmed for this wording.")
            return False
        count=db.execute("SELECT COUNT(*) FROM confirmed").fetchone()[0]
        check(count<dialog_data.MAX_REVIEWS,"The review dataset is full.")
        db.execute("INSERT INTO confirmed VALUES (?,?)",(phrase,label))
    return True


def load(workspace,held_out=dialog_data.held_out,*,path=FILE,limit=11):
    file=workspace/path
    if not file.is_file():
        return []
    with closing(sqlite3.connect(file.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        rows=db.execute("SELECT label,phrase FROM confirmed ORDER BY phrase").fetchall()
    held=held_out()
    for label,phrase in rows:
        validate(label,phrase,held,limit)
    return rows


def learn(workspace=ROOT):
    rows=load(workspace)
    check(rows,"Nema potvrđenih primera. U razgovoru proveri odgovor i unesi /potvrdi.")
    rows.sort(key=lambda row:dialog_data.ranking(row[1]))
    dialog_data.train(workspace,rows)


if __name__=="__main__":
    try:
        learn()
    except (OSError,sqlite3.Error,ValueError) as error:
        raise SystemExit(f"Klin | {error}")
