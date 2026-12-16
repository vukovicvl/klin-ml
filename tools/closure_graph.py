"""Directional range edges at a closure, plus isolated local splice learning."""
import argparse
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from field import Observations
from gis import Network, ROOT
from geo import check
from network_memory import fingerprint


def adjacency(closure):
    # Ports are section ends. Store both orientations of each actual join,
    # including descending fiber maps and one edge per splitter branch.
    edges={s:[] for s in closure["cables"]}
    for row in closure["links"]:
        for reverse in (False,True):
            left,right=row["left"],row["right"]
            a,b,c,d=map(int,(row["first"],row["last"],row["to_first"],row["to_last"]))
            if reverse:
                left,right,a,b,c,d=right,left,c,d,a,b
            if b<a:
                a,b,c,d=b,a,d,c
            edges[left].append(dict(peer=right,start=a,end=b,to_start=c,to_end=d,
                                    kind=row["kind"],splitter=row["splitter"] or None))
    return edges


def neighbors(edges,section,fiber):
    for edge in edges[section]:
        if edge["start"]<=fiber<=edge["end"]:
            direction=1 if edge["to_end"]>=edge["to_start"] else -1
            yield edge["peer"],edge["to_start"]+direction*(fiber-edge["start"])


def folder(workspace,net):
    return workspace/"local"/"networks"/fingerprint(net)


def train(source,workspace=ROOT):
    # Only numeric topology and peer labels cross the native trainer boundary.
    net=Network(source)
    net.audit()
    target=folder(workspace,net)/"models"
    target.mkdir(parents=True,mode=0o700,exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        root=Path(tmp)
        (root/"models").mkdir()
        copyfile(workspace/"models/splices-v3.bin",root/"models/splices-v3.bin")
        field=Observations(source,workspace=root)
        check(fingerprint(field.net)==fingerprint(net),"The network changed during loading.")
        summary=field.compare()
        eligible=[r for r in summary["records"] if r["eligible"]]
        check({r["partition"] for r in eligible}=={"train","test"},
              "Supply eligible confirmed observations at separate training and test sites.")
        training=field.learn()
        evaluation=field.evaluate()
        (root/"models/splices-v4.bin").replace(target/"splices-v4.bin")
        return dict(training=training["training"],pending=summary["pending"],evaluation=evaluation)


def view(engine,site,workspace=ROOT):
    check(site in engine.net.nodes,"Unknown site.")
    closure=engine.net.closure(site)
    root=folder(workspace,engine.net)
    learned=(root/"models/splices-v4.bin").is_file()
    graph=Network(engine.source,workspace=root if learned else workspace)
    check(fingerprint(graph)==fingerprint(engine.net),"Network changed. Restart the session.")
    return dict(site=site,sections=closure["cables"],adjacency=adjacency(closure),
                review=graph.review(site,candidate=learned),local_model=learned)


def describe(data):
    lines=[f'{data["site"]} · {len(data["sections"])} sections']
    for name,edges in data["adjacency"].items():
        destinations=", ".join(sorted({r["peer"] for r in edges})) or "—"
        section=data["sections"][name]
        lines.append(f'{name} ({section["cable"]}) → {destinations} · {section["joined"]}/{section["fibers"]} joined')
    review=data["review"]
    model="local candidate" if data["local_model"] else "baseline"
    lines.append(f'Splice review ({model}) · {review["scored"]} scored, {len(review["warnings"])} flagged')
    for r in review["warnings"]:
        lines.append(f'{r["left"]}#{r["first"]} ↔ {r["right"]}#{r["second"]} · {r["score"]:.3f}')
    return "\n".join(lines)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Train an isolated splice reviewer using local observations.")
    parser.add_argument("source",type=Path)
    args=parser.parse_args()
    try:
        print(json.dumps(train(args.source),indent=2))
    except (ValueError,OSError,KeyError) as error:
        parser.error(str(error))
