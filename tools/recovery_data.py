"""Reproducible six-class dispatch training for global recovery."""
import argparse
from pathlib import Path

import context_data
import language as lang
import plan_data
import workflow_data as base

LABELS=plan_data.LABELS+("optimize",)
MODEL=Path("models/recovery-v12.bin")


def extra_rows():
    return base.test_rows("recovery-extra.tsv",LABELS)


def test_rows():
    return plan_data.test_rows()+base.test_rows("recovery-test.tsv",LABELS)+extra_rows()


def dataset():
    old=plan_data.dataset()
    rows=base.generate("recovery.txt",("ordinary","optimize"),old,())
    held=[r[-1] for r in test_rows()]
    known={r[-1] for r in rows+base.test_rows()+base.dataset()+context_data.dataset()}|context_data.held_out()
    lang.check(len(set(held))==len(held) and not known.intersection(held),"Overlapping recovery test questions.")
    return rows


def payload(rows):
    return base.payload(rows,LABELS,"R")


def predict(phrases,workspace=lang.ROOT):
    return base.predict(phrases,workspace,LABELS,"G")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export",type=Path)
    args=parser.parse_args()
    rows=dataset()
    if args.export:
        args.export.parent.mkdir(parents=True,exist_ok=True)
        args.export.write_text("".join(f"{k}\t{g}\t{q}\n" for k,g,q,_ in rows),encoding="utf-8")
    else:
        print(lang.native("workflow",payload(rows)).decode(),end="")
        print(MODEL)
