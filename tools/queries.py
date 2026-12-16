"""Read-only GIS calculations for the intent interface. No command strings are executed."""
from collections import Counter,defaultdict
from decimal import Decimal
from itertools import groupby
from pathlib import Path
import re

from geo import check, csv_rows
from gis import Network
from language import canonical, key, words
from planning import Planner, CIVIL, COUNTS, STATES

OPTICS="service tx_dbm rx_min_dbm fiber_db_km splice_db patch_db split_db other_db reserve_db"
SERVICES="id customer source section fiber destination last_section last_fiber"


def inventory(planner, section):
    row=planner.inventory(section)[section]
    ranges=defaultdict(list)
    first=1
    for code,group in groupby(planner.state[section]):
        last=first+sum(1 for _ in group)-1
        ranges[STATES[code]].append(str(first) if first==last else f"{first}–{last}")
        first=last+1
    return dict(**row,ranges=dict(ranges))


def connection(net, before, after):
    """Look up the actual join in either direction. Count only the branch traversed."""
    for r in net.links:
        if r["site"]!=before["end"]:
            continue
        a,b=before,after
        if r["left"]==b["section"]:
            a,b=b,a
        if r["left"]!=a["section"] or r["right"]!=b["section"]:
            continue
        first,last=int(r["first"]),int(r["last"])
        start,stop=int(r["to_first"]),int(r["to_last"])
        if first<=a["fiber"]<=last and b["fiber"]==start+(a["fiber"]-first)*(1 if start<=stop else -1):
            return r["kind"]
    raise ValueError("missing join")


def optical_records(planner,names):
    """Read the relevant service parameters once for the entire comparison."""
    records=defaultdict(list)
    path=planner.folder/"optics.csv"
    if names and path.is_file():
        for row in csv_rows(path,OPTICS):
            if row["service"] in names:
                records[row["service"]].append(row)
    return records


def optical_parameters(records):
    check(len(records)==1,"optics.csv")
    params={}
    for k,v in records[0].items():
        if k=="service":
            continue
        check(re.fullmatch(r"-?[0-9]{1,6}(?:\.[0-9]{1,6})?",v),"optics.csv")
        params[k]=Decimal(v)
        check(k in ("tx_dbm","rx_min_dbm") or params[k]>=0,"optics.csv")
    return params


def joint_counts(net,path):
    nodes=path["hops"]
    return Counter(connection(net,a,b) for a,b in zip(nodes,nodes[1:]))


def budget(planner, service, path=None, *, params=None):
    if path is None:
        path=planner.routes[service]
    if params is None:
        params=optical_parameters(optical_records(planner,{service})[service])
    nodes=path["hops"]
    joints=joint_counts(planner.net,path)
    losses={"fiber":Decimal(path["length_m"])*params["fiber_db_km"]/1000, "other":params["other_db"]}
    for kind in ("splice","patch","split"):
        losses[kind]=joints[kind]*params[kind+"_db"]
    total=sum(losses.values())
    rx=params["tx_dbm"]-total
    remaining=rx-params["rx_min_dbm"]-params["reserve_db"]
    return dict(service=service,length_m=path["length_m"],estimated=any(h["estimated"] for h in nodes),
                counts=dict(joints),components_db={k:float(v) for k,v in losses.items()},
                loss_db=float(total),rx_dbm=float(rx),reserve_db=float(params["reserve_db"]),
                margin_db=float(remaining))


class Questions:
    def __init__(self,source):
        self.source=Path(source)
        self.folder=self.source if self.source.is_dir() else self.source.parent
        self.net=Network(source)
        self.catalog=defaultdict(set)
        def add(kind,name):
            self.catalog[key(name)].add((kind,name))
        for name in self.net.nodes:
            add("site",name)
        for s in self.net.sections:
            add("section",s["id"])
            add("cable",s["cable"])
        if (self.folder/"services.csv").is_file():
            for r in csv_rows(self.folder/"services.csv",SERVICES):
                add("service",r["id"])
        if (self.folder/"assets.csv").is_file():
            for r in csv_rows(self.folder/"assets.csv","section trench duct microduct chamber"):
                for k in CIVIL:
                    if r[k] not in ("-","?",""):
                        add(k,r[k])

    def parse(self,text):
        check(len(text.encode())<=512 and not re.search(r"[;|$`{}<>/\\\n\r]",text),"question")
        check(not re.search(r"(?:^|\s)[+-]\d|\d[.,]\d",text),"number")
        slots,plain=[],[]
        check("?" not in text.strip()[:-1],"question")
        tokens=words(text)
        for index,word in enumerate(tokens):
            candidates=self.catalog.get(key(word))
            if candidates:
                exact=[p for p in candidates if p[1]==word]
                choices=exact or list(candidates)
                previous=key(tokens[index-1]) if index else ""
                if previous.startswith(("deonic","section")):
                    choices=[p for p in choices if p[0]=="section"]
                elif previous.startswith(("kabl","cable")):
                    choices=[p for p in choices if p[0]=="cable"]
                check(choices,"ID "+word)
                check(len(choices)==1,"ambiguous ID "+word)
                slots.append(choices[0])
            elif re.fullmatch("[0-9]+",word):
                check(1<=int(word)<=2000000,"number")
                slots.append(("number",int(word)))
            elif any(ch.isdigit() for ch in word) or "-" in word or "_" in word:
                raise ValueError("ID "+word)
            elif word.isupper() and len(word)>1 and key(word) not in ("gis","odf","otdr","gpon","pon","rx","tx","db","dbm"):
                check(len(word)>3 or text.isupper(),"ID "+word)
                plain.append(word)
            else:
                plain.append(word)
        return canonical(plain), slots

    def execute(self, intent, slots):
        ids=defaultdict(list)
        for kind,name in slots:
            ids[kind].append(name)
        types=sorted(kind for kind,_ in slots)
        sites=ids["site"]
        pair=types==["site","site"] and sites[0]!=sites[1]
        if intent=="closure":
            check(types==["site"],"closure")
            return self.net.closure(sites[0])
        if intent=="trace":
            check(types==["number","section","site"],"trace")
            return self.net.query("trace",[sites[0],ids["section"][0],ids["number"][0]])
        if intent=="corridors":
            check(pair,"corridors")
            return self.net.query("corridors",sites)
        check((self.folder/"services.csv").is_file(),"services.csv")
        if intent=="outage":
            if types==["number","section"]:
                return Planner(self.source).outage([f'fiber:{ids["section"][0]}:{ids["number"][0]}'])
            check(len(slots)==1 and types[0] not in ("number","service"),"outage")
            return Planner(self.source).outage([slots[0][0]+":"+slots[0][1]])
        if intent=="capacity":
            check(pair or types in (["section"],["cable"]),"capacity")
            planner=Planner(self.source)
            if pair:
                # Use the planner's continuity and splitter checks, without a primary to avoid.
                stats,*_=self.net.run(6,*([0]*len(self.net.sections)),*planner.ranges(set(),set()),
                                      self.net.node[sites[0]],self.net.node[sites[1]])
                counts=dict(zip(COUNTS,map(int,stats.split()[1:]),strict=True))
                return dict(sites=sites,free_paths=counts["eligible"],counts=counts)
            sections=ids["section"] or [s["id"] for s in self.net.sections if s["cable"]==ids["cable"][0]]
            return dict(sections={s:inventory(planner,s) for s in sections})
        if intent=="budget":
            check(types==["service"],"budget")
            return budget(Planner(self.source),ids["service"][0])
        if intent=="backup":
            check(pair or types==["service"],"backup")
            planner=Planner(self.source)
            services=ids["service"]
            if pair:
                services=[k for k,r in planner.services.items() if {r["source"],r["destination"]}==set(sites)]
                check(0<len(services)<=16,"backup")
            return {s:planner.backup(s) for s in services}
        raise ValueError("other")
