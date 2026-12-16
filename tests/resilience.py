"""End-to-end checks for the 0.4 native planner, feedback and GIS adapter."""
from pathlib import Path
import shutil
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from field import Observations
from planning import Planner
from ops import export

BIN = Path(sys.argv[1])
DATA = ROOT/"examples"/"resilience"


def reject(fn, message):
    try:
        fn()
    except (ValueError,KeyError) as exc:
        assert message in str(exc), (message,str(exc))
    else:
        raise AssertionError(f"expected failure {message}")


def scenarios(tmp):
    planner = Planner(DATA)
    assert planner.outage(["trench:TR01"])["customers"] == ["Home-1","Home-2","Org-A","Org-B"]
    assert planner.outage(["microduct:MD01"])["customers"] == ["Org-A","Org-B"]
    for asset in ("site:J1", "duct:DU01", "trench:TR01"):
        assert len(planner.outage([asset])["affected"]) == 4
    for asset in ("fiber:F2:1","section:D1","site:U1"):
        assert list(planner.outage([asset])["affected"]) == ["PON-1"]
    assert len(planner.outage(["fiber:F1:49"])["affected"]) == 2
    assert not planner.outage(["fiber:F1:48"])["affected"]
    assert len(planner.outage(["cable:T1","section:T1a"])["affected"]) == 2
    assert planner.inventory("B1b")["B1b"] == dict(unknown=0,free=2,used=9,reserved=1,blocked=0)
    initial = planner.inventory()
    primary = planner.backup("TRUNK-A")
    counts = primary["counts"]
    assert counts["paths"] == 900 and counts["eligible"] == 2 and counts["incomplete"] == 48
    assert primary["shared_assets"]["E1a"] == ["trench:TR01"]
    assert primary["shared_assets"]["E2a"] == ["chamber:CH02"]
    assert counts["blocked"] == 12 and counts["reserved"] == 13
    assert [h["fiber"] for h in primary["backup"]["hops"]] == [2,11]
    assert primary["backup"]["length_m"] == 9600
    assert planner.backup("TRUNK-B",["site:CA"])["backup"] is None
    assert planner.backup("TRUNK-A",["section:B1b"])["backup"] is None
    assert planner.backup("PON-1")["backup"] is None
    assert planner.backup("SOUTH")["backup"]["length_m"] == 7000
    incident = planner.restore(["trench:TR01"])
    assert incident["unresolved"] == ["PON-1","PON-2"]
    assert list(incident["proposals"]) == ["TRUNK-A","TRUNK-B"]
    slots = {(h["section"],h["fiber"]) for p in incident["proposals"].values() for h in p["hops"]}
    assert slots == {("B1a",2),("B1b",11),("B1a",4),("B1b",9)}
    partial = planner.restore(["trench:TR01","fiber:B1b:11"])
    assert list(partial["proposals"]) == ["TRUNK-A"]
    assert partial["proposals"]["TRUNK-A"]["hops"][0]["fiber"] == 4
    double = planner.restore(["trench:TR01","cable:B1"])
    assert list(double["proposals"]) == ["SOUTH"] and len(double["unresolved"]) == 4
    assert double["proposals"]["SOUTH"]["hops"][0]["section"] == "E2a"
    assert planner.inventory() == initial and planner.backup("TRUNK-A") == primary
    export(planner.net,incident,"restore",tmp/"route.geojson")
    doc=json.loads((tmp/"route.geojson").read_text())
    assert len(doc["features"]) == 4
    assert doc["features"][1]["properties"]["fiber"] == 11
    assert doc["features"][1]["geometry"]["coordinates"][-1] == planner.net.nodes["CB"]["coords"]
    reject(lambda: planner.outage(["fiber:T1a:577"]),"Nepoznato")
    reject(lambda: planner.backup("TRUNK-A",["cable:MISSING"]),"Nepoznat")
    print("PASS civil risks, capacity, splitter, impact, route independence and joint planning")


def replace_in(tmp, name, before, after):
    text = (DATA/name).read_text()
    assert before in text
    (tmp/name).write_text(text.replace(before,after))


def invalid(tmp):
    for f in DATA.glob("*.csv"):
        shutil.copy(f,tmp)
    replace_in(tmp,"capacity.csv","B1b,11,11,free","B1b,10,11,free")
    reject(lambda:Planner(tmp),"Preklapanje")
    replace_in(tmp,"capacity.csv","B1b,11,11,free","B1b,11,12,free")
    reject(lambda:Planner(tmp),"pogrešan status")
    replace_in(tmp,"capacity.csv","B1b,11,11,free\n","")
    assert Planner(tmp).backup("TRUNK-A")["counts"]["eligible"] == 1
    shutil.copy(DATA/"capacity.csv",tmp)
    replace_in(tmp,"services.csv","CB,T1b,501","CB,T1b,502")
    reject(lambda:Planner(tmp),"exactly one")
    replace_in(tmp,"services.csv","Org-B","Org-A")
    assert Planner(tmp).outage(["section:T1a"])["customers"] == ["Org-A"]
    shutil.copy(DATA/"services.csv",tmp)
    replace_in(tmp,"assets.csv","T1b,TR03,DU03","T1b,TR03,DU01")
    reject(lambda:Planner(tmp),"nadređena")
    replace_in(tmp,"assets.csv","T1b,TR03,DU03,MD03,CH03","T1b,TR03,DU03,MD03,?")
    assert Planner(tmp).backup("TRUNK-A")["missing"] == ["T1b"]
    assert Planner(tmp).outage(["trench:TR09"])["unknown"] == ["TRUNK-A","TRUNK-B"]
    (tmp/"capacity.csv").unlink()
    (tmp/"assets.csv").unlink()
    assert Planner(tmp).backup("TRUNK-A")["backup"] is None
    shutil.copy(DATA/"assets.csv",tmp)
    assert Planner(tmp).backup("TRUNK-A")["counts"]["eligible"] == 0
    shutil.copy(DATA/"capacity.csv",tmp)
    replace_in(tmp,"assets.csv","E1a,TR01","E1a,TR99")
    assert Planner(tmp).backup("TRUNK-A")["backup"]["length_m"] == 7000
    replace_in(tmp,"sections.csv","E1a,E1,","E1a,T1,")
    assert Planner(tmp).backup("TRUNK-A")["backup"]["length_m"] == 9600
    shutil.copy(DATA/"sections.csv",tmp)
    shutil.copy(DATA/"assets.csv",tmp)
    # Invalid wire values must fail in release as well as in the checked build.
    net = Planner(tmp).net
    reject(lambda:net.run(6,8),"invalid mask")
    reject(lambda:net.run(5,*([0]*16),1,99,1,1,1,0),"invalid range")
    print("PASS missing records, unknown risks, inconsistent contracts and invalid inputs")


def feedback(tmp):
    field = Observations(tmp,workspace=tmp)
    counts = field.compare()
    assert counts["pending"]==1 and counts["confirmed"]==23 and counts["mismatches"]==4
    assert {(r["site"],r["fiber"]) for r in counts["records"] if r["mismatch"]} == {
        ("J1","300"),("J1","301"),("J2","114"),("J2","115")}
    reject(lambda:field.learn(),"missing or invalid")
    (tmp/"models").mkdir()
    v3 = tmp/"models"/"splices-v3.bin"
    shutil.copy(ROOT/"models"/v3.name,v3)
    assert field.learn()["training"]==11
    v4 = tmp/"models"/"splices-v4.bin"
    initial = v4.read_bytes()
    scores = field.evaluate()
    assert scores["test"] == 12 and scores["v4"] == dict(tp=2,fp=0,fn=0,tn=10)
    assert len(field.net.review("J2",candidate=True)["warnings"]) == 2
    assert v3.read_bytes()==(ROOT/"models"/v3.name).read_bytes()
    # Modifying a held-out label and a pending measurement cannot change the weights.
    replace_in(tmp,"observations.csv","15,E1b,15,confirmed,test","15,E1b,16,confirmed,test")
    path=tmp/"observations.csv"
    path.write_text(path.read_text().replace("506,T1b,501,pending","506,T1b,502,pending"))
    altered=Observations(tmp,workspace=tmp)
    altered.learn()
    assert v4.read_bytes()==initial
    replace_in(tmp,"observations.csv","15,E1b,15,confirmed,test","15,E1b,15,confirmed,train")
    reject(lambda:Observations(tmp,workspace=tmp),"obuci i testu")
    replace_in(tmp,"observations.csv","301,T1b,301","301,T1b,300")
    reject(lambda:Observations(tmp,workspace=tmp).learn(),"repeated target")
    assert initial==v4.read_bytes()
    print("PASS field comparison, confirmation filter, isolated training and v3 preservation")


if __name__=="__main__":
    for folder in (BIN/"debug",BIN):
        os.environ["KLIN_GIS_BIN"] = str(folder/"transport")
        with TemporaryDirectory(dir=BIN) as temp:
            tmp = Path(temp)
            scenarios(tmp)
            invalid(tmp)
            feedback(tmp)
