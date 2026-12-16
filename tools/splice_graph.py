"""Read-only splice review and optional supervised training for Klin ML 0.9."""
from collections import Counter
from pathlib import Path
import argparse
import csv
import json
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory

from ask import localized
from closure_graph import folder
from field import Observations
from geo import check, integer
from gis import Network, ROOT
from graph_data import generate

BASE=Path("models/graph-v9.bin")
CANDIDATE=Path("models/graph-v9-candidate.bin")


def binary():
    return Path(os.environ.get("KLIN_GRAPH_BIN",ROOT/"build"/"graph_splices")).resolve()


def request(net,*args):
    return net.wire+(" ".join(map(str,args))+"\n").encode()


def native(workspace,wire):
    p=subprocess.run([binary()],input=wire,cwd=workspace,capture_output=True)
    check(p.returncode==0,p.stderr.decode().strip() or "Graph model error.")
    return p.stdout.decode().splitlines()


def port(net,end):
    if end<0:
        return None
    hop=net.hop(end)
    return (hop["section"],hop["fiber"])


def model_folder(net,workspace,candidate):
    if not candidate:
        return workspace
    target=folder(workspace,net)
    check((target/CANDIDATE).is_file(),"No graph candidate for this topology. Run graph-learn first.")
    return target


def endpoint(net,key):
    site,name,n=key
    check(name in net.index and site in net.nodes,"Unknown site or section.")
    i=net.index[name]
    s=net.sections[i]
    check(1<=n<=s["fibers"] and site in (s["start"],s["end"]),"Invalid section end.")
    return 2*(net.bases[i]+n-1)+int(site==s["end"])


def decode(net,line):
    _,a,b,value,peer,*rest=line.split()
    end=int(a)
    stored=port(net,int(b))
    proposed=port(net,int(peer))
    risk=float(value)
    result=dict(site=net.hop(end)["start"],source=port(net,end),stored=stored,
                risk=risk if risk>=0 else None,proposed=proposed)
    if proposed:
        owner,confidence,votes=rest
        result.update(confidence=float(confidence),votes=int(votes),
                      occupied_by=port(net,int(owner)) if int(owner)!=end else None)
    return result


def probe(net,keys,workspace=ROOT,candidate=False):
    fields=[1,int(candidate),len(keys)]
    for key in keys:
        endpoint(net,key)
        site,name,fiber=key
        fields.extend((net.node[site],net.index[name],fiber))
    wd=model_folder(net,workspace,candidate)
    lines=native(wd,request(net,*fields))
    check(len(lines)==len(keys),"Incomplete graph prediction.")
    return [decode(net,line) for line in lines]


def scan(net,site,workspace=ROOT,candidate=False):
    check(site in net.nodes,"Unknown site.")
    wd=model_folder(net,workspace,candidate)
    lines=native(wd,request(net,0,int(candidate),net.node[site]))
    _,scored,skipped,branches,loose=lines.pop().split()
    nodes=list(net.nodes)
    sections=list(net.segments)
    flows=Counter()
    warnings=[]
    for line in lines:
        if line.startswith("E "):
            warnings.append(decode(net,line))
            continue
        left,right,x,y,count=map(int,line.split()[1:])
        a,b=(sections[left],nodes[x] if x>=0 else None),(sections[right],nodes[y] if y>=0 else None)
        if a[0]>b[0]:
            a,b=b,a
        flows[a,b]+=count
    paths=[]
    for ((a,x),(b,y)),count in flows.items():
        paths.append(dict(left=a,right=b,from_center=x,to_center=y,joins=count))
    return dict(site=site,model="v9-candidate" if candidate else "v9",
                scored=int(scored),skipped=int(skipped),split_branches=int(branches),
                open_ends=int(loose),connections=paths,warnings=warnings)


def fit(net,labels,workspace,candidate=False):
    fields=[3 if candidate else 2,len(labels)]
    for key,mismatch in labels.items():
        fields.extend((endpoint(net,key),int(mismatch)))
    (workspace/"models").mkdir(exist_ok=True)
    line,=native(workspace,request(net,*fields))
    _,good,bad,loss=line.split()
    return dict(matches=int(good),mismatches=int(bad),mean_loss=float(loss))


def train(workspace=ROOT):
    with TemporaryDirectory() as tmp:
        sample=generate(Path(tmp))
        labels={k:v!=sample.intended[k] for k,v in sample.recorded.items()}
        return fit(sample.net,labels,workspace)


def observations(source,workspace):
    field=Observations(source,workspace)
    summary=field.compare()
    parts={"train":{},"test":{}}
    for r in summary["records"]:
        if r["eligible"]:
            key=(r["site"],r["left"],integer(r["fiber"]))
            parts[r["partition"]][key]=r["mismatch"]
    return field.net,parts,summary["pending"]


def learn(source,workspace=ROOT):
    net,parts,pending=observations(source,workspace)
    check(parts["train"] and parts["test"],"Supply supported observations at separate training and test sites.")
    target=folder(workspace,net)
    (target/"models").mkdir(mode=0o700,parents=True,exist_ok=True)
    with TemporaryDirectory(dir=target) as tmp:
        tmp=Path(tmp)
        (tmp/"models").mkdir()
        shutil.copyfile(workspace/BASE,tmp/BASE)
        result=fit(net,parts["train"],tmp,True)
        (tmp/CANDIDATE).replace(target/CANDIDATE)
    return dict(**result,pending=pending,test=len(parts["test"]))


def name(port):
    return f"{port[0]}#{port[1]}" if port else "—"


def describe_edge(r,language):
    text=f"{name(r['source'])} ↔ {name(r['stored'])}"
    if r["risk"] is not None:
        text+=localized(language," · ocena neslaganja {0:.3f}"," · mismatch score {0:.3f}",r["risk"])
    if r["proposed"]:
        text+=localized(language," · predlog {0} ({1:.3f}, suseda {2})"," · predicted {0} ({1:.3f}, {2} neighbors)",
                        name(r["proposed"]),r["confidence"],r["votes"])
        if r["occupied_by"]:
            text+=localized(language," · već spojeno sa {0}"," · occupied by {0}",name(r["occupied_by"]))
    else:
        text+=localized(language," · nema pouzdanog predloga"," · no reliable prediction")
    return text


def describe(result,language="en"):
    if "source" in result:
        return describe_edge(result,language)
    summary=localized(language,
        "ocenjeno {0} · za proveru {1} · preskočeno {2} · grana splitera {3} · otvorenih krajeva {4}",
        "{0} scored · {1} flagged · {2} skipped · {3} splitter branches · {4} open ends",
        result["scored"],len(result["warnings"]),result["skipped"],result["split_branches"],result["open_ends"])
    lines=[f"{result['site']} · {result['model']} · {summary}"]
    for r in result["connections"]:
        lines.append(localized(language,"{0} preko {1} ↔ {2} do {3} · spojeva {4}",
                     "{0} via {1} ↔ {2} to {3} · {4} joins",r["from_center"] or "?",r["left"],
                     r["right"],r["to_center"] or "?",r["joins"]))
    lines.extend(describe_edge(r,language) for r in result["warnings"])
    return "\n".join(lines)


def inspect(net,fields,workspace=ROOT,candidate=False):
    check(len(fields) in (1,3),"Use SITE or SITE SECTION FIBER.")
    if len(fields)==1:
        return scan(net,fields[0],workspace,candidate)
    return probe(net,[(fields[0],fields[1],integer(fields[2]))],workspace,candidate)[0]


def review_paths(net,paths,workspace=ROOT,candidate=False):
    """Check each distinct traversed join once, including reverse walks."""
    seen=set()
    sites=set()
    for path in paths:
        hops=path["hops"]
        for left,right in zip(hops,hops[1:]):
            site=left["end"]
            check(right["start"]==site,"Disconnected path.")
            a=endpoint(net,(site,left["section"],left["fiber"]))
            b=endpoint(net,(site,right["section"],right["fiber"]))
            seen.add((min(a,b),max(a,b)))
            sites.add(site)
    wd=model_folder(net,workspace,candidate)
    pairs=" ".join(f"{a} {b}" for a,b in sorted(seen))
    lines=native(wd,request(net,4,int(candidate),len(seen),pairs))
    _,scored,skipped,express,patches,splits=lines.pop().split()
    counts=dict(scored=int(scored),skipped=int(skipped),express=int(express),
                patches=int(patches),split_branches=int(splits))
    check(sum(counts.values())==len(seen),"Incomplete path review.")
    return dict(model="v9-candidate" if candidate else "v9",sites=sorted(sites),**counts,
                warnings=[decode(net,line) for line in lines])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("train","learn","review"))
    parser.add_argument("source",nargs="?",type=Path)
    parser.add_argument("fields",nargs="*")
    parser.add_argument("--candidate",action="store_true")
    parser.add_argument("--json",action="store_true")
    args=parser.parse_args()
    try:
        check(args.action=="review" or not (args.candidate or args.fields),"Unexpected arguments.")
        check((args.action=="train")==(args.source is None),"Only training the base model runs without a source.")
        if args.action=="train":
            result=train()
        elif args.action=="learn":
            result=learn(args.source)
        else:
            result=inspect(Network(args.source),args.fields,candidate=args.candidate)
        print(json.dumps(result,indent=2) if args.json or args.action!="review" else describe(result))
    except (ValueError,KeyError,OSError,csv.Error) as exc:
        parser.error(str(exc))
