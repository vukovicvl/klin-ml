"""Validate the native optimizer against exhaustive assignments and physical records."""
from collections import Counter
import itertools
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from recovery_benchmark import stress

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import ask
import allocation_report
from assistant import Assistant
import evaluate_workflows
import language as lang
from optimization import compare, fibers, solve
from planning import Planner
import recovery_data as data
from queries import budget
import workflows

BUILD=Path(os.environ.get("KLIN_LANG_BIN",lang.ROOT/"build")).resolve()
SOURCE=lang.ROOT/"examples/allocation"
COMMAND="/optimize TR01"
STRICT=COMMAND+" --separate-trenches"
QUESTION="Optimize recovery for trench TR01."


def reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"Unexpected success for {fn.__name__} {str(args)[:100]}")


def score(resources,rows,picks):
    # Independent exhaustive oracle. Lower scores win, including service priority bits.
    used=Counter()
    cost=[0,0,0]
    for row,j in zip(rows,picks,strict=True):
        if j<0:
            continue
        option=row[j]
        used.update(option[3])
        for i in range(3):
            cost[i]+=option[i]
    if any(count>resources[key] for key,count in used.items()):
        return None
    lost=tuple(j<0 for j in picks)
    return sum(lost),lost,*cost


def oracle():
    rng=random.Random(120396)
    for _ in range(200):
        resources=[rng.randint(1,3) for _ in range(rng.randint(1,6))]
        rows=[]
        for _ in range(rng.randint(1,6)):
            row=[]
            for _ in range(rng.randint(0,3)):
                claims=sorted(rng.sample(range(len(resources)),rng.randint(1,len(resources))))
                unknown=rng.randrange(2)
                row.append((unknown,0 if unknown else rng.randint(1,9),rng.randint(1,15),claims))
            rows.append(sorted(row,key=lambda r:r[2]))
        choices=itertools.product(*(range(-1,len(row)) for row in rows))
        expected=min(s for pick in choices if (s:=score(resources,rows,pick)) is not None)
        search,first,best=solve(resources,rows)
        assert search["status"]=="optimal"
        assert score(resources,rows,best)==expected<=score(resources,rows,first)
    # Equal coverage must prefer the earlier service even if it costs more.
    a=(0,30,10,[0])
    b=(0,20,20,[1])
    c=(0,10,5,[0])
    assert solve([1],[[a],[c]])[-1]==[0,-1]
    assert solve([1,1],[[a,b]])[-1]==[1]
    assert solve([1,1],[[a,(1,0,5,[1])]])[-1]==[0]
    # Sacrifice an early service if it is the only way to cover two others.
    assert solve([1,1],[[(0,10,1,[0,1])],[b],[c]])[-1]==[-1,0,0]
    assert solve([1,1],[[a,b],[c]],limit=1)[0]["status"]=="limited"
    stats,first,best=solve([64,64],[[a,b]]*64+[[c]]*64)
    assert stats["status"]=="optimal" and first.count(-1)==64 and best.count(-1)==0
    # A later, more constrained service is visited first but has lower CSV priority.
    assert solve([1,1],[[a,b],[a],[b]])[-1]==[1,0,-1]
    assert solve([512],[[(0,2000000000,2000000000,[0])]]*512)[2]==[0]*512
    for bad in (b"0 0 0 0 0",b"513 0 0 0 1",b"1 1 1 1 99 1 1 0 0 1 1 1",
                b"1 1 1 2 99 1 1 0 1 10 2 0 0",b"1 0 0 0 2 0 1",b"1 0 0 0 2 1"):
        reject(lang.native,"optimize",bad)
    print("PASS 200 exhaustive comparisons, priorities, loss, capacity, bounds and unproven results")


def integration(tmp):
    chat=Assistant(ask.Questions(SOURCE),workspace=tmp)
    reply=chat.turn(QUESTION)
    assert reply["model"]=="v12" and reply["classifier"]=="recovery-v12" and reply["read_only"]
    assert reply["result"]==chat.turn(COMMAND)["result"]
    report=reply["result"]
    a,b=report["scenarios"]
    assert report["search"]["status"]=="optimal"
    assert [a["summary"]["proposals"],b["summary"]["proposals"]]==[2,3]
    assert a["plan"]["decisions"]["EAST-1"]["blocked_by"]==["WEST-1"]
    assert b["delta"]["gained_backup"]==["EAST-1"]
    assert b["plan"]["shared_risks"]["trench:TR03"]==["WEST-1","WEST-2"]
    planner=Planner(SOURCE)
    assert a["plan"]["proposals"]==planner.restore(["trench:TR01"])["proposals"]
    joint=b["plan"]["proposals"]
    assert [(h["section"],h["fiber"]) for h in joint["EAST-1"]["hops"]]==[("X1b",138),("X1a",7)]
    assert len(set().union(*(fibers(path) for path in joint.values())))==6
    for name,path in joint.items():
        assert budget(planner,name,path)==b["plan"]["budgets"][name]
        options=planner.candidates(name,["trench:TR01"])
        assert path in options["candidates"]
        best=planner.backup(name,["trench:TR01"],focus=())
        assert options["backup"]==best["backup"] and options["evidence"]==best["evidence"]
    strict=chat.turn(STRICT)["result"]["scenarios"][1]
    assert strict["plan"]["proposals"]["WEST-1"]["length_m"]==9000
    assert strict["plan"]["proposals"]["WEST-2"]["length_m"]==7000
    assert not strict["plan"]["shared_risks"]
    broken=chat.turn(COMMAND+" + fiber:X1a:7")["result"]["scenarios"][1]
    assert list(broken["plan"]["unresolved"])==["EAST-1"]
    assert broken["plan"]["decisions"]["EAST-1"]["counts"]["failed"]>0
    assert chat.turn("/optimize X1")["result"]["scenarios"][1]["summary"]["affected"]==0
    small,first,second=compare(planner,planner.outage(["trench:TR01"]),workspace=tmp,limit=1)
    assert small["status"]=="limited" and first==second
    other=Assistant(ask.Questions(lang.ROOT/"examples/trunk-plans"),workspace=tmp)
    single=other.turn("/optimize TR20 --separate-trenches")["result"]["scenarios"][1]
    assert list(single["plan"]["proposals"])==["AB-1"] and single["summary"]["warnings"]==1
    reject(workflows.geojson,other.engine.net,other.turn("/optimize K1"))
    print("PASS 864/576 fiber inventory, reverse splices, competing plans, margins and separate trenches")


def checks(tmp):
    chat=Assistant(ask.Questions(SOURCE),workspace=tmp)
    assert chat.turn("Optimizuj oporavak za TR01")["language"]=="latn"
    assert chat.turn("Оптимизуј опоравак за TR01")["language"]=="cyrl"
    assert chat.turn("/optimizuj TR01")["language"]=="latn"
    assert chat.turn("Optimize the backup assignments after a break on section P2a.")["intent"]=="optimize"
    for q in ("/confirm","/review","/remember allocation","What about P1?","/optimize","/optimize TR01 +",
              "/optimize TR01+trench:TR01","/optimize X999","/optimize P1 P2",
              "/optimize WEST-2","/optimize fiber:X1b:145","/optimize TR01 --apply",
              "/optimize TR01 --require-margin --require-margin","/optimize P1 vs P2",
              "Optimize recovery for P1 and P2","Optimize recovery for P1 and delete P2",
              "Optimize recovery for P1 and assign backups","Do not optimize recovery for P1",
              "Optimize recovery only for P1","Optimize recovery for P1 without shared ducts",
              "Optimize recovery for P1 and check the budget","Optimize recovery for P1 | /forget A"):
        reject(chat.turn,q)
    with patch("recovery_data.predict",return_value=[("optimize",0.69)]):
        reject(chat.turn,QUESTION)
    with patch("recovery_data.predict",return_value=[("ordinary",0.99)]):
        reject(chat.turn,QUESTION)
    assert chat.turn("/run "+QUESTION+" | What is the optical budget for WEST-1?")["steps"]==["optimize","budget"]
    print("PASS bilingual commands, confidence and typed inputs, isolated read-only batches")


def inventory(tmp):
    large=tmp/"stress"
    stress(large)
    a,b=Assistant(ask.Questions(large),workspace=tmp).turn(QUESTION)["result"]["scenarios"]
    assert a["summary"]["proposals"]==64 and b["summary"]["proposals"]==128 and b["optimal"]
    assert len(set().union(*(fibers(p) for p in b["plan"]["proposals"].values())))==256
    source=tmp/"network"
    shutil.copytree(SOURCE,source)
    optics=source/"optics.csv"
    original=optics.read_text()
    # The only independent route for EAST-1 has a 2.53 dB loss and a 3 dB reserve.
    optics.write_text(original.replace("EAST-1,0,-18","EAST-1,0,-5.52"))
    chat=Assistant(ask.Questions(source),workspace=tmp)
    def best(cmd=COMMAND):
        return chat.turn(cmd)["result"]["scenarios"][1]
    blocked=best()["plan"]
    assert blocked["decisions"]["EAST-1"]["negative_margin"]==1
    assert blocked["decisions"]["EAST-1"]["status"]=="optical" and "EAST-1" in blocked["unresolved"]
    optics.write_text(original.replace("EAST-1,0,-18","EAST-1,0,-5.53"))
    assert best()["plan"]["budgets"]["EAST-1"]["margin_db"]==0
    optics.unlink()
    assert len(best()["summary"]["unknown_margin"])==3
    assert not best(COMMAND+" --require-margin")["plan"]["proposals"]
    assets=source/"assets.csv"
    assets.write_text(assets.read_text().replace("P2b,TR04,DU24,-,CH20","P2b,TR04,DU24,-,?"))
    decision=best()["plan"]["decisions"]["EAST-1"]
    assert decision["status"]=="incomplete_primary" and decision["missing"]==["P2b"]
    assert best("/optimize TR02")["incident"]["unknown"]==["EAST-1"]
    print("PASS negative, zero and absent margins, unverified risks and unknown impacts")


def training(tmp):
    rows=data.dataset()
    assert len({r[-1] for r in rows})==1200
    for label in data.LABELS:
        assert Counter(g for k,g,_,_ in rows if k==label)==data.base.GROUPS
    test=data.test_rows()
    assert len(test)==80 and Counter(g for _,g,_,_,_ in test)==dict(en=56,latn=8,cyrl=8,mixed=8)
    counts=evaluate_workflows.evaluate(tmp,data=data)
    print(counts)
    assert counts["correct"]>=74 and counts["routed"]>=76 and counts["wrong"]==0
    assert counts["extra_routed"]>=19
    model=tmp/data.MODEL
    model.write_bytes((tmp/data.plan_data.MODEL).read_bytes())
    reject(data.predict,["optimize recovery"],tmp)
    reject(lang.native,"workflow",b"R\n5\tbad\n",tmp)
    model.unlink()
    chat=Assistant(ask.Questions(SOURCE),workspace=tmp)
    reject(chat.turn,QUESTION)
    assert chat.turn(COMMAND)["classifier"] is None
    print(lang.native("workflow",data.payload(rows),tmp).decode(),end="")
    for path in (data.MODEL,data.plan_data.MODEL,data.base.MODEL,Path("models/language-v8.bin")):
        assert (tmp/path).read_bytes()==(lang.ROOT/path).read_bytes()
    print("PASS balanced corpus, isolated retraining, protected checkpoints, development and extra questions")


if __name__=="__main__":
    with TemporaryDirectory() as directory:
        tmp=Path(directory)
        shutil.copytree(lang.ROOT/"models",tmp/"models",ignore=shutil.ignore_patterns("*candidate*"))
        before={p:p.read_bytes() for p in SOURCE.iterdir() if p.is_file()}
        oracle()
        integration(tmp)
        inventory(tmp)
        checks(tmp)
        with patch.dict(os.environ,KLIN_LANG_BIN=str(BUILD/"debug"),KLIN_GIS_BIN=str(BUILD/"debug/transport")):
            oracle()
            integration(tmp)
        command=[sys.executable,lang.ROOT/"tools/assistant.py","--source",SOURCE,"--geojson",STRICT]
        exported=json.loads(subprocess.check_output(command))
        assert exported==json.loads((lang.ROOT/"reports/allocation.geojson").read_text())
        assert allocation_report.report(tmp)==(lang.ROOT/"reports/allocation.html").read_text(encoding="utf-8")
        assert Counter(f["properties"]["method"] for f in exported["features"])=={"greedy":10,"global":12}
        assert all(file.read_bytes()==original for file,original in before.items())
        training(tmp)
        assert not (tmp/"local").exists()
    print("PASS Klin ML 1.2")
