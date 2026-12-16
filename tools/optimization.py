"""Shared physical capacity and optical constraints for the native Klin assignment search."""
from collections import defaultdict
from dataclasses import dataclass

import language as lang
from language import check
from queries import budget, joint_counts, optical_parameters, optical_records
import workflows

LIMIT=1_000_000


@dataclass
class Option:
    paths: list
    estimate: dict | None
    resources: tuple

    def cost(self):
        loss=round(self.estimate["loss_db"]*1000) if self.estimate else 0
        return int(self.estimate is None),loss,self.paths[0]["length_m"],self.resources


def solve(capacities,rows,workspace=lang.ROOT,limit=LIMIT):
    """Send compact resource indices only. The returned choices are relative to each row."""
    if not rows:
        return dict(status="optimal",probes=0,limit=limit),[],[]
    count=sum(len(row) for row in rows)
    width=sum(len(option[3]) for row in rows for option in row)
    lines=[f"{len(rows)} {len(capacities)} {count} {width} {limit}"," ".join(map(str,capacities))]
    for row in rows:
        lines.append(str(len(row)))
        for unknown,loss,meters,claims in row:
            lines.append(" ".join(map(str,(unknown,loss,meters,len(claims),*claims))))
    result=lang.native("optimize","\n".join(lines).encode(),workspace).splitlines()
    check(len(result)==len(rows)+1,"Missing assignment rows.")
    status,work=result[0].decode().split()
    check(status in ("optimal","limited") and 0<=int(work)<=limit,"Invalid assignment status.")
    pairs=[tuple(map(int,line.split())) for line in result[1:]]
    for row,pair in zip(rows,pairs,strict=True):
        check(len(pair)==2 and all(-1<=j<len(row) for j in pair),"Invalid assignment index.")
    return dict(status=status,probes=int(work),limit=limit),[i for i,_ in pairs],[j for _,j in pairs]


def fibers(path):
    # Crossing a splice can change fiber number. Opposite directions consume the same capacity.
    return frozenset((hop["section"],hop["fiber"]) for hop in path["hops"])


def trenches(planner,path):
    return {asset for hop in path["hops"] for asset in planner.risks[hop["section"]]
            if asset.startswith("trench:")}


def groups(planner,name,failures):
    item=planner.candidates(name,failures)
    if item.get("missing"):
        return dict(status="incomplete_primary",missing=item["missing"]),[]
    # Only whole, unsplit paths with identical sections and join costs are interchangeable.
    # Known busy, unknown-state and failed strands were filtered in Klin before grouping.
    pools=defaultdict(list)
    for path in item["candidates"]:
        sections=tuple(h["section"] for h in path["hops"])
        joins=tuple(sorted(joint_counts(planner.net,path).items()))
        pools[sections,joins].append(path)
    return item["evidence"],sorted(pools.values(),key=lambda paths:paths[0]["length_m"])


class Inventory:
    def __init__(self,planner,incident,distinct,require_margin):
        self.planner=planner
        self.failures=incident["failures"]
        self.optics=optical_records(planner,incident["affected"])
        self.distinct=distinct
        self.require_margin=require_margin
        self.capacities=[]
        self.resources={}
        self.owner={}
        self.cache={}
        self.evidence={}
        self.options={}

    def resource(self,key,capacity):
        if key not in self.resources:
            self.resources[key]=len(self.capacities)
            self.capacities.append(capacity)
        return self.resources[key]

    def claims(self,paths):
        # Check exact physical membership even for reversed routes. In an unsplit
        # terminal graph a strand has only one possible end-to-end traversal.
        members=frozenset(fibers(path) for path in paths)
        check(len(members)==len(paths),"Duplicate fiber path.")
        pool=self.resource(members,len(paths))
        for member in members:
            for strand in member:
                check(self.owner.setdefault(strand,pool)==pool,"Partially overlapping fiber groups.")
        claims=[pool]
        if self.distinct:
            for trench in sorted(trenches(self.planner,paths[0])):
                claims.append(self.resource(trench,1))
        return tuple(sorted(claims))

    def choices(self,name):
        primary=self.planner.routes[name]
        key=primary["source"],primary["destination"],tuple(h["section"] for h in primary["hops"])
        if key not in self.cache:
            detail,pools=groups(self.planner,name,self.failures)
            self.cache[key]=detail,[(paths,self.claims(paths)) for paths in pools]
        detail,pools=self.cache[key]
        try:
            params=optical_parameters(self.optics[name])
        except ValueError as exc:
            if str(exc)!="optics.csv":
                raise
            params=None
        options=[]
        negative=unknown=0
        for paths,claims in pools:
            estimate=budget(self.planner,name,paths[0],params=params) if params else None
            if estimate is None:
                unknown+=len(paths)
                if self.require_margin:
                    continue
            elif estimate["margin_db"]<0:
                negative+=len(paths)
                continue
            options.append(Option(paths,estimate,claims))
        self.evidence[name]=dict(detail,negative_margin=negative,unknown_margin=unknown,
                                 admissible=sum(len(opt.paths) for opt in options))
        self.options[name]=options

    def materialize(self,choices):
        proposals,estimates,unresolved,decisions={},{},{},{}
        used=set()
        users=defaultdict(list)
        for (name,options),index in zip(self.options.items(),choices,strict=True):
            detail=decisions[name]=self.evidence[name].copy()
            if index<0:
                if options:
                    detail["status"]="competition"
                elif detail.get("counts",{}).get("eligible"):
                    detail["status"]="optical"
                unresolved[name]=dict(missing=detail.get("missing",[]),counts=detail.get("counts"))
                continue
            option=options[index]
            for resource in option.resources:
                users[resource].append(name)
                check(len(users[resource])<=self.capacities[resource],"Assignment exceeds capacity.")
            path=next((p for p in option.paths if used.isdisjoint(fibers(p))),None)
            check(path,"Conflicting physical assignments.")
            used.update(fibers(path))
            proposals[name]=path
            estimates[name]=option.estimate
            detail.update(status="selected",selected_m=path["length_m"])
        for name in unresolved:
            decisions[name]["blocked_by"]=sorted({other for opt in self.options[name] for r in opt.resources
                if len(users[r])==self.capacities[r] for other in users[r]})
        shared=workflows.shared_risks(self.planner,proposals)
        check(not self.distinct or not any(k.startswith("trench:") for k in shared),"Shared trench.")
        return dict(proposals=proposals,budgets=estimates,unresolved=unresolved,decisions=decisions,
                    distinct_trenches=self.distinct,require_margin=self.require_margin,shared_risks=shared)


def compare(planner,incident,distinct=False,require_margin=False,workspace=lang.ROOT,limit=LIMIT):
    check(len(incident["affected"])<=512,"Global assignment supports up to 512 affected services.")
    inventory=Inventory(planner,incident,distinct,require_margin)
    for name in incident["affected"]:
        inventory.choices(name)
    rows=[[option.cost() for option in choices] for choices in inventory.options.values()]
    search,first,best=solve(inventory.capacities,rows,workspace,limit)
    search.update(options=sum(map(len,rows)),resources=len(inventory.capacities),
                  eligible_paths=sum(e["admissible"] for e in inventory.evidence.values()))
    return search,inventory.materialize(first),inventory.materialize(best)
