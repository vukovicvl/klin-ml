"""Build an offline comparison from both policies of the synthetic TR01 inventory."""
import json
from pathlib import Path

from assistant import Assistant
from language import ROOT
from queries import Questions


def result(case):
    plan=case["plan"]
    rows=[]
    for name,affected in case["incident"]["affected"].items():
        path=plan["proposals"].get(name)
        estimate=plan["budgets"].get(name)
        decision=plan["decisions"][name]
        rows.append(dict(service=name,customer=affected["customer"],available=decision["admissible"],
                         fibers=[f'{h["section"]}#{h["fiber"]}' for h in path["hops"]] if path else [],
                         meters=path["length_m"] if path else 0,via=path["hops"][0]["end"] if path else None,
                         margin=estimate["margin_db"] if estimate else None,blocked=decision.get("blocked_by",[])))
    return dict(rows=rows,summary=case["summary"],trenches=[k[7:] for k in plan["shared_risks"] if k.startswith("trench:")])


def report(workspace=ROOT):
    chat=Assistant(Questions(ROOT/"examples/allocation"),workspace=workspace)
    data=[]
    for flags in (""," --separate-trenches"):
        answer=chat.turn("/optimize TR01"+flags)["result"]
        data.append([result(case) for case in answer["scenarios"]])
    template=Path(__file__).with_name("allocation_report.html").read_text(encoding="utf-8")
    return template.replace("__DATA__",json.dumps(data,separators=(",",":")).replace("<","\\u003c"))


if __name__=="__main__":
    print(report(),end="")
