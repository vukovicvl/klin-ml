"""Klin ML 0.4. Local simulations and human-confirmed observations."""
import argparse
import csv
import json
import sys
from pathlib import Path

from geo import check
from gis import Network, format_result
from planning import Planner
from field import Observations


def run(args):
    action, params = args.action, args.params
    if action in ("field", "learn", "evaluate"):
        field = Observations(args.source)
        return dict(field=field.compare, learn=field.learn, evaluate=field.evaluate)[action](), None
    if action == "review":
        return Network(args.source).review(params[0],candidate=True), None
    planner = Planner(args.source)
    if action == "restore":
        return planner.restore(params), planner.net
    if action == "outage":
        return planner.outage(params), planner.net
    if action == "backup":
        return planner.backup(params[0],params[1:]), planner.net
    return planner.inventory(params[0] if params else None), None


def show(action, result):
    if action == "review":
        return format_result(action,result)
    if action == "outage":
        hits = result["affected"]
        lines = [f'Pogođene usluge {len(hits)}/{result["total"]} · korisnika {len(result["customers"])}']
        for name, r in hits.items():
            lines.append(f'{name}  {r["customer"]}  {r["path"]["source"]} → {r["path"]["destination"]}')
        if result["unknown"]:
            lines.append("Nepotpuna evidencija za " + ", ".join(result["unknown"]))
        return "\n".join(lines)
    if action == "restore":
        lines = ["Predlozi bez promene evidencije"]
        for key, path in result["proposals"].items():
            lines.append(key+"  "+format_result("trace",[path]).splitlines()[1])
        lines.append("Bez nezavisne rezerve ili nepotpuna evidencija  "+(", ".join(result["unresolved"]) or "-"))
        if result["unknown"]:
            lines.append("Nepoznat uticaj  "+", ".join(result["unknown"]))
        return "\n".join(lines)
    if action == "backup":
        if result.get("missing"):
            return "Neproveren pravac, dopuni evidenciju za " + ", ".join(result["missing"])
        c = result["counts"]
        lines = [f'{result["service"]} · prohodnih putanja {c["paths"]} · prihvatljivih {c["eligible"]}']
        lines.append("Razlozi odbijanja se mogu preklapati")
        lines.append(" ".join(f"{k}={v}" for k,v in c.items() if k not in ("paths","eligible")))
        if result["backup"]:
            for role, key in (("Glavna","primary"),("Predlog","backup")):
                text = format_result("trace",[result[key]]).splitlines()[1]
                lines.append(role+"  "+text)
        else:
            lines.append("Nema slobodne nezavisne rezerve u upisanim vezama.")
        return "\n".join(lines)
    if action == "field":
        lines = ["Potvrđeno {confirmed} · čeka potvrdu {pending} · neslaganja {mismatches}".format(**result)]
        for row in result["records"]:
            if row["mismatch"]:
                observed = "-" if row["right"] == "-" else row["right"]+"#"+row["observed"]
                lines.append("{site}  {left}#{fiber}  GIS {gis}  nalaz ".format(**row)+observed)
        return "\n".join(lines)
    if action == "capacity":
        return "\n".join(s+"  "+" ".join(f"{k}={v}" for k,v in counts.items()) for s,counts in result.items())
    return json.dumps(result,ensure_ascii=False,indent=2)


def export(net, result, action, destination):
    if action == "restore":
        paths = list(result["proposals"].items())
    elif action == "outage":
        paths = [(key,r["path"]) for key,r in result["affected"].items()]
    else:
        paths = [(k,result[k]) for k in ("primary","backup") if result.get(k)]
    doc = net.export([p for _,p in paths])
    for feature in doc["features"]:
        prop = feature["properties"]
        prop["service"] = result.get("service",paths[prop["route"]-1][0])
        prop["role"] = paths[prop["route"]-1][0] if action=="backup" else ("proposed" if action=="restore" else "affected")
    destination.write_text(json.dumps(doc,ensure_ascii=False)+"\n",encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Klin ML 0.4 · analiza prekida i rezervi")
    parser.add_argument("source",type=Path,help="Direktorijum sa CSV tabelama ili GeoJSON mreža")
    parser.add_argument("action",choices=("outage","restore","backup","capacity","field","learn","evaluate","review"))
    parser.add_argument("params",nargs="*",help="outage / restore OBJEKAT... | backup USLUGA [OBJEKAT...] | capacity [DEONICA] | review ČVOR")
    parser.add_argument("--json",action="store_true")
    parser.add_argument("--geojson",type=Path,help="Izvoz za outage, restore ili backup")
    args = parser.parse_args()
    if args.action in ("outage","restore","backup"):
        check(args.params,"Potreban je objekat ili naziv usluge")
    elif args.action == "capacity":
        check(len(args.params) <= 1, "Dozvoljena je jedna deonica")
    else:
        check(len(args.params) == int(args.action=="review"),"Pogrešan broj argumenata")
    if args.geojson:
        check(args.action in ("outage","restore","backup"),"Izvoz je dostupan za outage, restore i backup")
        check(args.geojson.suffix.lower()==".geojson" and args.geojson.resolve()!=args.source.resolve(),
              "Izaberi izlazni .geojson različit od ulaza")
    result, net = run(args)
    if args.geojson:
        export(net,result,args.action,args.geojson)
    print(json.dumps(result,ensure_ascii=False) if args.json else show(args.action,result))


if __name__ == "__main__":
    try:
        main()
    except KeyError as exc:
        sys.exit(f"Nepoznata oznaka ili nedostaje polje {exc}")
    except (ValueError,OSError,TypeError,OverflowError,csv.Error) as exc:
        sys.exit(f"Ops | {exc}")
