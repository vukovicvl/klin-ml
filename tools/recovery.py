"""English-first assistant entry point for a read-only global recovery comparison."""
import re

import ask
from language import check
from optimization import compare
from planning import Planner
import recovery_data
import scenarios
import workflows

SIGNAL=re.compile(r"\b(optimi[zs]|optimal|maximi[zs]|global (?:backup|recovery)|globalni plan)")
TASK=re.compile(r"\b(recover|restor|backup|oporav|rezervn|services restored)")
SEPARATE=re.compile(r"\b(separate trenches|different trenches|without sharing a trench|razlicitim rovovima|odvojenim rovovima|bez zajednickog rova)\b")
QUALIFIER=re.compile(r"\b(trenches|sharing|shared|separat|different|without|independent|except|exclude|avoid|only|or\b|unless|cheap|fastest|priorit|ignore|rovov|rova\b|bez\b|odvojen|razlicit|osim|izuz|ili\b|samo|iskljuc|zanemari)")
COMMANDS={"/optimize","/optimizuj"}


def natural(engine,text,workspace,deny):
    phrase,slots=engine.parse(text)
    # "Backup assignments" is a noun. Keep the imperative "assign" blocked.
    commands=re.sub(r"\bassignments?\b","",phrase)
    check(SIGNAL.search(phrase) and TASK.search(phrase) and not deny.search(commands)
          and not workflows.FORBIDDEN.search(phrase) and not scenarios.OTHER_TASK.search(phrase)
          and not scenarios.COMPARE.search(phrase) and not scenarios.WHY.search(phrase),"optimize")
    check(not QUALIFIER.search(SEPARATE.sub("",phrase)) and not re.search(r"\b(no|not|never|ne|nemoj)\b",phrase),"optimize")
    check(1<=len(slots)<=8 and (len(slots)==1 or scenarios.TOGETHER.search(phrase)),"optimize")
    check(not scenarios.FIBER.search(phrase),"optimize")
    failures=[workflows.failure([slot],phrase) for slot in slots]
    label,score=recovery_data.predict([phrase],workspace)[0]
    check(label=="optimize" and score>=ask.THRESHOLD,"optimize")
    return failures,bool(SEPARATE.search(phrase)),False,score


def explicit(engine,arg):
    check(0<len(arg.encode())<=512,"optimize")
    tokens=arg.split()
    flags=set()
    while tokens and tokens[-1].startswith("--"):
        flag=tokens.pop()
        check(flag in ("--separate-trenches","--require-margin") and flag not in flags,"optimize")
        flags.add(flag)
    groups=" ".join(tokens).split("+")
    check(1<=len(groups)<=8 and all(s.strip() for s in groups),"optimize")
    failures=[scenarios.explicit_failure(engine,s.strip()) for s in groups]
    return failures,"--separate-trenches" in flags,"--require-margin" in flags,None


def answer(engine,request,language,workspace,candidate):
    failures,distinct,require_margin,score=request
    check(len(failures)==len(set(failures)),"optimize")
    fresh=workflows.snapshot(engine)
    check((fresh.folder/"services.csv").is_file(),"services.csv")
    planner=Planner(fresh.source,network=fresh.net)
    incident=planner.outage(failures)
    search,baseline,solution=compare(planner,incident,distinct,require_margin,workspace)
    cases=[]
    for method,plan in (("greedy",baseline),("global",solution)):
        paths=(r["path"] for r in incident["affected"].values())
        case,steps=workflows.review(planner.net,dict(incident=incident,plan=plan),paths,[method],workspace,candidate)
        summary=scenarios.summary(case)
        summary["known_loss_db"]=round(sum(b["loss_db"] for b in plan["budgets"].values() if b),9)
        case.update(id=f"S{len(cases)+1}",summary=summary,steps=steps,method=method,
                    optimal=search["status"]=="optimal" if method=="global" else None)
        case["delta"]=scenarios.difference(cases[0],case) if cases else None
        cases.append(case)
    def say(sr,en,*values):
        return ask.localized(language,sr,en,*values)
    lines=[say("Zajednički izbor rezervi · {0} → {1} od {2} pogođenih usluga.",
               "Global assignment · {0} → {1} proposals for {2} affected services.",
               len(baseline["proposals"]),len(solution["proposals"]),len(incident["affected"]))]
    if search["status"]=="optimal":
        lines.append(say("Optimalno za evidentirane putanje i izabrana ograničenja.",
                         "Optimal for the recorded paths and selected constraints."))
    else:
        lines.append(say("Dostignut limit pretrage. Optimalnost nije potvrđena.",
                         "Search limit reached. Optimality is unverified."))
    lines.append(say("Potreban je poznat proračun sa nenegativnom marginom.",
                     "Known nonnegative margins required.") if require_margin else
                 say("Negativna margina isključuje putanju. Nepoznata margina zahteva proveru.",
                     "Negative margins excluded. Verify unknown margins."))
    lines.append(scenarios.render(cases,language))
    return dict(model="v12",intent="optimize",language=language,read_only=True,
                classifier="recovery-v12" if score is not None else None,score=score,
                steps=["outage","eligible_paths","optical_filter","greedy","global","path_splices","compare"],
                result=dict(search=search,scenarios=cases),answer="\n".join(lines))
