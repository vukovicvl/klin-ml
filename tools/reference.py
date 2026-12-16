"""Compare end-to-end lengths against independent reference observations."""
from pathlib import Path
import argparse

import ask
from assistant import Assistant
from geo import csv_rows, integer, ident, check


def verify(source):
    engine=ask.Questions(source)
    seen=set()
    for row in csv_rows(source/"routes.csv","source destination length_m"):
        a,b=ident(row["source"]),ident(row["destination"])
        pair=frozenset((a,b))
        check(a!=b and pair not in seen,"Invalid or duplicate site pair.")
        seen.add(pair)
        meters=integer(row["length_m"])
        paths=[]
        for start,end in ((a,b),(b,a)):
            question=f"Can you tell me which physical routes connect {start} and {end} and how long they are?"
            reply=Assistant(engine).turn(question)
            check(reply["intent"]=="corridors" and reply["classifier"]=="v8" and
                  reply["entities"]==(("site",start),("site",end)),"Unexpected query dispatch.")
            matches=[r for r in reply["result"]["corridors"] if r["length_m"]==meters]
            check(matches,f"No route from {start} to {end} matching {meters} m.")
            paths.append({tuple(r["sections"]) for r in matches})
        check(any(path[::-1] in paths[1] for path in paths[0]),"No matching reverse route.")
        print(f"{a} – {b}  {meters} m  OK")
    check(seen,"No reference routes supplied.")
    return len(seen)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    args=parser.parse_args()
    print("PASS",verify(args.source),"reference lengths, checked in both directions")
