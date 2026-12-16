"""English-first training data for the 1.1 plan classifier."""
import argparse
from pathlib import Path

import context_data
import language as lang
import workflow_data as base

LABELS=("ordinary","compare","combined","policy","explain")
MODEL=Path("models/plans-v11.bin")


def test_rows():
    return base.test_rows("plan-test.tsv",LABELS)


def dataset():
    previous=base.dataset()
    rows=base.generate("plans.txt",LABELS,previous,base.LABELS)
    seen={r[-1] for r in rows}
    before={r[-1] for r in base.test_rows()}
    lang.check(not (seen & before),"Overlap with the 1.0 test set.")
    held={r[-1] for r in test_rows()}
    known=seen|before|{r[-1] for r in previous}|{r[-1] for r in context_data.dataset()}|context_data.held_out()
    lang.check(not (held & known),"Overlap with the 1.1 test set.")
    return rows


def payload(rows):
    return base.payload(rows,LABELS,"A")


def predict(phrases,workspace=lang.ROOT):
    return base.predict(phrases,workspace,LABELS,"C")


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
