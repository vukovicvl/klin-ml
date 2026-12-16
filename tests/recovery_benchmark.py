"""Five fresh processes per network, including the Transformer, graph and GIS calls."""
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"examples/allocation"
QUESTION="Optimize recovery for trench TR01."


def stress(folder):
    """64 flexible services first, followed by 64 dependent on the shortest corridor."""
    shutil.copytree(SOURCE,folder)
    capacity=folder/"capacity.csv"
    lines=capacity.read_text().splitlines()[:5]
    lines.extend(["X1a,1,64,free","X1b,81,144,free","Y1a,1,64,free","Y1b,1,64,free",
                  "Z1a,1,144,blocked","Z1b,1,144,blocked"])
    capacity.write_text("\n".join(lines)+"\n")
    services=folder/"services.csv"
    optics=folder/"optics.csv"
    contracts=[services.read_text().splitlines()[0]]
    params=[optics.read_text().splitlines()[0]]
    for trunk,start,end,left,right in (("W","CA","CB","P1a","P1b"),("E","CB","CA","P2b","P2a")):
        for i in range(1,65):
            name=f"{trunk}-{i}"
            contracts.append(f"{name},Org-{name},{start},{left},{i},{end},{right},{i}")
            params.append(f"{name},0,-18,0.25,0.08,0.35,0,1.20,3.00")
    services.write_text("\n".join(contracts)+"\n")
    optics.write_text("\n".join(params)+"\n")


def measure(source,expected):
    cmd=["/usr/bin/time","-f","%M",sys.executable,"tools/assistant.py","--source",source,"--json",QUESTION]
    start=time.perf_counter()
    p=subprocess.run(cmd,cwd=ROOT,capture_output=True,check=True)
    ms=1000*(time.perf_counter()-start)
    answer=json.loads(p.stdout)
    result=answer["result"]
    rows=result["scenarios"]
    counts=[row["summary"]["proposals"] for row in rows]
    assert counts==expected and result["search"]["status"]=="optimal" and answer["classifier"]=="recovery-v12"
    hops=[(h["section"],h["fiber"]) for path in rows[1]["plan"]["proposals"].values() for h in path["hops"]]
    assert len(hops)==len(set(hops))==2*expected[1]
    return ms,int(p.stderr),result["search"]


if __name__=="__main__":
    with TemporaryDirectory() as tmp:
        large=Path(tmp)/"stress"
        stress(large)
        for network,expected in ((SOURCE,[2,3]),(large,[64,128])):
            runs=[measure(network,expected) for _ in range(5)]
            print(network.name,"greedy/global",*expected,
                  f"median_ms={statistics.median(r[0] for r in runs):.1f}",
                  f"peak_RSS_KiB={max(r[1] for r in runs)}",runs[0][2])
