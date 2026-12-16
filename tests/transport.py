"""End-to-end checks run against the native Klin executables in a private directory."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
from gis import Network
from geo import inventory

BIN = Path(sys.argv[1])
DATA = ROOT/"examples/transport"


def native(wire, ok=True, cwd=ROOT):
    result = subprocess.run([os.environ["KLIN_GIS_BIN"]], cwd=cwd, input=wire, text=True, capture_output=True)
    assert result.returncode == (0 if ok else 1), (result.returncode, result.stderr, result.stdout[:250])
    return result.stdout if ok else result.stderr


def chain(n, capacity, query):
    data = [f"{n+1} {n} {n*capacity} {n-1} 0", "1 " + "0 "*(n-1) + "1"]
    data.extend(f"{i} {i+1} {capacity} 500 0" for i in range(n))
    data.extend(f"{i} 2 {i-1} 1 {capacity} {i} 1 {capacity} 0" for i in range(1,n))
    return "\n".join([*data, query, ""])


def benchmark():
    for n, cap in [(128,576), (2000,576)]:
        for query in ["0", f"1 0 0 {cap}"]:
            wire = chain(n, cap, query)
            start = time.monotonic()
            proc = subprocess.run(["/usr/bin/time", "-f", "%M", BIN/"transport"],
                                  text=True, input=wire, capture_output=True, check=True)
            elapsed = time.monotonic()-start
            fields = proc.stdout.split()
            if query == "0":
                assert fields == ["A", str(2*(n-1)*cap), "0", "0", "-1"]
            else:
                assert len(fields) == n+3 and fields[:3] == ["P", "0", str(n*500)]
            print(f"sections={n} fibers={cap} fiber_sections={n*cap} mode={query[0]} "
                  f"seconds={elapsed:.4f} peak_rss_kib={proc.stderr.strip()}")


def routes():
    net = Network(DATA)
    audit = net.audit()
    assert audit["fiber_sections"] == 3060 and audit["cycle_edges"] == 0
    assert audit["centers"] == 3 and audit["unjoined_at_closures"] == 335
    junction = net.closure("J1")
    assert len(junction["cables"]) == 6 and junction["cables"]["T1b"]["joined"] == 480
    for a, b, count in [("CA","CB",672), ("CA","CC",48)]:
        forward = net.query("between",[a,b])
        backward = net.query("between",[b,a])
        assert len(forward) == len(backward) == count
        def signature(path):
            return tuple((e["section"],e["fiber"]) for e in path["hops"])
        assert {signature(p) for p in forward} == {signature(p)[::-1] for p in backward}
    summary = net.query("corridors",["CA","CB"])
    assert len(summary["corridors"]) == 5 and sum(c["paths"] for c in summary["corridors"]) == 672
    assert summary["shared_sites"] == ["J1"] and not summary["shared_sections"]
    assert net.corridors([])["shared_sites"] == []
    assert len(net.paths((4,))) == 2133
    assert Network(DATA/"network.geojson").wire == net.wire
    straight, = net.query("trace",["CA","T1a",501])
    assert straight["length_m"] == 10000 and [e["fiber"] for e in straight["hops"]] == [501]*3
    reversed_group, = net.query("trace",["CA","T1a",49])
    assert reversed_group["hops"][-1]["fiber"] == 96
    split = net.query("trace",["CC","T2a",49])
    assert {(p["destination"],p["length_m"]) for p in split} == {("U1",12200),("U2",12400)}
    back, = net.query("trace",["U1","F2",1])
    assert back["destination"] == "CC" and back["length_m"] == 12200
    open_path, = net.query("trace",["CB","T1c",49])
    assert open_path["status"] == "open" and open_path["destination"] == "J1"
    exported = net.export([back])["features"]
    assert exported[0]["geometry"]["coordinates"][0] == net.nodes["U1"]["coords"]
    assert exported[-1]["properties"]["fiber"] == 49
    review = net.review("J1")
    assert review["scored"] == 528
    assert {145,146} <= {w["first"] for w in review["warnings"] if w["left"]=="T2a"}
    assert net.query("trace",["CC","T2a",49]) == split


def validation():
    base = "3 2 8 1 0\n1 0 1\n0 1 4 30 0\n2 1 4 20 1\n"
    row = "1 1 0 1 4 1 4 1 0\n"
    assert native(base+row+"1 0 0 1") == "P 0 50 0 15\n"
    for bad in ["1 1 0 0 4 1 4 1 0", "1 1 0 1 5 1 4 1 0", "1 1 0 1 4 1 3 1 0",
                "0 1 0 1 4 1 4 1 0", "1 2 0 1 4 1 1 4 0", "1 1 0 1 4 0 4 1 0"]:
        assert "links #1" in native(base+bad+"\n0", False)
    assert "already connected" in native(base.replace("8 1 0","8 2 0")+row+row+"0",False)
    assert "two outputs" in native(base.replace("8 1 0","8 1 1")+"1 4 0 1 1 1 1 1 1\n0",False)
    assert "multiple inputs" in native(base.replace("8 1 0","8 2 1")+
        "1 4 0 1 1 1 1 1 1\n1 4 0 2 2 1 2 2 1\n0",False)
    for text in ["","-1","0 0 0 0 0", "1 1 2000001 0 0", "2147483648", base+row+"1 0 2 1",
                 base+row+"1 8 0 1",base+row+"0 1",base+row+"1 0 0 0",base+row+"1 0 0 5"]:
        assert native(text,False)
    ring = "3 3 3 3 0\n0 0 0\n0 1 1 10 0\n1 2 1 20 1\n2 0 1 30 2\n" + \
           "1 1 0 1 1 1 1 1 0\n2 1 1 1 1 2 1 1 0\n0 1 2 1 1 0 1 1 0\n"
    assert native(ring+"0").split()[3] == "2"
    assert native(ring+"1 0 0 1").split() == ["P","2","60","0","2","4"]
    # Revisit a closure on a different section. This is still a finite path.
    revisit = ("4 4 4 3 0\n1 0 0 1\n0 1 1 1 0\n1 2 1 1 1\n2 1 1 1 2\n1 3 1 1 3\n"
               "1 1 0 1 1 1 1 1 0\n2 1 1 1 1 2 1 1 0\n1 1 2 1 1 3 1 1 0\n1 0 0 1")
    assert native(revisit).split() == ["P","0","4","0","2","4","6"]
    assert len(native(chain(160,576,"1 0 0 576")).split()) == 163


def geojson(tmp):
    src = tmp/"network.geojson"
    shutil.copy(DATA/"links.csv",tmp)
    original = Network(DATA)
    doc = inventory(original.nodes, original.segments)
    src.write_text(json.dumps(doc))
    assert Network(src).wire == original.wire
    segment = next(f for f in doc["features"] if f["properties"]["id"] == "T1a")
    del segment["properties"]["length_m"]
    segment["geometry"]["coordinates"].insert(1,[20.35,44.81])
    src.write_text(json.dumps(doc))
    net = Network(src)
    assert net.segments["T1a"]["estimated"] and 2400 < net.segments["T1a"]["length_m"] < 4000
    assert len(net.export(net.query("trace",["CA","T1a",1]))["features"][0]["geometry"]["coordinates"]) == 3
    segment["geometry"]["coordinates"].reverse()
    src.write_text(json.dumps(doc))
    try:
        Network(src)
    except ValueError as exc:
        assert "Krajevi" in str(exc)
    else:
        raise AssertionError("inverted geometry accepted")


def learning(tmp):
    (tmp/"models").mkdir()
    # Explicit tracing must work in a directory without any ML weights.
    wire = chain(3,12,"1 0 0 1")
    assert native(wire,cwd=tmp).startswith("P 0 1500")
    assert "missing" in native(chain(3,12,"3 1"),False,tmp)
    subprocess.run([BIN/"train_splices"],cwd=tmp,check=True)
    line = subprocess.check_output([BIN/"evaluate_splices"],cwd=tmp,text=True)
    print(line.strip())
    counts = dict(kv.split("=") for kv in line.split())
    assert int(counts["tp"]) >= 32 and int(counts["fp"]) < 24
    assert sum(int(x) for x in counts.values()) == 7776
    assert list((tmp/"models").iterdir()) == [tmp/"models"/"splices-v3.bin"]


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[2] == "benchmark":
        benchmark()
    else:
        with tempfile.TemporaryDirectory(dir=BIN) as temp:
            for target in (BIN/"debug",BIN):
                os.environ["KLIN_GIS_BIN"] = str(target/"transport")
                routes()
                validation()
            geojson(Path(temp))
            learning(Path(temp))
        print("PASS transport, bidirectional paths, splitters, cycles, geometry and splice review")
