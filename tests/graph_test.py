"""Verify the GNN on real GIS input formats, without writing to the operator workspace."""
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
from assistant import Assistant
from closure_graph import folder
from evaluate_graph import evaluate,synthetic
from gis import Network,ROOT
import splice_graph as graph

TRUNKS=ROOT/"examples/trunks"
TRANSPORT=ROOT/"examples/transport"
BUILD=graph.binary().parent


def reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"Unexpected success for {fn.__name__}")


def topology(tmp):
    net=Network(TRUNKS)
    before=net.query("trace",["CA","K1a",500])
    assert before[0]["status"]=="open" and before[0]["destination"]=="J20"
    result=graph.scan(net,"J20",tmp)
    assert result["scored"]==1295 and result["open_ends"]==2
    assert {w["source"] for w in result["warnings"]}=={("K1b",300),("K1b",301)}
    assert all(w["occupied_by"] and w["source"][1]==w["proposed"][1] for w in result["warnings"])
    routes={(r["left"],r["right"],r["from_center"],r["to_center"]):r["joins"] for r in result["connections"]}
    assert routes["K1b","K1c","CA","CB"]==720
    assert routes["K1b","K2c","CA","CD"]==143 and routes["K1c","K2b","CB","CC"]==144
    assert sum(routes.values())==1583
    keys=[("J20","K1b",500),("J20","K2c",77),("J20","K2c",78),("J20","K1b",499)]
    a,b,c,d=graph.probe(net,keys,tmp)
    assert a["proposed"]==b["source"] and b["proposed"]==a["source"]
    assert a["stored"] is None and a["occupied_by"] is None and a["risk"] is None
    assert c["risk"]==d["risk"] and c["proposed"]==d["source"] and d["proposed"]==c["source"]
    assert net.query("trace",["CA","K1a",500])==before
    reject(graph.probe,net,[("J20","K1b",577)],tmp)
    reject(graph.probe,net,[("J20","K1b",865)],tmp)
    reject(graph.probe,net,[("J30","K1b",1)],tmp)
    reject(graph.scan,net,"missing",tmp)
    reject(graph.native,tmp,graph.request(net,1,0,1,net.node["J20"],net.index["K1b"],0))
    reject(graph.native,tmp,graph.request(net,0,0,9999))
    reject(graph.native,tmp,graph.request(net,0,0,0,12))
    transport=Network(TRANSPORT)
    assert graph.scan(transport,"J3",tmp)["split_branches"]==2
    reject(graph.probe,transport,[("J3","D1",1)],tmp)
    reject(graph.probe,transport,[("J3","F1",1)],tmp)
    assert graph.probe(transport,[("J1","T1b",90)],tmp)[0]["proposed"] is None
    print("PASS multiple centers, reversed numbering, open and occupied peers, splitters and input bounds")


def learning(tmp):
    assert graph.train(tmp)["mismatches"]>0
    base=(tmp/graph.BASE).read_bytes()
    assert base==(ROOT/graph.BASE).read_bytes()
    source=tmp/"network"
    shutil.copytree(ask.EXAMPLE,source)
    net=Network(source)
    info=graph.learn(source,tmp)
    assert (info["matches"],info["mismatches"],info["pending"],info["test"])==(9,2,1,12)
    path=folder(tmp,net)/graph.CANDIDATE
    candidate=path.read_bytes()
    assert candidate!=base
    results=evaluate(source,tmp)
    for k in ("base","candidate"):
        assert results[k]==dict(tp=2,fp=0,tn=10,fn=0,skipped=0),results
    # Changing valid test labels and removing a pending row must not change weights.
    records=source/"observations.csv"
    original=records.read_text()
    changed=original.replace("J2,E1a,114,E1b,66","J2,E1a,114,E1b,67").replace(
                            "J2,E1a,115,E1b,67","J2,E1a,115,E1b,66")
    records.write_text("".join(s for s in changed.splitlines(True) if "pending" not in s))
    graph.learn(source,tmp)
    assert path.read_bytes()==candidate
    records.write_text(original.replace("J2,E1a,114,E1b,66,confirmed,test","J2,E1a,114,E1b,66,confirmed,train"))
    reject(graph.learn,source,tmp)
    assert path.read_bytes()==candidate
    reject(graph.scan,Network(TRUNKS),"J20",tmp,True)
    segments=source/"sections.csv"
    segments.write_text(segments.read_text().replace("3400","3401"))
    reject(graph.scan,Network(source),"J1",tmp,True)
    path.write_bytes(candidate[:-1]+bytes([candidate[-1]^1]))
    reject(graph.scan,net,"J1",tmp,True)
    assert (tmp/graph.BASE).read_bytes()==base
    assert not (tmp/graph.CANDIDATE).exists()
    print("PASS repeatable training, confirmed-only learning, disjoint sites, topology isolation and checksum")


def interface(tmp):
    engine=ask.Questions(TRUNKS)
    chat=Assistant(engine,workspace=tmp)
    assert "/splices" in chat.turn("/help")["answer"]
    assert "predlog K2c#77" in chat.turn("/spojevi J20 K1b 500")["answer"]
    assert "предлог K2c#77" in Assistant(engine,"cyrl",workspace=tmp).turn("/splices J20 K1b 500")["answer"]
    assert chat.turn("/splices J20")["result"]["model"]=="v9"
    reject(chat.turn,"/splices J20 K1b")
    cli=[sys.executable,ROOT/"tools/assistant.py","--json","--source",TRUNKS,"/splices J20 K1b 500"]
    assert json.loads(subprocess.check_output(cli))["result"]["proposed"]==["K2c",77]
    print("PASS assistant, English and both Serbian scripts, JSON")


if __name__=="__main__":
    with TemporaryDirectory() as temp:
        tmp=Path(temp)
        shutil.copytree(ROOT/"models",tmp/"models",ignore=shutil.ignore_patterns("*candidate*"))
        (tmp/graph.BASE).unlink()
        learning(tmp)
        topology(tmp)
        with patch.dict(os.environ,KLIN_GRAPH_BIN=str(BUILD/"debug/graph_splices")):
            topology(tmp)
        interface(tmp)
        report=synthetic(tmp)
        assert report["common"]>=1900 and report["v9"]["fp"]<report["v3"]["fp"]
        assert report["v9"]["tp"]>report["v3"]["tp"] and report["v9"]["fn"]<=15
        assert report["missing"]["correct"]>=65 and report["missing"]["wrong"]==0
        assert report["swapped"]["correct"]>=175 and report["swapped"]["wrong"]<=5
        print(report)
    print("PASS Klin ML 0.9")
