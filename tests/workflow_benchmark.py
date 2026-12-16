"""Time actual CLI requests, including GIS traversal, graph checks and JSON output."""
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
QUERIES=[
    ("resilience","restore","If cable T1 breaks, which services are affected and which independent backup paths are available?"),
    ("trunks","inspect","Check J20 for suspicious splices."),
    ("trunks","peer","Which fiber should K1b 500 connect to at J20?"),
    ("trunks","corridor_review","Check the splices along the paths that connect CA and CB."),
]


PLANS=[
    ("resilience","compare","Compare outages on cable T1 and trench TR01."),
    ("resilience","combined","What happens if T1 and B1 fail together?"),
    ("resilience","policy","Compare recovery for T1 with and without separate trenches."),
    ("resilience","explain","Why was section E1a rejected as a backup for TRUNK-A?"),
    ("trunk-plans","policy","Compare recovery for TR20 with and without separate trenches."),
]


def measure(source,expected,text,classifier):
    command=["/usr/bin/time","-f","%M",sys.executable,"tools/assistant.py","--source","examples/"+source,"--json",text]
    start=time.perf_counter()
    p=subprocess.run(command,cwd=ROOT,capture_output=True,check=True)
    ms=1000*(time.perf_counter()-start)
    result=json.loads(p.stdout)
    if result["intent"]!=expected or result["classifier"]!=classifier:
        raise RuntimeError(result)
    return ms,int(p.stderr)


if __name__=="__main__":
    plans="--plans" in sys.argv
    for source,expected,text in (PLANS if plans else QUERIES):
        runs=[measure(source,expected,text,"plans-v11" if plans else "workflows-v10") for _ in range(5)]
        name=f"{source} {expected}" if plans else expected
        print(f"{name} median_ms={statistics.median(m for m,_ in runs):.1f} "
              f"max_RSS_KiB={max(r for _,r in runs)}")
