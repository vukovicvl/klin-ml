"""Local inventory adapter for the native Klin service and backup queries."""
from collections import Counter
from itertools import groupby
from pathlib import Path

from geo import check, csv_rows, ident, integer
from gis import Network

CIVIL = ("trench", "duct", "microduct", "chamber")
STATES = ("unknown", "free", "reserved", "used", "blocked")
COUNTS = ("paths", "eligible", "shared", "incomplete", "failed", "unknown",
          "reserved", "used", "blocked", "splitter")


class Planner:
    def __init__(self, source, *, network=None):
        self.net = network if network is not None else Network(source)
        check(self.net.total <= 2000000,"Previše vlakana")
        self.folder = Path(source) if Path(source).is_dir() else Path(source).parent
        self.risks, self.incomplete = self.assets()
        self.state = self.capacity()
        self.services = self.contracts()
        self.routes = self.trace(set(), set())
        for name, path in self.routes.items():
            for hop in path["hops"]:
                section, fiber = hop["section"], hop["fiber"]
                values = self.state[section]
                check(values[fiber-1] in (0, 3), f"{name} aktivna veza ima pogrešan status {section}#{fiber}")
                values[fiber-1] = 3

    def assets(self):
        risks = {s["id"]: {"section:"+s["id"], "cable:"+s["cable"],
                           "site:"+s["start"], "site:"+s["end"]} for s in self.net.sections}
        found, incomplete, parents = set(), set(), {}
        src = self.folder/"assets.csv"
        for row in csv_rows(src, "section trench duct microduct chamber") if src.exists() else ():
            name = row["section"]
            check(name in risks, f"Nepoznata deonica {name}")
            found.add(name)
            for k in CIVIL:
                value = row[k]
                if value in ("?", ""):
                    incomplete.add(name)
                elif value != "-":
                    risks[name].add(k+":"+ident(value))
            for child, parent in (("microduct","duct"), ("duct","trench")):
                if row[child] in ("-", "?", ""):
                    continue
                check(row[parent] != "-", f"Nedostaje nadređeni objekat za {row[child]}")
                if row[parent] in ("?", ""):
                    continue
                key = (child, row[child])
                check(parents.setdefault(key,row[parent]) == row[parent],
                      f"Dva nadređena objekta za {child} {row[child]}")
        return risks, incomplete | (risks.keys()-found)

    def capacity(self):
        states = {s["id"]: bytearray(s["fibers"]) for s in self.net.sections}
        src = self.folder/"capacity.csv"
        for row in csv_rows(src, "section first last state") if src.exists() else ():
            name = row["section"]
            start, stop = integer(row["first"])-1, integer(row["last"])
            check(name in states and start < stop <= len(states[name]), f"Neispravan opseg {name}")
            check(row["state"] in STATES[1:], f'Nepoznat status {row["state"]}')
            check(not any(states[name][start:stop]), f"Preklapanje opsega {name}")
            states[name][start:stop] = bytes([STATES.index(row["state"])])*(stop-start)
        return states

    def contracts(self):
        services = {}
        names = "id customer source section fiber destination last_section last_fiber"
        for row in csv_rows(self.folder/"services.csv", names):
            key = ident(row["id"])
            check(key not in services, f"Dupla usluga {key}")
            ident(row["customer"])
            for field in ("fiber","last_fiber"):
                row[field] = integer(row[field])
            services[key] = row
        return services

    def incident(self, failures):
        known = set().union(*self.risks.values())
        assets, fibers = set(), set()
        for spec in failures:
            if spec.startswith("fiber:"):
                _, name, num = spec.split(":")
                fiber = integer(num)
                check(name in self.state and fiber <= len(self.state[name]), f"Nepoznato vlakno {spec}")
                fibers.add((name,fiber))
            else:
                check(spec in known, f"Nepoznat objekat {spec}")
                assets.add(spec)
        return assets, fibers

    def trace(self, assets, fibers):
        node, index = self.net.node, self.net.index
        risks = [4 if assets & group else 0 for group in self.risks.values()]
        args = [5, *risks, len(fibers)]
        for name, fiber in sorted(fibers):
            args.extend((index[name],fiber,fiber,5))
        args.append(len(self.services))
        for r in self.services.values():
            args.extend((node[r["source"]], index[r["section"]], r["fiber"],
                         node[r["destination"]], index[r["last_section"]], r["last_fiber"]))
        return dict(zip(self.services, self.net.paths(args), strict=True))

    def outage(self, failures):
        check(failures, "Navedi objekat prekida")
        assets, fibers = self.incident(failures)
        paths = self.trace(assets, fibers)
        civil = any(a.split(":")[0] in CIVIL for a in assets)
        hit, uncertain, customers = {}, [], set()
        for key, path in paths.items():
            if path["status"] == "affected":
                customer = self.services[key]["customer"]
                customers.add(customer)
                hit[key] = dict(customer=customer, path=path)
            elif civil and any(h["section"] in self.incomplete for h in path["hops"]):
                uncertain.append(key)
        return dict(failures=failures, affected=hit, customers=sorted(customers),
                    unknown=uncertain, total=len(paths))

    def inventory(self, section=None):
        names = [section] if section else self.state.keys()
        data = {}
        for name in names:
            counts = Counter(self.state[name])
            data[name] = {key: counts[i] for i,key in enumerate(STATES)}
        return data

    def ranges(self, failed, held):
        ranges = []
        overrides = {}
        for group, code in ((held,2),(failed,5)):
            for name, fiber in group:
                overrides.setdefault(name,{})[fiber] = code
        for i, (name, values) in enumerate(self.state.items()):
            if name in overrides:
                values = values.copy()
                for fiber, code in overrides[name].items():
                    values[fiber-1] = code
            first = 1
            for code, group in groupby(values):
                last = first+sum(1 for _ in group)-1
                if code:
                    ranges.extend((i,first,last,code))
                first = last+1
        return [len(ranges)//4,*ranges]

    def focus_args(self, focus):
        """Encode all paths (), a cable, or a section with an optional 1-based fiber."""
        if not focus:
            return (1,0,0)
        kind,name,*fiber=focus
        if kind=="section":
            check(name in self.net.index and len(fiber)<=1,"Unknown section.")
            n=integer(fiber[0]) if fiber else 0
            check(n<=self.net.segments[name]["fibers"],"Fiber outside section capacity.")
            return (2,self.net.index[name],n)
        check(kind=="cable" and not fiber,"Expected a section or cable.")
        section=next((i for i,s in enumerate(self.net.sections) if s["cable"]==name),None)
        check(section is not None,"Unknown cable.")
        return (3,section,0)

    def evidence(self,line,scope,selected,common,assets,broken,held,avoid):
        tag,shortest,*fields=line.split()
        check(tag=="D" and len(fields)==18,"Invalid planner evidence.")
        counts=dict(zip(COUNTS,map(int,fields[:10]),strict=True))
        examples={}
        for reason,end in zip(COUNTS[2:],map(int,fields[10:]),strict=True):
            check((end>=0)==(counts[reason]>0),"Inconsistent planner evidence.")
            if end<0:
                continue
            hop=self.net.hop(end)
            section,fiber=hop["section"],hop["fiber"]
            example=dict(section=section,fiber=fiber)
            if reason=="shared":
                example["assets"]=sorted(common & self.risks[section])
                example["held_trenches"]=sorted(avoid & self.risks[section])
            if reason=="failed":
                example["assets"]=sorted(assets & self.risks[section])
                if (section,fiber) in broken:
                    example["assets"].append(f"fiber:{section}:{fiber}")
            if reason=="reserved":
                example["held_in_plan"]=(section,fiber) in held
            examples[reason]=example
        eligible_length=int(shortest) or None
        if not counts["paths"]:
            status="no_path"
        elif not counts["eligible"]:
            status="rejected"
        elif not scope or any(h[scope[0]]==scope[1] and (len(scope)==2 or h["fiber"]==int(scope[2]))
                              for h in selected["hops"]):
            status="selected"
        elif eligible_length==selected["length_m"]:
            status="equal_length"
        else:
            status="longer"
        return dict(scope=scope,status=status,counts=counts,examples=examples,shortest_m=eligible_length,
                    avoided_trenches=sorted(avoid))

    def backup(self, name, failures=(), held=(), avoid=(), *, focus=None):
        return self._search(name,failures,held,avoid,focus,False)

    def candidates(self,name,failures=()):
        """All unsplit eligible paths before assignments to other services."""
        return self._search(name,failures,(),(),(),True)

    def _search(self,name,failures,held,avoid,focus,collect):
        assets, broken = self.incident(failures)
        selection=self.focus_args(focus) if focus is not None else ()
        primary = self.routes[name]
        involved = {h["section"] for h in primary["hops"]}
        missing = sorted(self.incomplete & involved)
        if missing:
            return dict(service=name, primary=primary, backup=None, missing=missing)
        common = set().union(*(self.risks[s] for s in involved))
        common -= {"site:"+primary[k] for k in ("source","destination")}
        common.update(avoid)
        masks = []
        for section, risks in self.risks.items():
            flag = 1 if common & risks else 0
            if section in self.incomplete:
                flag |= 2
            if assets & risks:
                flag |= 4
            masks.append(flag)
        origin, end = (self.net.node[primary[k]] for k in ("source","destination"))
        mode=12 if collect else 11 if selection else 6
        lines=self.net.run(mode,*masks,*self.ranges(broken,held),*selection,origin,end)
        if collect:
            # Mode 12 streams viable paths as found, followed by the two audit rows.
            detail=lines.pop()
            stats=lines.pop()
        else:
            stats=lines.pop(0)
            if selection:
                detail=lines.pop(0)
        check(stats.startswith("B "),"Missing backup counts.")
        counts = dict(zip(COUNTS,map(int,stats.split()[1:]),strict=True))
        paths = self.net.decode(lines)
        check(len(paths) == (counts["eligible"] if collect else int(counts["eligible"] > 0)),
              "Nedosledan izbor rezerve")
        conflicts = {s: sorted(common & risk) for s, risk in self.risks.items() if risk & common}
        result=dict(service=name, primary=primary, backup=min(paths,key=lambda p:p["length_m"],default=None),
                    counts=counts, shared_assets=conflicts, failures=list(failures))
        if collect:
            result["candidates"]=paths
        if selection:
            result["evidence"]=self.evidence(detail,focus,result["backup"],common,assets,broken,held,set(avoid))
        return result

    def joint(self, names, failures=(), distinct_trenches=False, *, explain=False):
        # Follow service priority. Hold fibers only for this calculation.
        held,avoid=set(),set()
        for name in names:
            result = self.backup(name,failures,held,avoid,focus=() if explain else None)
            path = result["backup"]
            if path:
                held.update((hop["section"],hop["fiber"]) for hop in path["hops"])
                if distinct_trenches:
                    for hop in path["hops"]:
                        avoid.update(k for k in self.risks[hop["section"]] if k.startswith("trench:"))
            yield name,result

    def restore(self, failures):
        incident = self.outage(failures)
        proposals, unresolved = {}, []
        for name,result in self.joint(incident["affected"],failures):
            if result["backup"]:
                proposals[name] = result["backup"]
            else:
                unresolved.append(name)
        return dict(failures=failures, proposals=proposals, unresolved=unresolved,
                    unknown=incident["unknown"], customers=incident["customers"])
