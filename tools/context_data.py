"""Expand the English-first corpus without resampling evaluation questions."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import itertools

import ask
import dialog_data
import english_data
import language as lang
import reviews

TEST="context-test"
REVIEWS=Path("local/intent-reviews-v8.sqlite3")
SPLITS=("dev","test","dialog-test","english-test",TEST)
QUOTAS={"en":560,"latn":80,"cyrl":80,"mixed":80}


def held_out():
    return dialog_data.held_out(SPLITS)


def families():
    pools=defaultdict(list)
    for line in (dialog_data.DATA/"context.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        label,pattern=line.split(" ",1)
        lang.check(label in lang.INTENTS,"Unknown intent "+label)
        group=[]
        for phrase in dialog_data.expand(pattern):
            raw=phrase.replace("{","").replace("}","")
            normalized=lang.canonical(lang.words(raw))
            if 1<=len(normalized.split())<=23:
                group.append((label,"en",raw,normalized))
        pools[label].append(sorted(group,key=lambda r:dialog_data.ranking(r[3])))
    return pools


def variants(rows,label,group):
    prefixes=("Možeš li da proveriš","Molim te proveri","Samo mi reci","Treba mi odgovor na pitanje")
    if group=="mixed":
        prefixes=("Please check","Možeš li da proveriš","I need to know","Proveri mi")
    for prefix in prefixes:
        if group=="cyrl":
            prefix=ask.cyrillic(prefix)
        for k,g,text,_ in rows:
            if (k,g)==(label,group):
                raw=prefix+", "+text[0].lower()+text[1:]
                yield k,g,raw,lang.canonical(lang.words(raw))


def dataset():
    base,previous=english_data.dataset()
    rows=base+previous
    seen={r[3] for r in rows}
    english=families()
    for label in lang.INTENTS:
        for group,quota in QUOTAS.items():
            if group=="en":
                options=itertools.chain.from_iterable(itertools.zip_longest(*english[label]))
            else:
                options=sorted(variants(base+previous,label,group),key=lambda r:dialog_data.ranking(r[3]))
            remaining=quota-english_data.QUOTAS[group]
            for row in options:
                if row and row[3] not in seen and len(row[3].split())<=23:
                    rows.append(row)
                    seen.add(row[3])
                    remaining-=1
                    if not remaining:
                        break
            lang.check(not remaining,f"Still need {remaining} {label} {group} examples")
    # Evaluation questions can fail the build but never steer sampling.
    lang.check(not (seen & held_out()),"Training and evaluation questions overlap.")
    return rows


def confirm(workspace,label,phrase):
    return reviews.confirm(workspace,label,phrase,lambda: (dataset(),[]),held_out,path=REVIEWS,limit=23)


def learn(workspace=lang.ROOT):
    confirmed=reviews.load(workspace,held_out,path=REVIEWS,limit=23)
    lang.check(confirmed,"No 0.8 reviews yet. Use /review and /confirm first.")
    confirmed.sort(key=lambda item:dialog_data.ranking(item[1]))
    train(workspace,confirmed)


def payload(rows,reviews=()):
    lang.check(len(reviews)<=dialog_data.MAX_REVIEWS,"Too many confirmed questions.")
    dialog_data.validate_labels(rows,[],reviews)
    data=["R" if reviews else "T"]
    data.extend(f"{lang.INTENTS.index(k)}\t{n}\t{raw}" for k,_,raw,n in rows)
    data.extend(f"{lang.INTENTS.index(k)}\t{n}" for k,n in reviews)
    return ("\n".join(data)+"\n").encode()


def train(workspace=lang.ROOT,confirmed=()):
    rows=dataset()
    print(dict(Counter(r[1] for r in rows)),"reviews",len(confirmed),flush=True)
    (workspace/"models").mkdir(exist_ok=True)
    print(lang.native("train_context",payload(rows,confirmed),workspace).decode(),end="")


def export(path):
    rows=dataset()
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text("".join(f"{k}\t{g}\t{q}\n" for k,g,q,_ in rows),encoding="utf-8")
    print(path,len(rows))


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
        except (ValueError,OSError) as error:
            parser.error(str(error))
    else:
        train()
