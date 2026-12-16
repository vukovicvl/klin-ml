"""Generate local what-if scenarios for the supplied synthetic example only."""
import json
import sys
from pathlib import Path

from gis import ROOT
from planning import Planner


def compact(path):
    return dict(meters=path["length_m"],
                steps=[[h["section"],h["fiber"]] for h in path["hops"]])


def scenario(planner, failures):
    recovery = planner.restore(failures)
    assets, strands = planner.incident(failures)
    down = [s for s,risk in planner.risks.items() if risk & assets]
    return dict(down=down, strands=sorted(strands), customers=len(recovery["customers"]),
                unresolved=recovery["unresolved"], unknown=recovery["unknown"],
                proposals={k:compact(p) for k,p in recovery["proposals"].items()})


def main():
    planner = Planner(ROOT/"examples"/"resilience")
    objects = sorted(set().union(*planner.risks.values()))
    extra = ["fiber:F2:1","fiber:T1a:501","trench:TR01 fiber:B1b:11","trench:TR01 cable:B1"]
    scenarios = {key:scenario(planner,key.split()) for key in objects+extra}
    services = {k:dict(user=s["customer"],start=s["source"],end=s["destination"],
                       path=compact(planner.routes[k])) for k,s in planner.services.items()}
    data = json.dumps(dict(services=services,scenarios=scenarios),ensure_ascii=False,separators=(",",":"))
    template = Path(__file__).with_name("ops_report.html").read_text(encoding="utf-8")
    dest = Path(sys.argv[1])
    dest.parent.mkdir(exist_ok=True,parents=True)
    dest.write_text(template.replace("__CASES__",data.replace("<","\\u003c")),encoding="utf-8")
    print(f"{dest}  {len(scenarios)} scenarija, {len(services)} usluga")


if __name__ == "__main__":
    main()
