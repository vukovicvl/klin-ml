"""ML 0.7 regression tests. All adaptation, memory and retraining stay in a sandbox."""
from collections import Counter
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import ask
from assistant import Assistant as NetworkAssistant
import closure_graph as graph
import english_data
from evaluate_dialog import metrics
import language as lang
import network_memory
import reviews

BUILD=Path(os.environ.get("KLIN_LANG_BIN",lang.ROOT/"build"))
Assistant=partial(NetworkAssistant,model="v7")
MODEL=Path("models/language-v7.bin")
REPLY=Path("models/reply-v7.bin")
CANDIDATE=Path("models/language-v7-candidate.bin")


def reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"Unexpected success for {fn.__name__}")


def training(folder):
    base,additional=english_data.dataset()
    rows=base+additional
    assert Counter(r[1] for r in rows)==dict(en=2240,latn=320,cyrl=320,mixed=320)
    assert len({r[3] for r in rows})==len(rows)==3200
    for label in lang.INTENTS:
        assert Counter(r[1] for r in rows if r[0]==label)==english_data.QUOTAS
    assert not {r[3] for r in rows} & english_data.held_out()
    data=english_data.payload(base,additional)
    reject(lang.native,"train_dialog",b"A"+data[1:],folder)
    reject(lang.native,"train_dialog",b"E\nB1\tinvalid\n",folder)
    print(lang.native("train_dialog",data,folder).decode(),end="")
    assert (folder/MODEL).read_bytes()==(lang.ROOT/MODEL).read_bytes()
    assert (folder/MODEL).read_bytes()[19:4119]!=(folder/"models/language-v6.bin").read_bytes()[19:4119]
    assert len(lang.native("train_reply",b"",folder).splitlines())==18
    assert (folder/REPLY).read_bytes()==(lang.ROOT/REPLY).read_bytes()
    for debug in (False,True):
        with patch.dict(os.environ,KLIN_LANG_BIN=str(BUILD/"debug" if debug else BUILD)):
            for text in ("Which fibres are free?","Ćirilica · Љиљана Т1 · 501","T1a ↔ J1",""):
                assert lang.decode(lang.encode(text,folder,"v7"),folder,"v7")==text
            batch=b"G"+b"".join(bytes((i,j,k)) for i in (1,2) for j in range(3,6) for k in range(3,6))
            assert len(lang.native("language_cli",batch,folder).splitlines())==18
            reject(lang.native,"language_cli",b"G\x01\x03\x09",folder)
    print("PASS language distribution, new BPE, retraining, all 18 constrained English outputs")


def conversation(folder,engine):
    chat=Assistant(engine,workspace=folder)
    assert "/confirm" in chat.turn("/help")["answer"]
    first=chat.turn("How many free fibres are on B1b?")
    assert first["language"]=="en" and first["decoder"]=="reply-v7"
    assert "B1b has 2 free fibers and one reserved fiber" in first["answer"]
    assert "no free fibers" in chat.turn("What about E4b?")["answer"]
    assert "customers and 2 services" in chat.turn("Who loses service if cable T1 breaks?")["answer"]
    assert len(chat.turn("What about TR01?")["result"]["affected"])==4
    chat.turn("Trace fiber 501 from CA through T1a")
    second=chat.turn("And fibre 49?")
    assert second["continued"] and second["result"][0]["hops"][-1]["fiber"]==145
    assert len(chat.turn("Trace fiber 49 from CC via F1")["result"])==2
    assert chat.turn("What is the margin after reserve on PON-1?")["result"]["margin_db"]==17.6025
    assert chat.turn("What about PON-2?")["result"]["margin_db"]==17.459
    assert chat.turn("Koji kablovi ulaze u spojnicu J1?")["language"]=="latn"
    assert "слободно" in chat.turn("Колико има слободних влакана на B1b?")["answer"]
    fixed=Assistant(engine,language="en",workspace=folder)
    assert fixed.turn("Koji kablovi ulaze u spojnicu J1?")["language"]=="en"
    reject(chat.turn,"Reserve a free fiber on B1b")
    reject(chat.turn,"/correct capacity")
    reject(chat.turn,"/confirm")
    reject(chat.turn,"What about E4b?")
    assert not (folder/reviews.FILE).exists()
    assert not (folder/network_memory.FILE).exists()
    print("PASS English, Serbian, context, language override and read-only intent checks")


def memory(folder,engine):
    chat=Assistant(engine,workspace=folder)
    chat.turn("How many free fibers are on B1b?")
    chat.turn("/remember west")
    reject(chat.turn,"/remember west")
    reject(chat.turn,"/remember ../unknown")
    chat.turn("/reset")
    assert Assistant(ask.Questions(ask.EXAMPLE),workspace=folder).turn("/memory")["names"]==[]
    another=Assistant(engine,workspace=folder)
    assert another.turn("/memory")["names"]==["west"]
    capacity=engine.folder/"capacity.csv"
    old=capacity.read_text()
    capacity.write_text(old.replace("B1b,9,9,free","B1b,9,9,blocked"))
    result=another.turn("/recall west")
    assert result["result"]["sections"]["B1b"]["free"]==1
    capacity.write_text(old)
    sections=engine.folder/"sections.csv"
    original=sections.read_text()
    sections.write_text(original.replace(",3400",",3401"))
    reject(another.turn,"/recall west")
    sections.write_text(original)
    another.turn("/forget west")
    reject(another.turn,"/recall west")
    print("PASS opt-in memory, source separation, fresh capacity and changed topology checks")


def topology(folder,engine):
    chat=Assistant(engine,workspace=folder)
    view=chat.turn("/graph J1")["result"]
    assert not view["local_model"] and len(view["sections"])==4
    assert set(graph.neighbors(view["adjacency"],"F1",49))=={("F2",1),("F2",2)}
    assert list(graph.neighbors(view["adjacency"],"T1b",145))==[("T1a",49)]
    reverse=chat.turn("/graph J6")["result"]["adjacency"]
    assert list(graph.neighbors(reverse,"B1b",11))==[("B1a",2)]
    report=graph.train(engine.source,folder)
    assert report["training"]==11 and report["pending"]==1 and report["evaluation"]["test"]==12
    assert chat.turn("/graph J1")["result"]["local_model"]
    assert not (folder/"models/splices-v4.bin").exists()
    print("PASS reversal, split branches, network-local supervised splice review")


def adapt(folder,engine):
    chat=Assistant(engine,workspace=folder)
    text="I need a backup to keep TRUNK-A running"
    reject(chat.turn,text)
    answer=chat.turn("/correct backup")
    assert answer["manual"] and "TRUNK-A" in answer["result"]
    assert "TRUNK-A" not in chat.turn("/review")["answer"]
    assert chat.turn("/confirm")["saved"] and not chat.turn("/potvrdi")["saved"]
    held=lang.corpus("english-test")[0]
    reject(reviews.confirm,folder,held[0],held[3],english_data.dataset,english_data.held_out)
    english_data.learn(folder)
    assert (folder/MODEL).read_bytes()==(lang.ROOT/MODEL).read_bytes()
    candidate=Assistant(engine,model="v7-candidate",workspace=folder)
    assert candidate.turn(text)["intent"]=="backup"
    (folder/CANDIDATE).write_bytes((folder/"models/language-v6.bin").read_bytes())
    reject(candidate.turn,text)
    (folder/REPLY).write_bytes(b"broken")
    assert chat.turn("How many free fibers are on B1b?")["decoder"]=="fallback"
    print("PASS explicit review, test exclusion, isolated adaptation and corrupt model handling")


def cli():
    script=lang.ROOT/"tools/assistant.py"
    result=subprocess.run([sys.executable,script,"--model","v7","--json"],text=True,capture_output=True,check=True,
                          input="/help\nHow many free fibers are on B1b?\nWhat about E4b?\n/exit\n")
    help_text,first,second=map(json.loads,result.stdout.splitlines())
    assert "/correct" in help_text["answer"] and first["model"]=="v7" and second["continued"]
    result=subprocess.run([sys.executable,script,"--model","v7","--json","Which cables enter closure J999?"],
                          text=True,capture_output=True)
    assert result.returncode==2 and "Unknown" in json.loads(result.stderr)["error"]


if __name__=="__main__":
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        (folder/"models").mkdir()
        for file in ("language-v6.bin","splices-v3.bin"):
            shutil.copy(lang.ROOT/"models"/file,folder/"models")
        source=folder/"network"
        shutil.copytree(ask.EXAMPLE,source)
        engine=ask.Questions(source)
        training(folder)
        conversation(folder,engine)
        memory(folder,engine)
        topology(folder,engine)
        result=metrics(engine,"v7","english-test",folder)
        assert result["total"]==80 and result["en"]>=54 and result["correct"]>=75
        assert result["wrong"]==0 and result["blocked"]==10 and result["executed"]>=67
        adapt(folder,engine)
    cli()
    print("PASS Klin ML 0.7")
