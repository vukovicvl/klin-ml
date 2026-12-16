"""Benchmark two disjoint native routes with a known bottleneck in the reserve."""
from pathlib import Path
import subprocess
import sys
import time


def inventory(n, capacity):
    # Endpoints 0 and 1 are shared. Every intermediate closure is distinct.
    sections, joins = [], []
    for branch in range(2):
        sites = [0]+list(range(2+branch*(n-1), 2+(branch+1)*(n-1)))+[1]
        for j in range(n):
            sections.append(f"{sites[j]} {sites[j+1]} {capacity} 500 {branch}")
            if j:
                i = branch*n+j
                joins.append(f"{sites[j]} 2 {i-1} 1 {capacity} {i} 1 {capacity} 0")
    return "\n".join([f"{2*n} {2*n} {2*n*capacity} {len(joins)} 0",
                      "1 1 "+"0 "*(2*n-2),*sections,*joins,""])


def benchmark(binary, n=1000, capacity=576):
    graph=inventory(n,capacity)
    # A single failure in the primary. All registered services traverse it.
    masks=["0"]*(2*n)
    masks[n//2]="4"
    requests=["5"," ".join(masks),"0","12"]+[f"0 0 {i} 1 {n-1} {i}" for i in range(1,13)]
    # Every primary section shares risk. An interior span of the reserve
    # has a single free strand. No hop-by-hop switching of fibers is valid.
    flags="5 "*n+"0 "*n
    ranges=[f"{s} 1 {capacity} 3" for s in range(n)]
    for s in range(n,n*2):
        if s==n+n//2:
            ranges.extend([f"{s} 1 {capacity-1} 2",f"{s} {capacity} {capacity} 1"])
        else:
            ranges.append(f"{s} 1 {capacity} 1")
    plan=["6",flags,str(len(ranges)),*ranges,"0 1"]
    for mode,rows in [("outage",requests),("backup",plan)]:
        wire=graph+"\n".join(rows)
        start=time.monotonic()
        result=subprocess.run(["/usr/bin/time","-f","%M",binary], input=wire,
                              text=True, capture_output=True, check=True)
        duration=time.monotonic()-start
        lines=result.stdout.splitlines()
        if mode=="outage":
            assert len(lines)==12 and all(s.startswith(f"P 3 {500*n} ") for s in lines)
        else:
            assert len(lines)==2 and lines[0].split()[:3]==["B",str(2*capacity),"1"]
            path=lines[1].split()[3:]
            assert len(path)==n
            assert all(int(e)==2*((n+i)*capacity+capacity-1) for i,e in enumerate(path))
        print(f"mode={mode} sections={2*n} fiber_sections={2*n*capacity} seconds={duration:.4f} peak_rss_kib={result.stderr.strip()}")


if __name__=="__main__":
    benchmark(Path(sys.argv[1])/"transport")
