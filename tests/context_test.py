"""Klin ML 0.8 integration checks. Writes go to a temporary workspace."""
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
from assistant import Assistant
import context_data as data
from evaluate_dialog import metrics
import geo
import language as lang
import reference
import reviews

BUILD=Path(os.environ.get("KLIN_LANG_BIN",lang.ROOT/"build")).resolve()
MODEL=Path("models/language-v8.bin")
CANDIDATE=Path("models/language-v8-candidate.bin")
LONG="I need to know how many fibers are still free on section B1b according to our current records"


def reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"Unexpected success for {fn.__name__}")


def corpus():
    rows=data.dataset()
    assert len(rows)==len({row[3] for row in rows})==6400
    assert all(lang.canonical(lang.words(raw))==n and len(n.encode())<=256 for _,_,raw,n in rows)
    assert not {row[3] for row in rows} & data.held_out()
    assert sum(len(row[3].split())>11 for row in rows)==1313
    for label in lang.INTENTS:
        assert Counter(g for k,g,_,_ in rows if k==label)==data.QUOTAS
    test=lang.corpus(data.TEST)
    assert all(11<len(n.split())<=23 for _,_,_,n in test)
    assert Counter(g for _,g,_,_ in test)==dict(en=28,latn=4,cyrl=4,mixed=4)
    assert Counter(k for k,_,_,_ in test)==dict.fromkeys(lang.INTENTS,5)
    print("PASS English-first distribution, unique training questions and held-out long questions")


def native(folder):
    model=folder/MODEL
    maximum=" ".join(["fiber"]*23)
    too_long=maximum+" extra"
    for build in (BUILD,BUILD/"debug"):
        with patch.dict(os.environ,KLIN_LANG_BIN=str(build)):
            for text in ("","Which fibre?","Ћирилица, čćđšž, J1 → Ж1"):
                assert lang.decode(lang.encode(text,folder,"v8"),folder,"v8")==text
            assert len(lang.predict([maximum],folder,"v8"))==1
            reject(lang.predict,[too_long],folder,"v8")
            reject(lang.predict,[maximum],folder,"v7")
            for bad in (b"8",b"8"+too_long.encode(),b"8"+b"a"*257,b"y768"):
                reject(lang.native,"language_cli",bad,folder)
    reject(lang.native,"train_context",b"T\n1\tinvalid\tinvalid\n",folder)
    reject(lang.native,"train_context",b"R\n0\tinvalid\n",folder)
    original=model.read_bytes()
    assert original==(lang.ROOT/MODEL).read_bytes() and len(original)==136987
    for damaged in (original[:-1],original[:-1]+bytes([original[-1]^1]),(folder/"models/language-v7.bin").read_bytes()):
        model.write_bytes(damaged)
        reject(lang.predict,["show routes"],folder,"v8")
    model.write_bytes(original)
    print("PASS native bounds, Unicode round trips, invalid training records and checkpoint rejection")


def topology(folder):
    source=folder/"topology"
    shutil.copytree(lang.ROOT/"examples/ndff",source)
    nodes,sections,_=geo.load(source)
    assert all(not s["coords"] and not s["estimated"] for s in sections.values())
    reject(geo.inventory,nodes,sections)
    net=ask.Questions(source).net
    for a,b,section,slot,meters in (("N1","N2","S1",1,411000),("N2","N3","S2",2,148000),("N3","N1","S3",2,301000)):
        route,=net.query("trace",[a,section,slot])
        assert route["destination"]==b and route["length_m"]==meters
        assert len(route["hops"])==2 and route["hops"][0]["end"]=="H1"
    file=source/"routes.csv"
    file.write_text(file.read_text().replace("411000","411001"))
    reject(reference.verify,source)
    file=source/"sections.csv"
    file.write_text(file.read_text().replace("282000",""))
    reject(geo.load,source)
    print("PASS trace, reference mismatch and topology without coordinates")


def chat_and_learn(folder,engine):
    chat=Assistant(engine,workspace=folder)
    first=chat.turn(LONG)
    assert first["model"]==first["classifier"]=="v8" and first["language"]=="en"
    assert first["result"]["sections"]["B1b"]["free"]==2
    assert chat.turn("What about E4b?")["result"]["sections"]["E4b"]["free"]==0
    assert chat.turn("Koji kablovi ulaze u spojnicu J1?")["language"]=="latn"
    assert chat.turn("Колико има слободних влакана на B1b?")["language"]=="cyrl"
    assert chat.turn("Trace fiber 501 from CA through T1a")["result"][0]["destination"]=="CB"
    assert chat.turn("And fibre 49?")["result"][0]["hops"][-1]["fiber"]==145
    reject(chat.turn,"Reserve a free fiber on B1b for our new customer starting next week")
    reject(chat.turn,"/correct capacity")
    reject(chat.turn,"/confirm")
    reject(chat.turn," ".join(["fiber"]*24)+" on B1b")
    reject(chat.turn,"What about E4b?")
    reject(data.learn,folder)
    for split in ("english-test",data.TEST):
        label,_,_,phrase=lang.corpus(split)[0]
        reject(data.confirm,folder,label,phrase)
    assert not (folder/data.REVIEWS).exists()
    chat.turn(LONG)
    assert chat.turn("/correct capacity")["manual"]
    text=chat.turn("/review")["answer"]
    assert "B1b" not in text and "i need to know" in text and len(chat.pending.phrase.split())>11
    assert chat.turn("/confirm")["saved"] and not chat.turn("/confirm")["saved"]
    assert not (folder/reviews.FILE).exists()
    data.learn(folder)
    assert (folder/MODEL).read_bytes()==(lang.ROOT/MODEL).read_bytes()
    assert (folder/CANDIDATE).read_bytes()!=(folder/MODEL).read_bytes()
    assert Assistant(engine,model="v8-candidate",workspace=folder).turn(LONG)["intent"]=="capacity"
    (folder/CANDIDATE).write_bytes(b"broken")
    reject(lang.predict,["show routes"],folder,"v8-candidate")
    print("PASS conversation, explicit review, test exclusion, isolated candidate and preserved base model")


def evaluation(engine,folder):
    for split,minimum,english,executed,blocked in (("dialog-test",54,15,54,8),("english-test",77,54,69,10),(data.TEST,35,25,31,5)):
        s=metrics(engine,"v8",split,folder)
        assert s["correct"]>=minimum and s["en"]>=english,s
        assert s["wrong"]==0 and s["executed"]>=executed and s["blocked"]==blocked,s
    cmd=[sys.executable,lang.ROOT/"tools/assistant.py","--json",LONG]
    answer=json.loads(subprocess.check_output(cmd))
    assert answer["model"]=="v8" and answer["intent"]=="capacity"
    print("PASS three evaluation sets and default CLI")


if __name__=="__main__":
    corpus()
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        (folder/"models").mkdir()
        for file in ("language-v6.bin","language-v7.bin","language-v8.bin","reply-v7.bin"):
            shutil.copy(lang.ROOT/"models"/file,folder/"models")
        native(folder)
        topology(folder)
        engine=ask.Questions(ask.EXAMPLE)
        evaluation(engine,folder)
        chat_and_learn(folder,engine)
    print("PASS Klin ML 0.8")
