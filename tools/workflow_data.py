"""Fine-tune a separate English-first workflow classifier on normalized questions."""
import argparse
from collections import defaultdict
import itertools
from pathlib import Path

import ask
import context_data
import dialog_data
import language as lang

LABELS=("single","restore","inspect","peer","corridor_review")
GROUPS={"en":140,"latn":20,"cyrl":20,"mixed":20}
MODEL=Path("models/workflows-v10.bin")


def test_rows(filename="workflow-test.tsv",labels=LABELS):
    rows=[]
    engines={}
    seen=set()
    for line in (dialog_data.DATA/filename).read_text(encoding="utf-8").splitlines():
        k,g,src,q=line.split("\t")
        lang.check(k in labels and g in GROUPS and src in ("resilience","transport","trunks","trunk-plans","allocation"),line)
        if src not in engines:
            engines[src]=ask.Questions(lang.ROOT/"examples"/src)
        phrase=engines[src].parse(q)[0]
        lang.check(phrase not in seen,"Duplicate workflow test phrase.")
        seen.add(phrase)
        rows.append((k,g,src,q,phrase))
    return rows


def generate(filename,labels,old,previous_labels):
    pools=defaultdict(list)
    for label in previous_labels:
        for group in GROUPS:
            pools[labels[0],group].append([(q,n) for k,g,q,n in old if k==label and g==group])
    for line in (dialog_data.DATA/filename).read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        label,group,pattern=line.split(" ",2)
        lang.check(label in labels[1:] and group in ("en","sr","mixed"),line)
        items=[]
        for question in dialog_data.expand(pattern):
            raw=question.strip()
            clean=lang.canonical(lang.words(raw))
            lang.check(0<len(clean.split())<=23 and len(clean.encode())<=256,raw)
            items.append((raw,clean))
        pools[label,group].append(sorted(items,key=lambda r:dialog_data.ranking(r[1])))
    # A new class can extend the corpus while retaining previous rows byte for byte.
    rows=[] if previous_labels else list(old)
    seen={row[-1] for row in rows}
    for label in (labels if previous_labels else labels[1:]):
        for group,quota in GROUPS.items():
            source=group if label==labels[0] or group in ("en","mixed") else "sr"
            families=pools[label,source]
            remaining=quota
            for item in itertools.chain.from_iterable(itertools.zip_longest(*families)):
                if item is None or item[1] in seen:
                    continue
                raw,clean=item
                if group=="cyrl" and source=="sr":
                    raw=ask.cyrillic(raw)
                raw=raw.replace("{","").replace("}","")
                lang.check(lang.canonical(lang.words(raw))==clean,raw)
                rows.append((label,group,raw,clean))
                seen.add(clean)
                remaining-=1
                if not remaining:
                    break
            lang.check(not remaining,f"Missing {remaining} examples for {label} {group}.")
    lang.check(not (seen & context_data.held_out()),"Overlap with an earlier test question.")
    return rows


def dataset():
    old=context_data.dataset()
    rows=generate("workflows.txt",LABELS,old,lang.INTENTS)
    seen={r[-1] for r in rows}
    held={r[-1] for r in test_rows()}
    lang.check(not (held & (seen|{r[-1] for r in old}|context_data.held_out())),
               "Overlap with the workflow evaluation set.")
    return rows


def payload(rows,labels=LABELS,command="T"):
    return (command+"\n"+"".join(f"{labels.index(label)}\t{phrase}\n" for label,_,_,phrase in rows)).encode()


def predict(phrases,workspace=lang.ROOT,labels=LABELS,command="P"):
    lang.check(phrases and all(p and "\n" not in p and len(p.split())<=23 and len(p.encode())<=256
                               for p in phrases),"Invalid workflow input.")
    output=lang.native("workflow",(command+"\n"+"\n".join(phrases)).encode(),workspace)
    rows=[(labels[int(i)],float(value)) for i,value in (line.split() for line in output.splitlines())]
    lang.check(len(rows)==len(phrases) and all(0<=p<=1 for _,p in rows),"Invalid workflow scores.")
    return rows


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export",type=Path)
    args=parser.parse_args()
    rows=dataset()
    if args.export:
        args.export.parent.mkdir(parents=True,exist_ok=True)
        args.export.write_text("".join(f"{k}\t{g}\t{q}\n" for k,g,q,_ in rows),encoding="utf-8")
    else:
        (lang.ROOT/"models").mkdir(exist_ok=True)
        print(lang.native("workflow",payload(rows)).decode(),end="")
        print(MODEL)
