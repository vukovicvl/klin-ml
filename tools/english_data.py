"""Reproducible English-first data and isolated operator adaptation."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import dialog_data as legacy
import language as lang

QUOTAS={"en":280, "latn":40, "cyrl":40, "mixed":40}
TEST="english-test"


def held_out():
    return legacy.held_out(("dev","test","dialog-test",TEST))


def families():
    pool=defaultdict(list)
    for line in (legacy.DATA/"english.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        label,pattern=line.split(" ",1)
        lang.check(label in lang.INTENTS,line)
        options=[]
        for text in legacy.expand(pattern):
            raw=text.replace("{","").replace("}","")
            normalized=lang.canonical(lang.words(raw))
            if 1<=len(normalized.split())<=11:
                options.append((label,"en",raw,normalized))
        pool[label].append(sorted(options,key=lambda r:legacy.ranking(r[3])))
    return pool


def dataset():
    original,old=legacy.dataset()
    seen={r[3] for r in original} | legacy.held_out()
    pool=families()
    generated=[]
    for label in lang.INTENTS:
        for group,quota in QUOTAS.items():
            need=quota-sum(k==label and g==group for k,g,_,_ in original)
            # Interleave sentence families so the largest template cannot dominate.
            old_rows=[r for r in old if r[:2]==(label,group)]
            buckets=[old_rows]
            if group=="en":
                buckets.extend(pool[label])
            while need and any(buckets):
                for bucket in buckets:
                    if not need or not bucket:
                        continue
                    row=bucket.pop()
                    if row[3] not in seen:
                        generated.append(row)
                        seen.add(row[3])
                        need-=1
            lang.check(need==0,f"Missing {need} examples for {label} {group}")
    lang.check(not (seen & legacy.held_out((TEST,))),"Overlap with the 0.7 evaluation set.")
    return original,generated


def payload(original,generated,reviews=()):
    lang.check(len(reviews)<=legacy.MAX_REVIEWS,"Too many reviewed examples.")
    if reviews:
        legacy.validate_labels(original,generated,reviews)
    lines=["A" if reviews else "E"]
    for prefix,rows in (("B",original),("S",generated)):
        lines.extend(f"{prefix}{lang.INTENTS.index(k)}\t{n}\t{q}" for k,_,q,n in rows)
    lines.extend(f"R{lang.INTENTS.index(k)}\t{n}" for k,n in reviews)
    return ("\n".join(lines)+"\n").encode()


def train(workspace=lang.ROOT,reviews=()):
    base,generated=dataset()
    print(dict(Counter(g for _,g,_,_ in base+generated)), "reviews",len(reviews),flush=True)
    (workspace/"models").mkdir(exist_ok=True)
    print(lang.native("train_dialog",payload(base,generated,reviews),workspace).decode(),end="")


def learn(workspace=lang.ROOT):
    import reviews
    rows=reviews.load(workspace,held_out)
    lang.check(rows,"No reviews yet. Inspect an answer and use /confirm first.")
    rows.sort(key=lambda r:legacy.ranking(r[1]))
    train(workspace,rows)


def export(path):
    base,generated=dataset()
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text("".join(f"{k}\t{g}\t{q}\n" for k,g,q,_ in base+generated),encoding="utf-8")
    print(path,len(base+generated))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    action=parser.add_mutually_exclusive_group()
    action.add_argument("--export",type=Path)
    action.add_argument("--learn",action="store_true")
    args=parser.parse_args()
    if args.export:
        export(args.export)
    elif args.learn:
        try:
            learn()
        except (ValueError,OSError) as exc:
            parser.error(str(exc))
    else:
        train()
