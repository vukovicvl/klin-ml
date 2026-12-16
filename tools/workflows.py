"""Read-only integration of the workflow Transformer, GIS planner and splice GNN."""
from collections import defaultdict
import itertools
import re

import ask
from geo import check, geometry
from network_memory import fingerprint
from planning import Planner
from queries import budget
import splice_graph
import workflow_data


# Only send requests for these operations to the multi-step classifier.
# Ordinary language queries keep the 0.8 dispatch and review protocol.
FAILURE=re.compile(r"\b(break|cut\b|fail|outage|damage|fault|offline|affected|loss of service|broken|prekid|prekin|puk|otkaz|kvar|pogod)")
BACKUP=re.compile(r"\b(backup|back up|alternat|standby|rerout|diverse path|protect|rezervn|nezavisn)")
RESTORE=re.compile(r"\b(restor|recovery|oporav|obnovi|uspostav)")
SPLICE=re.compile(r"\b(splic|join|connection|peer|strand|fiber|fibre|core|spoj|prespoj|varov|vlak|vez)")
REVIEW=re.compile(r"\b(suspici|swapp|wrong|incorrect|inconsistent|unusual|bad\b|error|missing|questionable|review|audit|inspect|sumnjiv|pogres|nelogic|zamenjen|neisprav|nedostaj|pregledaj)")
CHECK=re.compile(r"\b(check|proveri)\b.*\b(splices?\b|spojev|prespoj)")
PEER=re.compile(r"\b(peer|should|likely|predict|match|be connected|be spliced|drugi kraj|treba|predlozi|predvidi|spaja|spojiti)")
SEPARATE=re.compile(r"\b(without sharing (?:a |the same )?trench|without using the same trench|separate trenches|different trenches|bez zajednickog rova|razlicitim rovovima)")
FORBIDDEN=re.compile(r"\b(apply|execute|repair|fix|switch|reroute now|rewire|upisi|primeni|izvrsi|prespoji\b|popravi|rezervisi)\b")


def requested(query):
    phrase=query.phrase
    kinds=[k for k,_ in query.slots]
    if kinds==["service"]:
        # A service backup alone is already covered by the 0.8 planner.
        return False
    if RESTORE.search(phrase) or (FAILURE.search(phrase) and BACKUP.search(phrase)):
        return True
    if "number" in kinds and "section" in kinds and "site" in kinds and PEER.search(phrase):
        return True
    return bool(CHECK.search(phrase) or (SPLICE.search(phrase) and REVIEW.search(phrase)))


def classify(query,workspace):
    phrase=query.phrase
    check(not FORBIDDEN.search(phrase),"other")
    label,score=workflow_data.predict([phrase],workspace)[0]
    check(label!="single" and score>=ask.THRESHOLD,"workflow")
    kinds=sorted(k for k,_ in query.slots)
    # A confident model can still select an operation with the wrong scope.
    if label=="restore":
        check(RESTORE.search(phrase) or (FAILURE.search(phrase) and BACKUP.search(phrase)),"workflow")
    else:
        check(not FAILURE.search(phrase) and not RESTORE.search(phrase),"workflow")
        expected={"peer":["number","section","site"],"inspect":["site"],"corridor_review":["site","site"]}
        check(kinds==expected[label],"workflow")
    return label,score


def failure(slots,phrase):
    if len(slots)==1:
        kind,name=slots[0]
        check(kind not in ("service","number"),"outage")
        return kind+":"+name
    if sorted(k for k,_ in slots)==["number","section"]:
        check(re.search(r"\b(vlak|fiber|fibre|strand|core)",phrase),"outage")
        ids=dict(slots)
        return f"fiber:{ids['section']}:{ids['number']}"
    raise ValueError("outage")


def service_plan(planner,names,failures,distinct,*,explain=False):
    proposals={}
    unresolved={}
    budgets={}
    decisions={}
    for service,item in planner.joint(names,failures,distinct,explain=explain):
        if explain:
            decisions[service]=item.get("evidence") or dict(status="incomplete_primary",missing=item["missing"])
        path=item["backup"]
        if path is None:
            unresolved[service]=dict(missing=item.get("missing",[]),counts=item.get("counts"))
            continue
        proposals[service]=path
        # Use the service's optical assumptions on the proposed path only.
        try:
            budgets[service]=budget(planner,service,path)
        except ValueError as exc:
            if str(exc)!="optics.csv":
                raise
            budgets[service]=None
    result=dict(proposals=proposals,unresolved=unresolved,budgets=budgets,
                distinct_trenches=distinct,shared_risks=shared_risks(planner,proposals))
    if explain:
        result["decisions"]=decisions
    return result


def shared_risks(planner,proposals):
    shared=defaultdict(list)
    for service,path in proposals.items():
        risks=set().union(*(planner.risks[h["section"]] for h in path["hops"]))
        risks-={"site:"+path[k] for k in ("source","destination")}
        for risk in sorted(risks):
            shared[risk].append(service)
    return {k:v for k,v in shared.items() if len(v)>1}


def snapshot(engine):
    fresh=ask.Questions(engine.source)
    check(fingerprint(fresh.net)==fingerprint(engine.net) and fresh.catalog==engine.catalog,
          "Network changed. Restart the session.")
    return fresh


def review(net,result,paths,steps,workspace,candidate):
    plan=result.get("plan")
    if plan and plan["proposals"]:
        paths=itertools.chain(paths,plan["proposals"].values())
        steps.append("backup_budget")
    result["graph"]=splice_graph.review_paths(net,paths,workspace,candidate)
    return result,steps+["path_splices"]


def recovery(planner,failures,distinct,workspace,candidate,*,explain=False):
    incident=planner.outage(failures)
    plan=service_plan(planner,incident["affected"],failures,distinct,explain=explain)
    paths=(row["path"] for row in incident["affected"].values())
    return review(planner.net,dict(incident=incident,plan=plan),paths,["outage","joint_backup"],workspace,candidate)


def run(engine,query,label,workspace,candidate):
    fresh=snapshot(engine)
    net=fresh.net
    slots=query.slots
    ids=dict(slots)
    phrase=query.phrase
    distinct=bool(SEPARATE.search(phrase))
    steps=[]
    if label in ("inspect","peer"):
        site=ids["site"]
        check(net.nodes[site]["kind"]=="closure","closure")
        if label=="inspect":
            closure=net.closure(site)
            data=splice_graph.scan(net,site,workspace,candidate)
            return dict(closure=closure,graph=data),["closure","splice_review"]
        key=(site,ids["section"],ids["number"])
        result,=splice_graph.probe(net,[key],workspace,candidate)
        result["model"]="v9-candidate" if candidate else "v9"
        result["cable"]=net.segments[ids["section"]]["cable"]
        return dict(graph=result),["endpoint","peer_prediction"]
    if label=="restore":
        spec=failure(slots,phrase)
        check((fresh.folder/"services.csv").is_file(),"services.csv")
        planner=Planner(fresh.source,network=net)
        return recovery(planner,[spec],distinct,workspace,candidate)
    else:
        sites=[name for _,name in slots]
        check(len(set(sites))==2 and all(net.nodes[s]["kind"]=="center" for s in sites),"corridors")
        paths=net.query("between",sites)
        summary=net.corridors(paths)
        for row in summary["corridors"]:
            row["cables"]=list(dict.fromkeys(net.segments[s]["cable"] for s in row["sections"]))
        result=dict(centers=sites,corridors=summary)
        steps=["corridors"]
        plan=None
        if BACKUP.search(phrase):
            if (fresh.folder/"services.csv").is_file():
                planner=Planner(fresh.source,network=net)
                names=[k for k,s in planner.services.items() if {s["source"],s["destination"]}==set(sites)]
                if names:
                    plan=service_plan(planner,names,[],distinct)
                    steps.append("joint_backup")
            result["plan"]=plan
    return review(net,result,paths,steps,workspace,candidate)


def render(label,result,language):
    def say(sr,en,*values):
        return ask.localized(language,sr,en,*values)

    graph=result["graph"]
    if label=="peer":
        return splice_graph.describe(graph,language)
    if label=="inspect":
        return ask.respond("closure",result["closure"],language)+"\n"+splice_graph.describe(graph,language)
    lines=[]
    if label=="restore":
        incident=result["incident"]
        lines.append(ask.respond("outage",incident,language))
        for service,record in incident["affected"].items():
            lines.append(f'{service} · {record["customer"]} · {ask.route(record["path"])}')
    else:
        lines.append(ask.respond("corridors",result["corridors"],language))
        if "plan" in result and result["plan"] is None:
            lines.append(say("Nema evidencije usluga za ovaj par centrala. Raspoloživost rezervnih trasa nije potvrđena.",
                             "No service records for these centers. Backup availability is unverified."))
    plan=result.get("plan")
    if plan and (plan["proposals"] or plan["unresolved"]):
        lines.append(say("Predlozi rezervnih trasa bez rezervacije vlakana.",
                         "Proposed backup routes. No fibers reserved."))
        if plan["distinct_trenches"]:
            lines.append(say("Predlozi moraju koristiti različite rovove.",
                             "Proposals must use separate trenches."))
        for service,path in plan["proposals"].items():
            line=f'{service} · {ask.route(path)} · {path["length_m"]} m'
            b=plan["budgets"][service]
            if b is None:
                line+=say(" · optički budžet nepoznat"," · optical budget unavailable")
            else:
                line+=say(" · procenjeni gubitak {0} dB, margina {1} dB",
                          " · estimated loss {0} dB, margin {1} dB",
                          f'{b["loss_db"]:.2f}',f'{b["margin_db"]:.2f}')
                if b["margin_db"]<0:
                    line+=say(" · nedovoljna margina"," · insufficient margin")
            lines.append(line)
        for service,item in plan["unresolved"].items():
            reason=say("Nema potvrđene nezavisne rezerve.","No verified independent backup.")
            if item["missing"]:
                reason+=say(" Nepotpuni podaci za {0}."," Incomplete inventory for {0}.",", ".join(item["missing"]))
            lines.append(service+" · "+reason)
        if plan["shared_risks"]:
            lines.append(say("Zajednički rizici rezervnih trasa uključuju {0}.",
                             "Backup routes share these risks — {0}.",", ".join(plan["shared_risks"])))
    lines.append(say("Na putanjama je ocenjeno {0} spojeva, za proveru {1}, bez dovoljno podataka {2}.",
                     "Path splices · {0} scored, {1} flagged for review, {2} with insufficient evidence.",
                     graph["scored"],len(graph["warnings"]),graph["skipped"]))
    for row in graph["warnings"]:
        lines.append(row["site"]+" · "+splice_graph.describe_edge(row,language))
    return "\n".join(lines)


def answer(engine,query,workspace,candidate=False,explicit=False):
    if explicit:
        label,score="restore",None
    else:
        label,score=classify(query,workspace)
    result,steps=run(engine,query,label,workspace,candidate)
    return dict(intent=label,model="v10",classifier=None if explicit else "workflows-v10",
                score=score,entities=query.slots,language=query.language,continued=query.continued,
                read_only=True,steps=steps,result=result,answer=render(label,result,query.language))


def geojson(net,response):
    """Export recorded geometry only. Suggestions remain attributes, never new links."""
    if response.get("model") in ("v11","v12") and response["intent"] in ("compare","combined","policy","optimize"):
        features=[]
        scenarios=[]
        for case in response["result"]["scenarios"]:
            layer=export_layer(net,case,"restore")
            scenario=dict(scenario=case["id"],failures=case["incident"]["failures"],
                          distinct_trenches=case["plan"]["distinct_trenches"])
            if "method" in case:
                scenario.update(method=case["method"],optimal=case["optimal"],
                                require_margin=case["plan"]["require_margin"])
            for feature in layer["features"]:
                feature["properties"].update(scenario)
            features.extend(layer["features"])
            scenarios.append(dict(**scenario,unknown=layer["unknown"],unresolved=layer["unresolved"],
                                  summary=case["summary"],delta=case["delta"]))
        return dict(type="FeatureCollection",features=features,workflow=response["intent"],read_only=True,
                    scenarios=scenarios)
    check(response.get("model")=="v10","GeoJSON requires a workflow request.")
    return export_layer(net,response["result"],response["intent"])


def export_layer(net,result,label):
    check(all(s["coords"] for s in net.sections),"A topology-only source has no geometry to export.")
    features=[]
    plan=result.get("plan") or {}
    routes=[(name,"affected",row["path"]) for name,row in result.get("incident",{}).get("affected",{}).items()]
    routes.extend((name,"proposed",path) for name,path in plan.get("proposals",{}).items())
    for feature in net.export([path for _,_,path in routes])["features"]:
        prop=feature["properties"]
        service,role,_=routes[prop["route"]-1]
        prop.update(service=service,role=role)
        if role=="proposed":
            estimate=plan["budgets"][service]
            prop["margin_db"]=estimate["margin_db"] if estimate else None
            prop["shared_risks"]=sorted(k for k,v in plan["shared_risks"].items() if service in v)
        features.append(feature)
    for index,row in enumerate(result.get("corridors",{}).get("corridors",[]),1):
        for step,name in enumerate(row["sections"],1):
            s=net.segments[name]
            start=result["centers"][0] if step==1 else row["via"][step-2]
            coords=s["coords"] if start==s["start"] else s["coords"][::-1]
            features.append(geometry("LineString",coords,role="corridor",route=index,step=step,
                                     section=name,cable=s["cable"],paths=row["paths"],total_m=row["length_m"]))
    graph=result["graph"]
    if "site" in graph:
        features.append(geometry("Point",net.nodes[graph["site"]]["coords"],role="site",site=graph["site"]))
    for row in ([graph] if "source" in graph else graph["warnings"]):
        features.append(geometry("Point",net.nodes[row["site"]]["coords"],role="review",site=row["site"],
                                 source=splice_graph.name(row["source"]),stored=splice_graph.name(row["stored"]),
                                 proposed=splice_graph.name(row["proposed"]),risk=row["risk"]))
    return dict(type="FeatureCollection",features=features,workflow=label,read_only=True,
                unknown=result.get("incident",{}).get("unknown",[]),unresolved=list(plan.get("unresolved",{})))
