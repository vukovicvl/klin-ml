"""Measure intent selection separately from the guarded GIS query."""
from collections import Counter

import ask
import language


def queries(engine,split,workspace=language.ROOT,verbose=True):
    counts=Counter()
    for expected,_,question,_ in language.corpus(split):
        try:
            chosen=ask.answer(engine,question,workspace=workspace)["intent"]
        except ValueError as exc:
            reason=str(exc)
            if reason not in ask.HELP:
                raise
            chosen=None
        if chosen is None:
            status="blocked" if expected=="other" else "declined"
        else:
            status="correct" if chosen==expected else "wrong"
        counts[status]+=1
        if verbose and status in ("declined","wrong"):
            print(status,expected,chosen or "—",question)
    if verbose:
        print("GIS"," ".join(f"{k}={counts[k]}" for k in ("correct","declined","wrong","blocked")))
    return counts


if __name__=="__main__":
    engine=ask.Questions(ask.EXAMPLE)
    for group in ("dev","test"):
        print(group)
        language.evaluate(split=group)
        queries(engine,group)
