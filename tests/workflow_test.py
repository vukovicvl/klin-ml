"""ML 1.0 integration tests use temporary copies of all writable inputs."""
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
from planning import Planner
import splice_graph
import workflow_data as data
import workflows

BUILD=Path(os.environ.get("KLIN_LANG_BIN",lang.ROOT/"build")).resolve()
TRUNKS=lang.ROOT/"examples/trunks"
OUTAGE="If cable T1 breaks, which services are affected and which independent backup paths are available?"
PAIR="Analyze all transport cables between central offices CA and CD, identify suspicious splices and suggest alternative fiber routes."
PEER="Which fiber should K1b 500 connect to at J20?"


def reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"Unexpected success for {fn.__name__}")


def run(tmp):
    net=tmp/"example"
    shutil.copytree(ask.EXAMPLE,net)
    before={file:file.read_bytes() for file in net.iterdir() if file.is_file()}
    chat=Assistant(ask.Questions(net),workspace=tmp)
    answer=chat.turn(OUTAGE)
    assert answer["steps"]==["outage","joint_backup","backup_budget","path_splices"] and answer["read_only"]
    assert answer["classifier"]=="workflows-v10" and answer["result"]["graph"]["scored"]==4
    plan=answer["result"]["plan"]
    proposals=plan["proposals"]
    assert proposals==Planner(net).restore(["cable:T1"])["proposals"]
    assert [h["fiber"] for h in proposals["TRUNK-A"]["hops"]]==[2,11]
    assert [h["fiber"] for h in proposals["TRUNK-B"]["hops"]]==[4,9]
    assert plan["shared_risks"]["trench:TR12"]==["TRUNK-A","TRUNK-B"]
    assert plan["budgets"]["TRUNK-B"]["margin_db"]==11.32
    doc=workflows.geojson(chat.engine.net,answer)
    assert Counter(f["properties"]["role"] for f in doc["features"])=={"affected":4,"proposed":4}
    assert doc["features"][-1]["properties"]["margin_db"]==11.32
    assert doc["features"][-1]["geometry"]["coordinates"][-1]==chat.engine.net.nodes["CB"]["coords"]
    reject(chat.turn,"/confirm")
    reject(chat.turn,"/remember t1")
    follow=chat.turn("What about TR01?")
    assert follow["continued"] and sorted(follow["result"]["plan"]["unresolved"])==["PON-1","PON-2"]
    assert follow["result"]["graph"]["split_branches"]==2
    strict=chat.turn("Can we reroute all affected services without sharing a trench if cable T1 fails?")
    assert list(strict["result"]["plan"]["unresolved"])==["TRUNK-B"]
    assert chat.turn("/restore T1")["result"]==answer["result"]
    assert list(chat.turn("/restore fiber 15 T1a")["result"]["incident"]["affected"])==["TRUNK-B"]
    assert not chat.turn("/restore fiber 48 F1")["result"]["incident"]["affected"]
    assert chat.turn("/oporavak T1")["language"]=="latn"
    assert "резерв" in Assistant(chat.engine,"cyrl",workspace=tmp).turn(OUTAGE)["answer"]
    for question in ("Delete cable T1 and plan restoration", "Plan recovery for X999", "/restore T1 T2",
                     "/restore TRUNK-A", "/restore T1 B1","/restore fiber 577 T1a"):
        reject(chat.turn,question)
    reject(chat.turn,"What about T1?")
    assert all(f.read_bytes()==content for f,content in before.items())
    params=net/"optics.csv"
    params.write_text(params.read_text().replace("TRUNK-A,0,-18","TRUNK-A,0,-6"))
    assert "insufficient margin" in chat.turn(OUTAGE)["answer"]
    (net/"optics.csv").unlink()
    assert chat.turn(OUTAGE)["result"]["plan"]["budgets"]["TRUNK-A"] is None
    (net/"assets.csv").unlink()
    reject(chat.turn,OUTAGE)
    fresh=Assistant(ask.Questions(net),workspace=tmp)
    result=fresh.turn(OUTAGE)["result"]["plan"]
    assert not result["proposals"] and result["unresolved"]["TRUNK-A"]["missing"]
    print("PASS joint recovery, shared risks, optical estimates, missing data and read-only context")


def paths(tmp):
    chat=Assistant(ask.Questions(TRUNKS),workspace=tmp)
    response=chat.turn(PAIR)
    reject(workflows.geojson,chat.engine.net,response)
    result=response["result"]
    assert result["corridors"]["paths"]==287 and result["plan"] is None
    assert result["graph"]["scored"]==287 and not result["graph"]["warnings"]
    answer=chat.turn("Check the splices along the paths that connect CA and CB.")["result"]
    assert answer["graph"]["scored"]==432 and answer["graph"]["express"]==1728
    assert {e["source"][1] for e in answer["graph"]["warnings"]}=={300,301}
    assert len(chat.turn("Check J20 for suspicious splices.")["result"]["graph"]["warnings"])==2
    assert chat.turn(PEER)["result"]["graph"]["proposed"]==("K2c",77)
    assert chat.turn("Trace fiber 500 from CA through K1a")["result"][0]["status"]=="open"
    reject(chat.turn,"/restore K1")
    net=chat.engine.net
    a=splice_graph.endpoint(net,("J20","K1b",300))
    b=splice_graph.endpoint(net,("J20","K1c",300))
    reject(splice_graph.native,tmp,splice_graph.request(net,4,0,1,a,b))
    reject(splice_graph.native,tmp,splice_graph.request(net,4,0,1,a,9999999))
    print("PASS exact route evidence, no unrelated joins, peer prediction without GIS changes")


def training(tmp):
    rows=data.dataset()
    assert len({r[-1] for r in rows})==1000
    for label in data.LABELS:
        assert Counter(g for k,g,_,_ in rows if k==label)==data.GROUPS
    test=data.test_rows()
    assert Counter(row[0] for row in test)==dict.fromkeys(data.LABELS,10)
    assert Counter(row[1] for row in test)==dict(en=35,latn=5,cyrl=5,mixed=5)
    s=evaluate_workflows.evaluate(tmp)
    assert s["correct"]>=45 and s["wrong"]==0 and s["routed"]>=45,s
    print(s)
    model=tmp/data.MODEL
    model.write_bytes((tmp/"models/language-v8.bin").read_bytes())
    reject(data.predict,["check splices"],tmp)
    reject(lang.native,"workflow",b"T\n0\tbad\n",tmp)
    reject(lang.native,"workflow",b"P\n"+b"fiber "*24,tmp)
    print(lang.native("workflow",data.payload(rows),tmp).decode(),end="")
    assert model.read_bytes()==(lang.ROOT/data.MODEL).read_bytes()
    assert (tmp/"models/language-v8.bin").read_bytes()==(lang.ROOT/"models/language-v8.bin").read_bytes()
    reject(lang.native,"workflow",b"P\n"+b"fiber "*24,tmp)
    print("PASS disjoint data, repeatable training, language checkpoint preserved")


if __name__=="__main__":
    with TemporaryDirectory() as directory:
        tmp=Path(directory)
        shutil.copytree(lang.ROOT/"models",tmp/"models",ignore=shutil.ignore_patterns("*candidate*"))
        run(tmp)
        paths(tmp)
        with patch.dict(os.environ,KLIN_LANG_BIN=str(BUILD/"debug"),KLIN_GRAPH_BIN=str(BUILD/"debug/graph_splices")):
            paths(tmp)
        training(tmp)
        cmd=[sys.executable,lang.ROOT/"tools/assistant.py","--json",OUTAGE]
        assert json.loads(subprocess.check_output(cmd))["intent"]=="restore"
        cmd[2]="--geojson"
        assert json.loads(subprocess.check_output(cmd))==json.loads((lang.ROOT/"reports/workflow-t1.geojson").read_text())
        cmd[3]="  /forget west"
        assert subprocess.run(cmd,capture_output=True).returncode==2
        assert not (tmp/"local").exists()
    print("PASS Klin ML 1.0")
