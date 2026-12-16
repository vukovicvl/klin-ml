"""Reproducible transport networks. Keep the intended peer map outside the input graph."""
import csv
from dataclasses import dataclass
import random

from gis import Network


@dataclass
class Fixture:
    net: Network
    sites: list
    intended: dict
    recorded: dict


def generate(folder,test=False):
    rng=random.Random(97531 if test else 91234)
    prefix="E" if test else "T"
    nodes=[["id","kind"]]
    sections=[["id","cable","start","end","fibers","length_m"]]
    joins=[["site","kind","left","first","last","right","to_first","to_last","splitter"]]
    sites=[]
    intended={}
    recorded={}
    for hub in range(6 if test else 18):
        site=f"{prefix}{hub}"
        sites.append(site)
        nodes.append([site,"closure"])
        arms=rng.choice((3,4,5))
        block=rng.choice((8,16,24) if test else (6,12,18))
        capacity=block*rng.choice((4,6))
        outputs=[]
        inputs=[]
        for i in range(2*arms):
            name=f"{site}A{i}"
            center=f"{site}C{i}"
            nodes.append([center,"center"])
            far=center
            if i%3==0:
                far=f"{site}J{i}"
                nodes.append([far,"closure"])
                sections.append([name+"X",name,center,far,capacity,1250])
                joins.append([far,"express",name+"X",1,capacity,name,1,capacity,""])
            a,b=rng.choice(((site,far),(far,site)))
            sections.append([name,name,a,b,capacity,rng.randint(500,8000)])
            group=inputs if i<arms else outputs
            group.extend((name,n) for n in range(1,capacity+1,block))
        rng.shuffle(outputs)
        for (src,x),(dst,y) in zip(inputs,outputs,strict=True):
            numbers=list(range(y,y+block))
            if rng.randrange(2):
                numbers.reverse()
            # Real designs can have short valid exceptions within longer runs.
            if rng.randrange(10)==0:
                numbers[:3]=numbers[1:3]+numbers[:1]
            for offset,peer in enumerate(numbers):
                key=(site,src,x+offset)
                intended[key]=(dst,peer)
                recorded[key]=(dst,peer)
        keys=[k for k in recorded if k[0]==site]
        rng.shuffle(keys)
        # Missing rows are withheld separately from swapped, still-occupied ends.
        for k in keys[:len(keys)//24]:
            del recorded[k]
        used=set()
        for k in keys[len(keys)//24:]:
            if len(used)>=len(keys)//10:
                break
            other=(site,k[1],k[2]+1) if rng.randrange(2) else rng.choice(keys)
            if k==other or other not in recorded or k in used or other in used:
                continue
            recorded[k],recorded[other]=recorded[other],recorded[k]
            used.update((k,other))
    for (site,src,fiber),(dst,peer) in recorded.items():
        joins.append([site,"splice",src,fiber,fiber,dst,peer,peer,""])
    for file,rows in (("nodes",nodes),("sections",sections),("links",joins)):
        with (folder/(file+".csv")).open("w",newline="",encoding="utf-8") as stream:
            csv.writer(stream).writerows(rows)
    return Fixture(Network(folder),sites,intended,recorded)
