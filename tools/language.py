"""Thin adapter for the native tokenizer and question classifier."""
import csv
import os
import re
import subprocess
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INTENTS = ("outage","capacity","backup","trace","corridors","closure","budget","other")
CYR = dict(zip("абвгдђежзијклљмнњопрстћуфхцчџш",
               "a b v g d đ e ž z i j k l lj m n nj o p r s t ć u f h c č dž š".split(),strict=True))
LATIN = str.maketrans(CYR)
FOLD = str.maketrans({"č":"c","ć":"c","đ":"dj","š":"s","ž":"z"})
WORD = re.compile(r"\w+(?:[.\-]\w+)*")


def check(value, error):
    if not value:
        raise ValueError(error)


def key(text):
    return unicodedata.normalize("NFC", text).casefold().translate(LATIN)


def words(text):
    return WORD.findall(unicodedata.normalize("NFC", text))


def canonical(tokens):
    folded = [key(t).translate(FOLD) for t in tokens]
    return " ".join(t for t in folded if t.isalpha() and t not in ("cx","cy","ca","cb","cc"))


def native(binary, data, workspace=ROOT):
    folder = Path(os.environ.get("KLIN_LANG_BIN",ROOT/"build"))
    p = subprocess.run([folder.resolve()/binary], input=data, cwd=workspace, capture_output=True)
    check(p.returncode==0,p.stderr.decode(errors="replace").strip() or f"Greška programa {binary}")
    return p.stdout


def encode(text, workspace=ROOT, model="v5"):
    command = {"v5":b"E","v7":b"e","v8":b"x"}[model]
    return list(map(int,native("language_cli",command+text.encode(),workspace).split()))


def decode(ids, workspace=ROOT, model="v5"):
    command = {"v5":b"D","v7":b"d","v8":b"y"}[model]
    return native("language_cli",command+" ".join(map(str,ids)).encode("ascii"),workspace).decode()


def predict(questions, workspace=ROOT, model="v5"):
    check(questions,"Nedostaje pitanje")
    command={"v5":b"P","v6":b"Q","candidate":b"C","v7":b"V","v7-candidate":b"A",
             "v8":b"8","v8-candidate":b"9"}[model]
    limit=23 if model.startswith("v8") else 11
    for q in questions:
        check(q and "\n" not in q and len(q.encode())<=256 and len(q.split())<=limit,
              f"Use at most {limit} words and 256 bytes excluding identifiers.")
    raw = native("language_cli", command+"\n".join(questions).encode(),workspace)
    rows = [list(map(float,row.split())) for row in raw.splitlines()]
    check(len(rows)==len(questions) and all(len(row)==len(INTENTS) for row in rows),"Neispravan rezultat modela")
    return [(INTENTS[max(range(len(row)),key=row.__getitem__)],max(row)) for row in rows]


def corpus(split):
    data = []
    with (ROOT/"examples"/"language"/(split+".tsv")).open(encoding="utf-8") as src:
        for intent, group, original in csv.reader(src,delimiter="\t"):
            check(intent in INTENTS and group in ("latn","cyrl","en","mixed"),"Nepoznata oznaka skupa")
            normalized = canonical(words(original))
            check(0<len(normalized.split())<=(23 if split=="context-test" else 11),original)
            data.append((intent,group,original,normalized))
    return data


def training_input(rows):
    return "".join(f"{INTENTS.index(k)}\t{q}\t{n}\n" for k,_,q,n in rows).encode()


def train(workspace=ROOT):
    rows = corpus("train")
    print(dict(Counter(g for _,g,_,_ in rows)),flush=True)
    (workspace/"models").mkdir(exist_ok=True)
    print(native("train_language",training_input(rows),workspace).decode(),end="")


def validate_splits():
    seen=set()
    for split in ("train","dev","test"):
        for _,_,question,normalized in corpus(split):
            check(normalized not in seen, "Ponovljeno pitanje u skupovima "+question)
            seen.add(normalized)


def evaluate(workspace=ROOT,split="test"):
    validate_splits()
    test_rows = corpus(split)
    predictions = predict([row[3] for row in test_rows],workspace)
    counts, correct = Counter(), Counter()
    errors = []
    for (intent,group,original,_),(pred,score) in zip(test_rows,predictions,strict=True):
        counts[group] += 1
        if pred == intent:
            correct[group] += 1
        else:
            errors.append((intent,pred,round(score,3),original))
    for group,total in counts.items():
        print(f"{group} {correct[group]}/{total}")
    print(f"intent total={len(test_rows)} correct={sum(correct.values())}")
    for row in errors:
        print("error",*row)
    return sum(correct.values()), len(test_rows)


if __name__ == "__main__":
    import argparse
    import json
    parser=argparse.ArgumentParser(description="Klin ML 0.5 · BPE i klasifikacija pitanja")
    parser.add_argument("action",choices=("encode","decode","train","evaluate","predict"))
    parser.add_argument("text",nargs="?")
    options=parser.parse_args()
    try:
        check(options.action not in ("train","evaluate") or options.text is None,"Neočekivan argument")
        if options.action=="train":
            train()
        elif options.action=="evaluate":
            evaluate()
        else:
            check(options.text is not None,"Nedostaje ulaz")
            if options.action=="encode":
                print(json.dumps(encode(options.text)))
            elif options.action=="decode":
                ids=json.loads(options.text)
                check(isinstance(ids,list) and all(type(v) is int for v in ids),"Očekuje se niz celih brojeva")
                print(decode(ids))
            else:
                print(*predict([canonical(words(options.text))])[0])
    except (OSError,ValueError) as e:
        parser.error(str(e))
