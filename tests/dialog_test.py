"""Klin 0.6 tests use a separate local database and temporary checkpoints."""
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import ask
from dialog import Conversation
import dialog_data
from evaluate_dialog import metrics
import language as lang
import reviews

BUILD=Path(os.environ.get("KLIN_LANG_BIN",lang.ROOT/"build"))
BASE=Path("models/language-v5.bin")
MODEL=Path("models/language-v6.bin")
CANDIDATE=Path("models/language-v6-candidate.bin")


def reject(function,*args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError(f"Expected rejection by {function.__name__}")


def corpus():
    base,generated=dialog_data.dataset()
    rows=base+generated
    assert len(base)==240 and len(generated)==2960
    assert Counter(row[1] for row in rows)==dict(latn=960,cyrl=960,en=960,mixed=320)
    assert Counter(row[0] for row in rows)==dict.fromkeys(lang.INTENTS,400)
    phrases={r[3] for r in rows}
    assert len(phrases)==3200 and not phrases & dialog_data.held_out()
    assert len(lang.corpus("dialog-test"))==64
    return dialog_data.payload(base,generated)


def context(engine,folder):
    chat=Conversation(engine,workspace=folder)
    reject(chat.turn,"A na E4b?")
    first=chat.turn("Koliko ima slobodnih vlakana na B1b?")
    assert not first["continued"] and first["result"]["sections"]["B1b"]["free"]==2
    next_row=chat.turn("А на E4b?")
    assert next_row["continued"] and next_row["result"]["sections"]["E4b"]["reserved"]==12
    assert "резервисано" in next_row["answer"]
    reject(Conversation(engine,workspace=folder).turn,"A na E4b?")
    chat.turn("/reset")
    reject(chat.turn,"A na B1b?")
    chat.turn("Koji kablovi ulaze u spojnicu J1?")
    assert chat.turn("A J2?")["language"]=="latn"
    reject(chat.turn,"A CA?")
    chat.turn("Prati vlakno 501 iz CA preko T1a")
    path,=chat.turn("А влакно 49?")["result"]
    assert path["source"]=="CA" and path["hops"][-1]["fiber"]==145
    reject(chat.turn,"A vlakno 800?")
    reject(chat.turn,"A vlakno 15?")
    chat.turn("Koje putanje povezuju centrale CA i CB?")
    assert chat.turn("A koliko je slobodnih?")["result"]["free_paths"]==290
    assert chat.turn("A rezervna trasa?")["result"]["TRUNK-A"]["backup"]["length_m"]==9600
    chat.turn("What is the optical budget for PON-1?")
    result=chat.turn("What about PON-2?")
    assert result["language"]=="en" and result["result"]["margin_db"]==17.459
    reject(chat.turn,"A optički budžet za nepoznatog?")
    chat.turn("Koliko korisnika gubi servis prekidom kabla T1?")
    assert len(chat.turn("A TR01?")["result"]["affected"])==4
    reject(chat.turn,"A TR99?")
    reject(chat.turn,"/potvrdi")
    reject(chat.turn,"Rezerviši slobodna vlakna na B1b")
    reject(chat.turn,"/ispravi capacity")
    reject(chat.turn,"/potvrdi")
    assert not (folder/reviews.FILE).exists()
    print("PASS session context, typed replacements, reset and unsupported commands")


def train(folder,data):
    original=(folder/BASE).read_bytes()
    reject(lang.native,"train_dialog",b"S\nB0\tx\n",folder)
    reject(lang.native,"train_dialog",data+b"R1\tnew\n",folder)
    assert not (folder/MODEL).exists()
    print(lang.native("train_dialog",data,folder).decode(),end="")
    assert (folder/BASE).read_bytes()==original
    assert (folder/MODEL).read_bytes()==(lang.ROOT/MODEL).read_bytes()
    with patch.dict(os.environ,KLIN_LANG_BIN=str(BUILD/"debug")):
        reject(lang.native,"train_dialog",b"R"+data[1:],folder)
        assert lang.predict(["koliko je slobodnih vlakana"],folder,"v6")[0][0]=="capacity"
    assert not (folder/CANDIDATE).exists()
    print("PASS isolated v6 retraining, replay groups and v5 preservation")


def feedback(engine,folder):
    current=(folder/MODEL).read_bytes()
    chat=Conversation(engine,workspace=folder)
    question="Gde ima rezerve za TRUNK-A?"
    reject(chat.turn,question)
    reject(chat.turn,"/potvrdi")
    reject(reviews.learn,folder)
    result=chat.turn("/ispravi backup")
    assert result["manual"] and result["score"] is None
    assert result["result"]["TRUNK-A"]["backup"]["length_m"]==9600
    assert reviews.load(folder)==[]
    assert chat.turn("/potvrdi")["saved"] and not chat.turn("/potvrdi")["saved"]
    assert "TRUNK-B" in chat.turn("A za TRUNK-B?")["result"]
    assert reviews.load(folder)==[("backup","gde ima rezerve za")]
    reject(reviews.confirm,folder,"other","gde ima rezerve za")
    reject(reviews.confirm,folder,"other",lang.corpus("dialog-test")[0][3])
    reject(reviews.confirm,folder,"other",lang.corpus("train")[0][3])
    reject(reviews.confirm,folder,"backup","TRUNK-A")
    assert not (folder/CANDIDATE).exists()
    reviews.learn(folder)
    assert (folder/MODEL).read_bytes()==current and (folder/CANDIDATE).read_bytes()!=current
    candidate=Conversation(engine,model="candidate",workspace=folder)
    assert candidate.turn(question)["intent"]=="backup"
    reject(chat.turn,question)
    reject(chat.turn,"Obriši podatke za T1")
    chat.turn("/ispravi other")
    assert chat.turn("/potvrdi")["saved"]
    assert len(reviews.load(folder))==2
    (folder/CANDIDATE).write_bytes(current[:-1])
    reject(candidate.turn,question)
    (folder/MODEL).write_bytes((folder/BASE).read_bytes())
    reject(lang.predict,["koliko je slobodnih vlakana"],folder,"v6")
    print("PASS operator correction, confirmation, duplicate/conflict checks and isolated candidate")


def cli():
    run=subprocess.run([sys.executable,lang.ROOT/"tools/dialog.py","--json"],text=True,capture_output=True,
                       input="Prati vlakno 501 iz CA preko T1a\nA vlakno 49?\n/reset\nA vlakno 15?\n/exit\n",check=True)
    first,second,reset=map(json.loads,run.stdout.splitlines())
    assert not first["continued"] and second["continued"] and "answer" in reset
    assert "error" in json.loads(run.stderr)


if __name__=="__main__":
    payload=corpus()
    engine=ask.Questions(ask.EXAMPLE)
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        (folder/"models").mkdir()
        shutil.copy(lang.ROOT/BASE,folder/BASE)
        train(folder,payload)
        context(engine,folder)
        scores=metrics(engine,"v6","dialog-test",folder)
        print("dialog-test",dict(scores))
        assert scores["correct"]>=52 and scores["executed"]>=45 and scores["blocked"]==8 and not scores["wrong"]
        feedback(engine,folder)
    cli()
    print("PASS Klin ML 0.6")
