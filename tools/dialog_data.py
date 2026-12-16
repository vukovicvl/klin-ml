"""Build the reproducible synthetic corpus without training on evaluation rows."""
import hashlib
import itertools
import re
from collections import Counter, defaultdict
from pathlib import Path

import ask
import language as lang

DATA = lang.ROOT/"examples"/"language"
MAX_REVIEWS = 896


def expand(pattern):
    fields = re.split(r"\[([^\]]+)\]",pattern)
    for parts in itertools.product(*(field.split("|") for field in fields)):
        yield "".join(parts)


def ranking(text):
    return hashlib.sha256(text.encode()).digest()


def held_out(splits=("dev","test","dialog-test")):
    # Evaluation runs with and without knowledge of the local GIS identifiers.
    network = ask.Questions(ask.EXAMPLE)
    held = set()
    for split in splits:
        for _,_,question,normalized in lang.corpus(split):
            phrases = {normalized,network.parse(question)[0]}
            lang.check(not (phrases & held),"Ponovljeno pitanje "+question)
            held.update(phrases)
    return held


def dataset():
    original = lang.corpus("train")
    excluded = held_out(("dev","test"))
    seen = {n for _,_,_,n in original}
    lang.check(len(seen)==len(original) and not seen & excluded,"Preklapanje pitanja")
    seen.update(excluded)
    pool = defaultdict(dict)
    for line in (DATA/"patterns.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        intent,group,pattern = line.split(" ",2)
        lang.check(intent in lang.INTENTS and group in ("sr","en","mixed"),line)
        for text in expand(pattern):
            clean = lang.canonical(lang.words(text))
            if clean not in seen and 1<=len(clean.split())<=11:
                pool[intent,group][clean] = text
    synthetic = []
    counts = Counter((k,g) for k,g,_,_ in original)
    for intent in lang.INTENTS:
        for group,quota in (("latn",120),("cyrl",120),("en",120),("mixed",40)):
            options = pool[intent,"sr" if group in ("latn","cyrl") else group]
            needed = quota-counts[intent,group]
            choices = sorted(options.keys()-seen,key=ranking)
            lang.check(len(choices)>=needed,f"{intent} {group} only {len(choices)} of {needed}")
            for clean in choices[:needed]:
                text = options[clean]
                if group=="cyrl":
                    text = ask.cyrillic(text)
                text = text.replace("{","").replace("}","")
                lang.check(lang.canonical(lang.words(text))==clean,text)
                synthetic.append((intent,group,text,clean))
                seen.add(clean)
    # The final evaluation data may only reject an overlap, never change sampling.
    lang.check(not (seen & held_out(("dialog-test",))),"Preklapanje sa novim testom")
    return original,synthetic


def validate_labels(original,synthetic,reviews):
    existing={n:k for k,_,_,n in original+synthetic}
    for k,n in reviews:
        lang.check(existing.get(n,k)==k,"The review conflicts with the training label for "+n)


def payload(original,synthetic,reviews=()):
    lang.check(len(reviews)<=MAX_REVIEWS,"Previše potvrda za jednu obuku")
    if reviews:
        validate_labels(original,synthetic,reviews)
    lines = ["R" if reviews else "S"]
    for prefix,rows in (("B",original),("S",synthetic)):
        lines.extend(f"{prefix}{lang.INTENTS.index(k)}\t{n}" for k,_,_,n in rows)
    lines.extend(f"R{lang.INTENTS.index(k)}\t{n}" for k,n in reviews)
    return ("\n".join(lines)+"\n").encode()


def train(workspace=lang.ROOT,reviews=()):
    original,synthetic = dataset()
    data = payload(original,synthetic,reviews)
    print(dict(Counter(g for _,g,_,_ in original+synthetic)),"reviews",len(reviews),flush=True)
    print(lang.native("train_dialog",data,workspace).decode(),end="")


def export(path):
    original,synthetic=dataset()
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text("".join(f"{k}\t{g}\t{q}\n" for k,g,q,_ in original+synthetic),encoding="utf-8")
    print(path,len(original+synthetic))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--export",type=Path)
    args=parser.parse_args()
    if args.export:
        export(args.export)
    else:
        train()
