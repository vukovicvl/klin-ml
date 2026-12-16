"""Klin ML 0.3. Normalize GIS records and display routes computed in Klin."""
import argparse
import bisect
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

from geo import check, geometry, ident, integer, inventory, JOINS, load

ROOT = Path(__file__).resolve().parent.parent
KINDS = ("closure", "center", "odf", "user")


class Network:
    def __init__(self, source, workspace=ROOT):
        self.workspace = workspace
        self.nodes, self.segments, self.links = load(source)
        self.node = {name: i for i, name in enumerate(self.nodes)}
        self.index = {name: i for i, name in enumerate(self.segments)}
        self.sections = list(self.segments.values())
        self.bases, self.total = [], 0
        for s in self.sections:
            self.bases.append(self.total)
            self.total += s["fibers"]
        self.wire = self.encode()

    def encode(self):
        cables, splitters = {}, {}
        data = [" ".join(str(KINDS.index(n["kind"])) for n in self.nodes.values())]
        for s in self.sections:
            cable = cables.setdefault(s["cable"], len(cables))
            data.append(f'{self.node[s["start"]]} {self.node[s["end"]]} {s["fibers"]} {s["length_m"]} {cable}')
        for i, r in enumerate(self.links, 1):
            try:
                tag = r["splitter"]
                code = splitters.setdefault(ident(tag), len(splitters)+1) if tag else 0
                fields = (self.node[r["site"]], JOINS.index(r["kind"])+1, self.index[r["left"]],
                          integer(r["first"]), integer(r["last"]), self.index[r["right"]],
                          integer(r["to_first"]), integer(r["to_last"]), code)
                data.append(" ".join(map(str, fields)))
            except (ValueError, KeyError) as exc:
                raise ValueError(f"links #{i} neispravan podatak {exc}") from exc
        header = f"{len(self.nodes)} {len(self.sections)} {self.total} {len(self.links)} {len(splitters)}"
        return ("\n".join([header, *data, ""])).encode()

    def run(self, *args):
        engine = os.environ.get("KLIN_GIS_BIN", ROOT/"build"/"transport")
        request = self.wire + (" ".join(map(str, args))+"\n").encode()
        result = subprocess.run([engine], cwd=self.workspace, input=request, capture_output=True)
        check(result.returncode == 0, result.stderr.decode().strip() or f"Klin exit {result.returncode}")
        return result.stdout.decode().splitlines()

    def hop(self, end):
        i = bisect.bisect_right(self.bases, end//2)-1
        s = self.sections[i]
        a, b = (s["end"], s["start"]) if end%2 else (s["start"], s["end"])
        return dict(section=s["id"], cable=s["cable"], fiber=end//2-self.bases[i]+1,
                    start=a, end=b, length_m=s["length_m"], estimated=s["estimated"])

    def audit(self):
        record, = self.run(0)
        _, joined, loose, cycles, first = record.split()
        return dict(sites=len(self.nodes), centers=sum(n["kind"] == "center" for n in self.nodes.values()),
                    sections=len(self.sections), fiber_sections=self.total, joined_ends=int(joined),
                    unjoined_at_closures=int(loose), cycle_edges=int(cycles),
                    cycle_example=self.hop(int(first)) if int(first) >= 0 else None)

    def closure(self, site):
        self.audit()
        check(site in self.nodes, f"Nepoznat čvor {site}")
        joins, occupied = [], set()
        for r in self.links:
            if r["site"] != site:
                continue
            joins.append(r)
            for field, prefix in (("left", ""), ("right", "to_")):
                lo, hi = sorted((int(r[prefix+"first"]), int(r[prefix+"last"])))
                occupied.update((r[field], j) for j in range(lo, hi+1))
        cables = {}
        for s in self.sections:
            if site in (s["start"], s["end"]):
                name = s["id"]
                cables[name] = dict(cable=s["cable"], fibers=s["fibers"],
                                    joined=sum((name, i) in occupied for i in range(1, s["fibers"]+1)))
        return dict(site=site, cables=cables, links=joins)

    def paths(self, args):
        return self.decode(self.run(*args))

    def decode(self, lines):
        rows = []
        for line in lines:
            kind, code, length, *edges = line.split()
            check(kind == "P" and edges, "Neispravan odgovor jezgra")
            hops = [self.hop(int(e)) for e in edges]
            rows.append(dict(status=("terminal", "open", "cycle", "affected")[int(code)], length_m=int(length),
                             source=hops[0]["start"], destination=hops[-1]["end"], hops=hops))
        return rows

    def review(self, site, candidate=False):
        lines = self.run(10 if candidate else 3, self.node[site])
        _, scored, skipped = lines.pop().split()
        warnings = []
        for line in lines:
            _, a, b, score = line.split()
            first, second = self.hop(int(a)), self.hop(int(b))
            warnings.append(dict(left=first["section"], first=first["fiber"], right=second["section"],
                                 second=second["fiber"], score=float(score)))
        return dict(site=site, scored=int(scored), skipped=int(skipped), warnings=warnings)

    def corridors(self, paths):
        groups = {}
        for p in paths:
            check(p["status"] == "terminal", "Otkrivena petlja, pokreni audit")
            key = tuple(h["section"] for h in p["hops"])
            if key not in groups:
                groups[key] = dict(sections=list(key), via=[h["end"] for h in p["hops"][:-1]],
                                   length_m=p["length_m"], paths=0)
            groups[key]["paths"] += 1
        def common(field):
            return sorted(set.intersection(*(set(g[field]) for g in groups.values()))) if groups else []
        return dict(paths=len(paths), shared_sites=common("via"), shared_sections=common("sections"),
                    corridors=sorted(groups.values(),key=lambda g: g["length_m"]))

    def query(self, action, args):
        if action == "corridors":
            return self.corridors(self.query("between",args))
        if action == "review":
            return self.review(args[0])
        if action == "trace":
            site, section, fiber = args
            return self.paths((1, self.node[site], self.index[section], integer(fiber)))
        if action == "between":
            return self.paths((2, self.node[args[0]], self.node[args[1]]))
        if action == "closure":
            return self.closure(args[0])
        return self.audit()

    def export(self, paths):
        features = []
        for i, path in enumerate(paths, 1):
            for j, hop in enumerate(path["hops"], 1):
                s = self.segments[hop["section"]]
                line = s["coords"] if hop["start"] == s["start"] else s["coords"][::-1]
                features.append(geometry("LineString", line, route=i, step=j, status=path["status"],
                                         total_m=path["length_m"], **hop))
        return dict(type="FeatureCollection", features=features)


def format_result(action, result):
    if action == "corridors":
        lines = [f'paths={result["paths"]} corridors={len(result["corridors"])}',
                 "shared_sites="+(",".join(result["shared_sites"]) or "-"),
                 "shared_sections="+(",".join(result["shared_sections"]) or "-")]
        for g in result["corridors"]:
            lines.append(f'{g["paths"]:>5}  {g["length_m"]:>7} m  '+" -> ".join(g["sections"]))
        return "\n".join(lines)
    if action == "review":
        lines = [f'{result["site"]} scored={result["scored"]} skipped={result["skipped"]} review={len(result["warnings"])}']
        for r in result["warnings"]:
            lines.append('{left}#{first} <-> {right}#{second}  score={score:.4f}'.format(**r))
        return "\n".join(lines)
    if action == "audit":
        return " ".join(f"{k}={v}" for k,v in result.items() if v is not None)
    if action == "closure":
        lines = [f'{result["site"]} sections={len(result["cables"])}']
        for name, s in result["cables"].items():
            lines.append(f'{name} ({s["cable"]}) joined={s["joined"]}/{s["fibers"]}')
        for r in result["links"]:
            lines.append('{kind} {left}[{first}..{last}] <-> {right}[{to_first}..{to_last}] {splitter}'.format(**r).rstrip())
        return "\n".join(lines)
    lines = [f"paths={len(result)}"]
    for path in result:
        hops = "".join(f' -- {h["section"]}#{h["fiber"]} --> {h["end"]}' for h in path["hops"])
        lines.append(f'{path["source"]}{hops}  {path["status"]} {path["length_m"]} m')
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Klin ML 0.3  |  optička mreža")
    parser.add_argument("source", type=Path, help="CSV direktorijum ili mreža.geojson uz links.csv")
    parser.add_argument("action", choices=("audit","closure","trace","between","corridors","review"))
    parser.add_argument("params", nargs="*", help="review ČVOR | closure ČVOR | trace ČVOR DEONICA VLAKNO | between OD DO | corridors OD DO")
    parser.add_argument("--json", action="store_true", help="Strukturirani izlaz")
    parser.add_argument("--geojson", type=Path, help="Upiši geometriju mreže ili pronađenih putanja")
    args = parser.parse_args()
    count = dict(corridors=2, review=1, audit=0, closure=1, trace=3, between=2)[args.action]
    check(len(args.params) == count, f"Za {args.action} potrebno je {count} parametara")
    net = Network(args.source)
    result = net.query(args.action, args.params)
    if args.geojson:
        check(args.geojson.suffix.lower() == ".geojson" and args.geojson.resolve() != args.source.resolve(),
              "Izaberi izlazni .geojson različit od ulaza")
        check(args.action not in ("closure","review","corridors"), "Za izvoz mreže koristi audit")
        doc = inventory(net.nodes, net.segments) if args.action == "audit" else net.export(result)
        args.geojson.write_text(json.dumps(doc, ensure_ascii=False)+"\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False) if args.json else format_result(args.action, result))
    if args.action == "audit" and result["cycle_edges"]:
        return 2
    if isinstance(result, list) and any(p["status"] == "cycle" for p in result):
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyError as error:
        sys.exit(f"Nepoznata oznaka ili izostavljeno polje {error}")
    except (ValueError, OSError, csv.Error, TypeError, OverflowError) as error:
        sys.exit(f"GIS | {error}")
