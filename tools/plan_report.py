"""Build a self-contained English comparison for the synthetic four-center example."""
import json
from pathlib import Path

import ask
from assistant import Assistant
from language import ROOT
from planning import Planner
from splice_graph import describe_edge


def report(workspace=ROOT):
    engine=ask.Questions(ROOT/"examples/trunk-plans")
    chat=Assistant(engine,workspace=workspace)
    planner=Planner(engine.source,network=engine.net)
    cases=chat.turn("/compare K1 vs TR20 vs K1+R1")["result"]["scenarios"]
    cases.append(chat.turn("/policy TR20")["result"]["scenarios"][1])
    network={s["id"]:[s["start"],s["end"]] for s in engine.net.sections}
    def path(record):
        return [[h["section"],h["fiber"]] for h in record["hops"]]
    rows=[]
    for case in cases:
        incident,plan=case["incident"],case["plan"]
        failures=set(incident["failures"])
        records=[]
        for name,entry in incident["affected"].items():
            route=plan["proposals"].get(name)
            estimate=plan["budgets"].get(name)
            records.append(dict(name=name,customer=entry["customer"],ends=[entry["path"][k] for k in ("source","destination")],
                                primary=path(entry["path"]),backup=path(route) if route else [],
                                length=route["length_m"] if route else None,margin=estimate["margin_db"] if estimate else None,
                                counts=plan["decisions"][name]["counts"]))
        rows.append(dict(services=records,summary=case["summary"],shared=plan["shared_risks"],
                         cuts=[k for k,v in planner.risks.items() if v & failures],
                         warnings=[w["site"]+" · "+describe_edge(w,"en") for w in case["graph"]["warnings"]]))
    template=Path(__file__).with_name("plan_report.html").read_text(encoding="utf-8")
    data=json.dumps(dict(sections=network,cases=rows),ensure_ascii=False,separators=(",",":"))
    return template.replace("__INVENTORY__",data.replace("<","\\u003c"))


if __name__=="__main__":
    print(report(),end="")
