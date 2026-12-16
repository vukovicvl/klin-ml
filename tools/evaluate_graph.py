"""Evaluate disputed joins and missing peer predictions as separate tasks."""
import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from field import Observations
from geo import check
from gis import ROOT
from graph_data import generate
from splice_graph import CANDIDATE, folder, probe, scan


def confusion(labels,flagged):
    tp=sum(k in flagged and bad for k,bad in labels.items())
    fp=sum(k in flagged and not bad for k,bad in labels.items())
    fn=sum(labels.values())-tp
    tn=len(labels)-tp-fp-fn
    return dict(tp=tp,fp=fp,fn=fn,tn=tn)


def predictions(keys,truth,answers):
    returned=sum(bool(answers[k]["proposed"]) for k in keys)
    correct=sum(answers[k]["proposed"]==truth[k] for k in keys)
    return dict(correct=correct,wrong=returned-correct,abstained=len(keys)-returned,total=len(keys))


def key(row):
    return (row["site"],row["left"],int(row["fiber"]))


def synthetic(workspace=ROOT):
    with TemporaryDirectory() as tmp:
        fixture=generate(Path(tmp),test=True)
        net=fixture.net
        net.workspace=workspace
        # Use the original model's own eligibility test, including boundaries.
        with (Path(tmp)/"observations.csv").open("w",encoding="utf-8",newline="") as out:
            writer=csv.writer(out)
            writer.writerow("site left fiber right observed status partition".split())
            for (s,a,i),(b,j) in fixture.intended.items():
                if (s,a,i) in fixture.recorded:
                    writer.writerow((s,a,i,b,j,"confirmed","test"))
        field=Observations(Path(tmp),workspace)
        checked=field.compare()["records"]
        labels={key(r):r["mismatch"] for r in checked if r["eligible"]}
        check(all(bad==(fixture.recorded[k]!=fixture.intended[k]) for k,bad in labels.items()),
              "Synthetic labels disagree with the recorded topology.")
        old=set()
        new=set()
        for site in fixture.sites:
            old.update((site,r["left"],r["first"]) for r in net.review(site)["warnings"])
            new.update((site,*r["source"]) for r in scan(net,site,workspace)["warnings"])
        answers={ (r["site"],*r["source"]):r for r in probe(net,fixture.intended,workspace) }
        common={k:v for k,v in labels.items() if answers[k]["risk"] is not None}
        corrected=[k for k,bad in common.items() if bad]
        missing=fixture.intended.keys()-fixture.recorded.keys()
        return dict(sites=len(fixture.sites),recorded=len(checked),common=len(common),
                    v3=confusion(common,old),v9=confusion(common,new),
                    swapped=predictions(corrected,fixture.intended,answers),
                    missing=predictions(missing,fixture.intended,answers))


def evaluate(source,workspace=ROOT):
    observations=Observations(source,workspace)
    net=observations.net
    records=observations.compare()["records"]
    rows=[r for r in records if r["partition"]=="test" and r["eligible"]]
    check(rows,"No eligible test observations.")
    keys=[key(r) for r in rows]
    report={}
    for candidate in (False,True):
        if candidate and not (folder(workspace,net)/CANDIDATE).is_file():
            continue
        answers=probe(net,keys,workspace,candidate)
        labels={key(r):r["mismatch"] for r,a in zip(rows,answers,strict=True) if a["risk"] is not None}
        flagged={k for k,a in zip(keys,answers,strict=True) if a["risk"] is not None and a["risk"]>=0.90}
        report["candidate" if candidate else "base"]=dict(**confusion(labels,flagged),skipped=len(keys)-len(labels))
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",nargs="?",type=Path)
    options=parser.parse_args()
    for k,v in synthetic().items():
        print(k,v)
    if options.source:
        root=options.source if options.source.is_dir() else options.source.parent
        if (root/"observations.csv").exists():
            print("Held-out observations",evaluate(options.source))
