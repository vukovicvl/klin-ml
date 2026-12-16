"""Measure full native graph parsing and one high-degree closure, including stdout."""
from pathlib import Path
import os
from statistics import median
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from gis import ROOT
import splice_graph as graph


def inventory(arms,depth,capacity):
    # One shared hub. Each spoke includes intermediate express closures and a
    # distinct terminal center. Pair opposite spokes in both orientations.
    sections=[]
    joins=[]
    nodes=[0]
    for arm in range(arms):
        previous=0
        for j in range(depth):
            current=len(nodes)
            nodes.append(int(j==depth-1))
            index=len(sections)
            sections.append(f"{previous} {current} {capacity} 500 {arm}")
            if j:
                joins.append(f"{previous} 2 {index-1} 1 {capacity} {index} 1 {capacity} 0")
            previous=current
    for i in range(arms//2):
        a,b=i*depth,(i+arms//2)*depth
        y,z=(capacity,1) if i%2 else (1,capacity)
        joins.append(f"0 1 {a} 1 {capacity} {b} {y} {z} 0")
    header=f"{len(nodes)} {len(sections)} {len(sections)*capacity} {len(joins)} 0"
    return "\n".join([header," ".join(map(str,nodes)),*sections,*joins,""]).encode()


def measure(binary,data):
    start=time.perf_counter()
    run=subprocess.run(["/usr/bin/time","-f","%M",binary],input=data,cwd=ROOT,capture_output=True,check=True)
    return time.perf_counter()-start,int(run.stderr),run.stdout.decode().splitlines()


if __name__=="__main__":
    old=Path(os.environ.get("KLIN_GIS_BIN",ROOT/"build/transport")).resolve()
    for arms,depth,capacity in ((6,2,576),(20,100,576)):
        wire=inventory(arms,depth,capacity)
        count=arms//2*capacity
        for tag,binary,command in (("v3",old,b"3 0\n"),("v9",graph.binary(),b"0 0 0\n")):
            runs=[measure(binary,wire+command) for _ in range(3)]
            for _,_,lines in runs:
                assert lines[-1].split()[:3]==["S",str(count),"0"]
                if tag=="v9":
                    assert len(lines)==arms//2+1
                    assert all(int(r.split()[-1])==capacity and int(r.split()[3])>0 and
                               int(r.split()[4])>0 for r in lines[:-1])
            seconds=median(t for t,_,_ in runs)
            print(f"{tag} centers={arms} sections={arms*depth} fiber_sections={arms*depth*capacity} "
                  f"splices={count} median_ms={seconds*1000:.1f} splices_per_second={count/seconds:.1f} "
                  f"peak_rss_KiB={max(rss for _,rss,_ in runs)}",flush=True)
