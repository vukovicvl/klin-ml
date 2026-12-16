"""Read-only outage scenarios and evidence from the native backup search."""
import re

import ask
import language as lang
from language import check
import plan_data
from planning import Planner
import splice_graph
import workflows

COMMANDS={"/compare":"compare","/simulate":"combined","/policy":"policy","/why":"explain"}
ALIASES={"/uporedi":"/compare","/simuliraj":"/simulate","/politika":"/policy","/zasto":"/why",
         "/zašto":"/why","/pokreni":"/run"}
COMPARE=re.compile(r"\b(compare|contrast|difference between|which (?:outage|failure|cut)|versus|upored|razlik)")
TOGETHER=re.compile(r"\b(simultaneous|together|at the same time|both|combined|double cut|joint loss|istovremeno|zajedno|u isto vreme|odjednom|oba\b)")
POLICY=re.compile(r"\b(separate trenches|different trenches|shared trench|trench (?:sharing|separation)|a shared trench|odvojenim rov|razlicitim rov|zajednickog rov|istog rov)")
WHY=re.compile(r"\b(why|explain|the reasons for|the decision on|the choice of|zasto|objasni)\b")
CHOICE=re.compile(r"\b(cho|select|accept|reject|exclu|skip|izabr|odbij|odba|prihvac|rezerv|alternate|reserve route)")
FIBER=re.compile(r"\b(vlak|fiber|fibre|strand|core)")
OTHER_TASK=re.compile(r"\b(capacity|length|budget|margin|losses|splic|trace|free|price|distance|owner|optical power|kapacitet|duzin|budzet|slobod|spoj|prati|cena)")
SEQUENCE=re.compile(r"\s+(?:(?:and\s+)?then|(?:i\s+)?zatim|(?:и\s+)?затим)\s+",re.I)


def signals(phrase):
    if WHY.search(phrase) and (CHOICE.search(phrase) or workflows.BACKUP.search(phrase)):
        return "explain"
    if COMPARE.search(phrase):
        return "policy" if POLICY.search(phrase) else "compare"
    if TOGETHER.search(phrase) and (workflows.FAILURE.search(phrase) or
            re.search(r"\b(go down|joint loss|otkaz|strada)",phrase)):
        return "combined"
    return None


def natural(engine,text,workspace,deny):
    phrase,slots=engine.parse(text)
    label=signals(phrase)
    check(label and not workflows.FORBIDDEN.search(phrase) and not OTHER_TASK.search(phrase),"scenario")
    allowed=re.sub(r"\b(explain|objasni)\b","",phrase) if label=="explain" else phrase
    check(not deny.search(allowed),"other")
    predicted,score=plan_data.predict([phrase],workspace)[0]
    check(predicted==label and score>=ask.THRESHOLD,"scenario")
    if label=="explain":
        check(not workflows.FAILURE.search(phrase) and not COMPARE.search(phrase),"scenario")
        check(bool(FIBER.search(phrase))==any(k=="number" for k,_ in slots),"scenario")
        return label,explanation(slots),score
    if label=="compare":
        check(not TOGETHER.search(phrase) and not workflows.SEPARATE.search(phrase),"scenario")
        check(workflows.FAILURE.search(phrase) or workflows.RESTORE.search(phrase)
              or re.search(r"\b(impact|losing|uticaj|posledic)",phrase),"scenario")
    if label=="combined":
        check(not POLICY.search(phrase) and not workflows.SEPARATE.search(phrase),"scenario")
    check(not FIBER.search(phrase),"scenario")
    # Only explicit groups can bind a strand number to a particular section.
    specs=[workflows.failure([slot],phrase) for slot in slots]
    groups=[[s] for s in specs] if label=="compare" else [specs]
    if label=="policy":
        check(len(specs)==1,"scenario")
    return label,groups,score


def identifier(engine,token):
    parts=token.split(":")
    check(1<=len(parts)<=2 and all(parts),"scenario")
    name=parts[-1]
    choices=[item for item in engine.catalog.get(lang.key(name),())
             if len(parts)==1 or item[0]==parts[0]]
    check(choices,"ID "+token)
    exact=[item for item in choices if item[1]==name]
    choices=exact or choices
    check(len(choices)==1,"ambiguous ID "+name)
    return choices[0]


def explicit_failure(engine,token):
    if token.startswith("fiber:"):
        parts=token.split(":")
        check(len(parts)==3 and re.fullmatch("[1-9][0-9]{0,6}",parts[2]),"number")
        _,section=identifier(engine,"section:"+parts[1])
        return f"fiber:{section}:{parts[2]}"
    return workflows.failure([identifier(engine,token)],"")


def explanation(slots):
    ids=dict(slots)
    check(len(ids)==len(slots) and "service" in ids,"scenario")
    service=ids.pop("service")
    if not ids:
        return service,()
    if set(ids)=={"cable"}:
        return service,("cable",ids["cable"])
    check(set(ids) in ({"section"},{"section","number"}),"scenario")
    return service,("section",ids["section"])+((ids["number"],) if "number" in ids else ())


def explicit(engine,cmd,arg):
    check(0<len(arg.encode())<=512,"scenario")
    label=COMMANDS[cmd]
    if label=="explain":
        words=arg.split()
        check(1<=len(words)<=3,"scenario")
        slots=[identifier(engine,w) for w in words[:2]]
        if len(words)==3:
            check(re.fullmatch("[1-9][0-9]{0,6}",words[2]),"number")
            slots.append(("number",int(words[2])))
        return label,explanation(slots),None
    groups=re.split(r"\s+vs\s+",arg,flags=re.I) if label=="compare" else [arg]
    return label,[[explicit_failure(engine,s.strip()) for s in g.split("+")] for g in groups],None


def cases(label,groups):
    check(1<=len(groups)<=8 and all(1<=len(g)<=8 and len(set(g))==len(g) for g in groups),"scenario")
    check(len({frozenset(g) for g in groups})==len(groups),"scenario")
    if label=="compare":
        check(len(groups)>=2,"scenario")
    elif label=="combined":
        check(len(groups)==1 and len(groups[0])>=2,"scenario")
    else:
        check(label=="policy" and len(groups)==1,"scenario")
        return [(groups[0],False),(groups[0],True)]
    return [(group,False) for group in groups]


def summary(result):
    plan=result["plan"]
    incident=result["incident"]
    return dict(customers=len(incident["customers"]),affected=len(incident["affected"]),
                unknown=len(incident["unknown"]),proposals=len(plan["proposals"]),
                unresolved=len(plan["unresolved"]),route_m=sum(p["length_m"] for p in plan["proposals"].values()),
                negative_margin=[k for k,b in plan["budgets"].items() if b and b["margin_db"]<0],
                unknown_margin=[k for k,b in plan["budgets"].items() if b is None],
                warnings=len(result["graph"]["warnings"]))


def difference(first,current):
    a,b=first["incident"],current["incident"]
    old,new=first["plan"],current["plan"]
    # A service with unknown impact is never counted as clearly unaffected.
    uncertain=set(a["unknown"]) | set(b["unknown"])
    previous,now=old["proposals"],new["proposals"]
    return dict(baseline=first["id"],
                newly_affected=sorted(b["affected"].keys()-a["affected"].keys()-uncertain),
                no_longer_affected=sorted(a["affected"].keys()-b["affected"].keys()-uncertain),
                became_unknown=sorted(set(b["unknown"])-set(a["unknown"])),
                became_known=sorted(set(a["unknown"])-set(b["unknown"])),
                lost_backup=sorted(previous.keys() & new["unresolved"].keys()),
                gained_backup=sorted(now.keys() & old["unresolved"].keys()),
                changed_route=sorted(k for k in now.keys() & previous.keys() if now[k]!=previous[k]))


REASONS={
    "shared":("zajednički rizik","shared risk"),
    "incomplete":("nepotpuna evidencija","incomplete inventory"),
    "failed":("prekid","failed asset"),"unknown":("nepoznato stanje","unknown state"),
    "reserved":("rezervisano","reserved"),"used":("zauzeto","in use"),
    "blocked":("blokirano","blocked"),"splitter":("razdelnik","splitter"),
}
STATUS={
    "no_path":("Nijedna povezana putanja ne prolazi ovuda.","No connected path matches this selection."),
    "selected":("Izabrana je najkraća dozvoljena putanja. Vlakna su slobodna, bez zajedničkog rizika sa glavnom trasom.",
                "Selected the shortest eligible path. Its fibers are free and it shares no recorded risk with the primary route apart from endpoints."),
    "equal_length":("Dozvoljena putanja iste dužine. Prva pronađena ima prednost.",
                    "Eligible tie. The first path found wins."),
    "longer":("Dozvoljena putanja je duža od izabrane.","The eligible path is longer than the selected one."),
    "rejected":("Nijedna od ovih putanja ne ispunjava uslove.","None of these paths meet the constraints."),
}


def explain_text(result,language):
    def say(sr,en,*values):
        return ask.localized(language,sr,en,*values)
    lines=[result["service"]+" · "+say("Pojedinačni proračun bez prekida.","Standalone search without failures.")]
    path=result["backup"]
    if path:
        lines.append(f'{ask.route(path)} · {path["length_m"]} m')
    if result.get("missing"):
        lines.append(say("Nepotpuna evidencija glavne trase za {0}.","Incomplete primary inventory for {0}.",
                         ", ".join(result["missing"])))
        return "\n".join(lines)
    data=result["evidence"]
    counts=data["counts"]
    if data["scope"]:
        lines.append(" · ".join(map(str,data["scope"])))
    lines.append(say(*STATUS[data["status"]]))
    if counts["paths"]:
        lines.append(say("Prihvatljivo {0} od {1}.","Eligible paths {0} of {1}.",counts["eligible"],counts["paths"]))
    if data["status"]=="longer":
        lines.append(say("Najkraća prihvatljiva putanja u izboru ima {0} m.",
                         "Shortest eligible path in scope is {0} m.",data["shortest_m"]))
    for reason,example in data["examples"].items():
        where=f'{example["section"]}#{example["fiber"]}'
        assets=", ".join(example.get("assets",[]))
        lines.append(f'{say(*REASONS[reason])} · {counts[reason]} · {where}'+(" · "+assets if assets else ""))
    if len(data["examples"])>1:
        lines.append(say("Jedna putanja može imati više razloga za odbijanje.","A path may fail multiple checks."))
    return "\n".join(lines)


DELTA={
    "newly_affected":("dodatno pogođeni","newly affected"),
    "no_longer_affected":("više nisu pogođeni","no longer affected"),
    "became_unknown":("uticaj postaje neizvestan","impact now unknown"),
    "became_known":("uticaj sada poznat","impact now known"),
    "lost_backup":("gube predlog rezerve","lost proposal"),
    "gained_backup":("dobijaju predlog rezerve","gained proposal"),
    "changed_route":("druga trasa","route changed"),
}


def render(scenarios,language):
    def say(sr,en,*values):
        return ask.localized(language,sr,en,*values)
    lines=[say("Simulacija bez rezervacije vlakana.","Simulation only. No fibers reserved.")]
    for case in scenarios:
        incident,plan,graph=case["incident"],case["plan"],case["graph"]
        title=case["id"]+" · "+" + ".join(incident["failures"])
        if case.get("method")=="greedy":
            title+=say(" · redom po uslugama"," · greedy assignment")
        elif case.get("method")=="global":
            title+=say(" · zajednička optimizacija"," · global assignment")
        if plan["distinct_trenches"]:
            title+=say(" · odvojeni rovovi"," · separate trenches")
        lines.extend([title,ask.respond("outage",incident,language),
                      say("Predlozi {0} · bez rezerve {1}","Proposals {0} · unresolved {1}",
                          len(plan["proposals"]),len(plan["unresolved"]))])
        for service,path in plan["proposals"].items():
            budget=plan["budgets"][service]
            margin=(say("margina {0} dB","margin {0} dB",f'{budget["margin_db"]:.2f}') if budget else
                    say("nepoznata margina","unknown margin"))
            if budget and budget["margin_db"]<0:
                margin+=say(" · nedovoljno"," · insufficient")
            lines.append(f'{service} · {ask.route(path)} · {path["length_m"]} m · {margin}')
        for service in plan["unresolved"]:
            info=plan["decisions"][service]
            reason=say("bez potvrđene rezerve","no verified backup")
            if info.get("missing"):
                reason+=say(" · nepotpuni podaci za {0}"," · missing inventory for {0}",", ".join(info["missing"]))
            if info.get("status")=="optical":
                reason+=say(" · optički uslovi nisu ispunjeni"," · optical requirements unmet")
            if info.get("blocked_by"):
                reason+=say(" · sukob sa {0}"," · conflicts with {0}",", ".join(info["blocked_by"]))
            if info.get("avoided_trenches"):
                reason+=say(" · isključeni rovovi {0}"," · excluded trenches {0}",", ".join(info["avoided_trenches"]))
            lines.append(service+" · "+reason)
        if plan["shared_risks"]:
            lines.append(say("Zajednički rizici predloga · {0}","Shared backup risks · {0}",", ".join(plan["shared_risks"])))
        lines.append(say("Spojevi · ocenjeno {0}, za proveru {1}, bez dovoljno podataka {2}.",
                         "Splices · {0} scored, {1} flagged, {2} unverified.",
                         graph["scored"],len(graph["warnings"]),graph["skipped"]))
        for row in graph["warnings"]:
            lines.append(row["site"]+" · "+splice_graph.describe_edge(row,language))
        if case["delta"]:
            changes=[say(*label)+" "+", ".join(case["delta"][k]) for k,label in DELTA.items() if case["delta"][k]]
            lines.append(say("U odnosu na {0} · {1}","Compared with {0} · {1}",case["delta"]["baseline"],
                             " · ".join(changes) or say("iste pogođene usluge i predlozi","same impact and proposals")))
    return "\n".join(lines)


def answer(engine,request,language,workspace,candidate):
    label,params,score=request
    options=cases(label,params) if label!="explain" else []
    fresh=workflows.snapshot(engine)
    check((fresh.folder/"services.csv").is_file(),"services.csv")
    planner=Planner(fresh.source,network=fresh.net)
    if label=="explain":
        service,scope=params
        result=planner.backup(service,focus=scope)
        text=explain_text(result,language)
        steps=["backup","explain"]
    else:
        scenarios=[]
        for index,(failures,distinct) in enumerate(options,1):
            case,steps=workflows.recovery(planner,failures,distinct,workspace,candidate,explain=True)
            case.update(id=f"S{index}",summary=summary(case),steps=steps)
            case["delta"]=difference(scenarios[0],case) if scenarios else None
            scenarios.append(case)
        result=dict(scenarios=scenarios)
        steps=["simulate"]*len(scenarios)+(["compare"] if len(scenarios)>1 else [])
        text=render(scenarios,language)
    return dict(intent=label,model="v11",classifier="plans-v11" if score is not None else None,
                score=score,read_only=True,language=language,steps=steps,result=result,answer=text)
