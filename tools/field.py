"""Compare observed peers with GIS records. Only explicit confirmations enter learning."""
from pathlib import Path
from geo import csv_rows, check, integer
from gis import Network, ROOT


class Observations:
    def __init__(self, source, workspace=ROOT):
        self.net = Network(source,workspace=workspace)
        folder = Path(source) if Path(source).is_dir() else Path(source).parent
        data = csv_rows(folder/"observations.csv", "site left fiber right observed status partition")
        self.confirmed = []
        self.pending = 0
        sites = {}
        for row in data:
            check(row["status"] in ("confirmed","pending"), "Nepoznat status nalaza")
            if row["status"] == "pending":
                self.pending += 1
                continue
            part, site = row["partition"], row["site"]
            check(part in ("train","test"), "Nepoznat skup za obuku ili test")
            check(sites.setdefault(site,part) == part, f"Čvor {site} se javlja u obuci i testu")
            check((row["right"] == "-") == (row["observed"] == "-"), "Za slobodan kraj unesi -,-")
            self.confirmed.append(row)

    def args(self, rows):
        query = [len(rows)]
        for r in rows:
            right, fiber = 0, 0
            if r["right"] != "-":
                right, fiber = self.net.index[r["right"]], integer(r["observed"])
            query.extend([self.net.node[r["site"]],self.net.index[r["left"]],integer(r["fiber"]),right,fiber])
        return query

    def compare(self):
        lines = self.net.run(7,*self.args(self.confirmed))
        records = []
        for row,line in zip(self.confirmed,lines,strict=True):
            _, end, mismatch, usable = line.split()
            stored = "-"
            if int(end) != -1:
                hop = self.net.hop(int(end))
                stored = f'{hop["section"]}#{hop["fiber"]}'
            records.append({**row, "gis":stored, "mismatch":mismatch=="1", "eligible":usable=="1"})
        return dict(pending=self.pending, confirmed=len(records),
                    mismatches=sum(r["mismatch"] for r in records), records=records)

    def learn(self):
        result = self.compare()
        rows = [r for r in result["records"] if r["partition"]=="train" and r["eligible"]]
        self.net.run(8,*self.args(rows))
        return dict(training=len(rows), mismatches=sum(r["mismatch"] for r in rows),
                    candidate="models/splices-v4.bin")

    def evaluate(self):
        result = self.compare()
        rows = [r for r in result["records"] if r["partition"]=="test" and r["eligible"]]
        lines = self.net.run(9,*self.args(rows))
        scores = {version:dict(tp=0,fp=0,tn=0,fn=0) for version in ("v3","v4")}
        for row,line in zip(rows,lines,strict=True):
            _,label,old,new = line.split()
            check(int(label) == int(row["mismatch"]), "Nedosledna oznaka primera")
            for version,value in (("v3",old),("v4",new)):
                predicted = float(value)>=0.90
                key = ("t" if predicted == bool(int(label)) else "f")+("p" if predicted else "n")
                scores[version][key] += 1
        return dict(test=len(rows),**scores)
