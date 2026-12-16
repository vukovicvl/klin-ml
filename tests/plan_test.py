"""Klin ML 1.1. Validate decisions against native traversal and isolated recoveries."""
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
import evaluate_workflows
import language as lang
import plan_data as data
import plan_report
from planning import Planner
import workflows

BUILD=Path(os.environ.get("KLIN_LANG_BIN",lang.ROOT/"build")).resolve()
COMPARE="Compare outages on cable T1 and trench TR01."
WHY="Why was section E1a rejected as a backup for TRUNK-A?"
CMD="/compare T1 vs TR01 vs T1+B1"


def reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"Unexpected success for {fn.__name__} {str(args)[:100]}")


def evidence(tmp):
    chat=Assistant(ask.Questions(ask.EXAMPLE),workspace=tmp)
    plan=Planner(ask.EXAMPLE)
    for service in plan.services:
        old=plan.backup(service)
        result=plan.backup(service,focus=())
        assert result.pop("evidence")["counts"]==old["counts"] and result==old
    chosen=plan.backup("TRUNK-A")["backup"]
    item=chat.turn(WHY)
    assert item["classifier"]=="plans-v11" and item["read_only"]
    assert item["result"]["backup"]==chosen and "trench:TR01" in item["answer"]
    for token,status,paths,eligible in [("E1a","rejected",144,0),("F1","no_path",0,0),
            ("B1","selected",12,2),("B1a 2","selected",1,1),("B1a 4","equal_length",1,1)]:
        result=chat.turn("/why TRUNK-A "+token)["result"]
        e=result["evidence"]
        assert result["backup"]==chosen and e["status"]==status
        assert e["counts"]["paths"]==paths and e["counts"]["eligible"]==eligible
    def why(arg):
        return chat.turn("/why "+arg)["result"]["evidence"]
    assert why("TRUNK-A E2a")["examples"]["shared"]["assets"]==["chamber:CH02"]
    assert why("TRUNK-A E3a")["counts"]["incomplete"]==48
    assert why("TRUNK-A E4a")["counts"]["blocked"]==12
    reserved=why("TRUNK-A B1a 3")["examples"]["reserved"]
    assert reserved==dict(section="B1b",fiber=10,held_in_plan=False)
    assert why("PON-1")["counts"]["splitter"]==1
    assert why("SOUTH E2a")["status"]=="longer" and why("SOUTH E2a")["shortest_m"]==7300
    def reasons(**kw):
        return plan.backup("TRUNK-A",focus=("section","B1a",2),**kw)["evidence"]["examples"]
    assert reasons(held={("B1b",11)})["reserved"]["held_in_plan"]
    assert reasons(failures=["fiber:B1b:11"])["failed"]["assets"]==["fiber:B1b:11"]
    assert reasons(avoid={"trench:TR12"})["shared"]["held_trenches"]==["trench:TR12"]
    net=plan.net
    for invalid in [(0,0,0),(2,len(net.sections),0),(3,0,1),(2,0,577),(1,1,0)]:
        reject(net.run,11,*([0]*len(net.sections)),0,*invalid,net.node["CA"],net.node["CB"])
    print("PASS focused native evidence, remote fiber mapping, ties, rejection reasons and unchanged winners")


def scenarios(tmp):
    folder=tmp/"example"
    shutil.copytree(ask.EXAMPLE,folder)
    before={f:f.read_bytes() for f in folder.iterdir() if f.is_file()}
    chat=Assistant(ask.Questions(folder),workspace=tmp)
    result=chat.turn(CMD)
    a,b,c=result["result"]["scenarios"]
    assert result["read_only"] and result["classifier"] is None
    assert [a,b]==chat.turn(COMPARE)["result"]["scenarios"]
    for case in (a,b,c):
        check=Planner(folder).restore(case["incident"]["failures"])
        assert case["plan"]["proposals"]==check["proposals"]
        assert list(case["plan"]["unresolved"])==check["unresolved"]
    assert b["delta"]["newly_affected"]==["PON-1","PON-2"]
    assert c["delta"]["lost_backup"]==["TRUNK-A","TRUNK-B"]
    assert a["plan"]["proposals"]==b["plan"]["proposals"]
    assert list(c["plan"]["proposals"])==["SOUTH"]
    assert chat.turn("What happens if T1 and B1 fail together?")["result"]==chat.turn("/simulate T1 + B1")["result"]
    policy=chat.turn("Compare recovery for T1 with and without separate trenches.")
    normal,strict=policy["result"]["scenarios"]
    assert normal==a and strict["delta"]["lost_backup"]==["TRUNK-B"]
    assert strict["plan"]["decisions"]["TRUNK-B"]["avoided_trenches"]==["trench:TR12","trench:TR13"]
    assert chat.turn("/politika T1")["result"]==policy["result"]
    fiber=chat.turn("/compare T1 vs T1+fiber:B1b:11")["result"]["scenarios"][1]
    assert fiber["delta"]["changed_route"]==["TRUNK-A"] and fiber["delta"]["lost_backup"]==["TRUNK-B"]
    assert chat.turn("/compare section:D1 vs cable:D1")["intent"]=="compare"
    assert chat.turn("/compare E1 vs E2")["result"]["scenarios"][0]["summary"]["affected"]==0
    doc=workflows.geojson(chat.engine.net,result)
    assert [r["summary"]["unresolved"] for r in doc["scenarios"]]==[0,2,2]
    assert {f["properties"]["scenario"] for f in doc["features"]}=={"S1","S2","S3"}
    assert all(f.read_bytes()==contents for f,contents in before.items())
    params=folder/"optics.csv"
    params.write_text(params.read_text().replace("TRUNK-A,0,-18","TRUNK-A,0,-6"))
    assert chat.turn(COMPARE)["result"]["scenarios"][0]["summary"]["negative_margin"]==["TRUNK-A"]
    params.unlink()
    assets=folder/"assets.csv"
    assets.write_text(assets.read_text().replace("T1b,TR03,DU03,MD03,CH03","T1b,?,DU03,MD03,CH03"))
    reject(chat.turn,CMD)
    fresh=Assistant(ask.Questions(folder),workspace=tmp)
    first,other=fresh.turn("/compare T1 vs TR16")["result"]["scenarios"]
    assert first["plan"]["decisions"]["TRUNK-A"]["status"]=="incomplete_primary"
    assert fresh.turn("/why TRUNK-A")["result"]["missing"]==["T1b"]
    assert other["delta"]["became_unknown"]==["TRUNK-A","TRUNK-B"]
    assert not other["delta"]["no_longer_affected"]
    print("PASS isolated scenarios, simultaneous faults, trench policy, GIS export and unknown impact")


def trunks(tmp):
    chat=Assistant(ask.Questions(lang.ROOT/"examples/trunk-plans"),workspace=tmp)
    result=chat.turn("/compare K1 vs TR20 vs K1+R1")
    a,b,c=result["result"]["scenarios"]
    assert [r["summary"]["affected"] for r in (a,b,c)]==[4,5,4]
    assert [r["summary"]["proposals"] for r in (a,b,c)]==[4,5,1]
    assert b["summary"]["customers"]==4 and b["summary"]["warnings"]==1
    assert b["graph"]["warnings"][0]["site"]=="J20"
    assert b["plan"]["shared_risks"]["trench:TR40"]==["AB-1","CD-1","AD-1","AB-2","CB-1"]
    assert c["delta"]["lost_backup"]==["AB-1","AB-2","AD-1"]
    assert len(chat.turn("/policy TR20")["result"]["scenarios"][1]["delta"]["lost_backup"])==4
    assert chat.turn("/why AD-1 R3a 48")["result"]["evidence"]["status"]=="selected"
    reject(workflows.geojson,chat.engine.net,result)
    assert plan_report.report(tmp)==(lang.ROOT/"reports/trunk-plans.html").read_text(encoding="utf-8")
    print("PASS four centers, reversed 864/576-core routes, shared trenches and exact splice warnings")


def conversation(tmp):
    chat=Assistant(ask.Questions(ask.EXAMPLE),workspace=tmp)
    question="How many free fibers are on B1b?"
    budget="What is the optical budget for TRUNK-A?"
    parts=[question,budget,"Check J1 for suspicious splices.",WHY]
    result=chat.turn("/run "+" | ".join(parts))
    assert result["steps"]==["capacity","budget","inspect","explain"]
    assert result["result"]["operations"][1]["result"]["service"]=="TRUNK-A"
    assert chat.turn(question+" and then "+budget)["steps"]==["capacity","budget"]
    assert chat.turn("Колико је слободних влакана на B1b затим "+budget)["steps"]==["capacity","budget"]
    assert chat.turn("Упореди прекиде на T1 и B1")["language"]=="cyrl"
    assert "trench:TR01" in chat.turn("/zasto TRUNK-A E1a")["answer"]
    assert chat.turn("/uporedi T1 vs TR01")["language"]=="latn"
    for q in ("/confirm","/review","/remember x","What about T1?","/compare T1 vs B1 vs t1",
              "/compare T1+B1 vs B1+T1","/simulate T1","/compare T1+T1 vs TR01","/policy X999",
              "/compare T1 vs TRUNK-A","/compare D1 vs T1","/why TRUNK-A B1 2","/why TRUNK-A B1a 13",
              "/why unknown","/simulate T1+fiber:B1a:13","/compare T1 vs B1 vs ","/policy T1+",
              "Compare outages on T1 and T1","Compare service outages on T1 and X999",
              "Compare outages on T1 and B1 together","Compare outages on T1 and B1 and delete T1",
              WHY[:-1]+" and check budget","/run "+question+" | /forget local",
              "/run "+question+" | What about E4b?","/run "+question+" | "+"/confirm",
              "/run "+question+" | "+budget+" | ","/run "+" | ".join([question]*7),
              question+" then /remember x",question+" then "+budget+" then /reset"):
        reject(chat.turn,q)
    with patch("plan_data.predict",return_value=[("compare",0.69)]):
        reject(chat.turn,COMPARE)
    with patch("plan_data.predict",return_value=[("combined",0.99)]):
        reject(chat.turn,COMPARE)
    assert chat.turn(question)["intent"]=="capacity" and chat.turn("What about E4b?")["continued"]
    print("PASS batch isolation, Serbian, blocked writes, malformed inputs and incompatible classifications")


def training(tmp):
    rows=data.dataset()
    assert len({r[-1] for r in rows})==1000
    for label in data.LABELS:
        assert Counter(g for k,g,_,_ in rows if k==label)==data.base.GROUPS
    test=data.test_rows()
    assert Counter(row[0] for row in test)==dict.fromkeys(data.LABELS,10)
    assert Counter(row[1] for row in test)==dict(en=35,latn=5,cyrl=5,mixed=5)
    s=evaluate_workflows.evaluate(tmp,data=data)
    assert s["correct"]>=47 and s["wrong"]==0 and s["routed"]>=48,s
    print(s)
    model=tmp/data.MODEL
    workflow=tmp/data.base.MODEL
    model.write_bytes(workflow.read_bytes())
    reject(data.predict,["compare outages"],tmp)
    damaged=bytearray((lang.ROOT/data.MODEL).read_bytes())
    damaged[-12]^=4
    model.write_bytes(damaged)
    reject(data.predict,["compare outages"],tmp)
    reject(lang.native,"workflow",b"A\n0\tbad\n",tmp)
    assert model.read_bytes()==damaged
    model.unlink()
    assert Assistant(ask.Questions(ask.EXAMPLE),workspace=tmp).turn(CMD)["classifier"] is None
    print(lang.native("workflow",data.payload(rows),tmp).decode(),end="")
    reject(lang.native,"workflow",b"C\n"+b"fiber "*24,tmp)
    for path in (data.MODEL,data.base.MODEL,Path("models/language-v8.bin")):
        assert (tmp/path).read_bytes()==(lang.ROOT/path).read_bytes()
    print("PASS repeatable 1.1 training with unchanged 0.8 and 1.0 checkpoints")


if __name__=="__main__":
    with TemporaryDirectory() as directory:
        tmp=Path(directory)
        shutil.copytree(lang.ROOT/"models",tmp/"models",ignore=shutil.ignore_patterns("*candidate*"))
        evidence(tmp)
        scenarios(tmp)
        trunks(tmp)
        conversation(tmp)
        with patch.dict(os.environ,KLIN_LANG_BIN=str(BUILD/"debug"),KLIN_GIS_BIN=str(BUILD/"debug/transport")):
            evidence(tmp)
        cmd=[sys.executable,lang.ROOT/"tools/assistant.py","--geojson",CMD]
        assert json.loads(subprocess.check_output(cmd))==json.loads((lang.ROOT/"reports/compare-t1-tr01.geojson").read_text())
        for bad in ["/forget west","/run /forget west | /reset",WHY]:
            assert subprocess.run(cmd[:3]+[bad],capture_output=True).returncode==2
        training(tmp)
        assert not (tmp/"local").exists()
    print("PASS Klin ML 1.1")
