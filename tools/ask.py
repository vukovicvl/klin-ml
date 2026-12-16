"""Read-only bilingual interface. Only the explicitly mapped queries can run."""
import argparse
import csv
import json
import re
import sys
import sqlite3
from pathlib import Path

from language import CYR, ROOT, canonical, check, predict, words
from queries import Questions

EXAMPLE=ROOT/"examples"/"resilience"
THRESHOLD=0.70
# An intent requires both model support and a compatible question and entity shape.
# No substitution of another intent on failure.
CUES={
    "outage":r"prek|kvar|puk|pogod|pres[e]|ostaj|gub|lose|fail|cut|break|outage|affected|damage",
    "capacity":r"slobod|zauze|rezervis|raspoloz|kapac|stanje|spare|free|available|capacity|reserved|used",
    "backup":r"rezerv|alternativ|nezavis|drug[i]|zamensk|backup|alternat|protect|independent|second|spare",
    "trace":r"prat|isprat|prikazi|vlak|izlaz|kuda|fiber|fibre|trace|follow|strand|endpoint",
    "corridors":r"koridor|izmedju|putan|prav|tras|povez|zajedn|paths|routes|corridor|between|connect|linking|shared",
    "closure":r"spojn|spojev|cvor|kabl|deonic|cables|closure|junction|node|enclosure|connections|splice|sections",
    "budget":r"budzet|gubi[tck]|slabljen|snag|decibel|budget|power|loss|attenuation|margin",
}
UNSUPPORTED=r"obrisi|izmeni|promeni|dodaj|preusmeri|zameni|rezervisi|posalji|pomeri|kosta|cena|objasni|restart|reset|delete|remove|change|update|upload|send|write|edit|reserve\b|cost|price|weather|explain"
HELP={
    "outage":("Navedi jedan objekat, na primer kabl T1 ili rov TR01.","Specify one object, such as cable T1 or trench TR01."),
    "capacity":("Navedi kabl, deonicu ili dve centrale.","Specify a cable, section or two centers."),
    "backup":("Navedi uslugu ili dve centrale.","Specify a service or two centers."),
    "trace":("Navedi početni čvor, deonicu i broj vlakna.","Specify a starting site, section and fiber number."),
    "corridors":("Navedi dve različite centrale.","Specify two distinct centers."),
    "closure":("Navedi jednu spojnicu.","Specify one closure."),
    "budget":("Navedi uslugu za koju postoji proračun.","Specify a service with optical parameters."),
    "other":("Upit nije dovoljno jasan ili nije podržan. Pokušaj sa jednim pitanjem o mreži.",
             "This request is unclear or unsupported. Try a single network question."),
}
LATIN={v:k for k,v in CYR.items()}


def cyrillic(text):
    def convert(m):
        word=m.group()
        if word.startswith("{") or word in ("dB","dBm"):
            return word
        char=LATIN.get(word.lower(),word)
        return char.upper() if word[0].isupper() else char
    return re.sub(r"\{[^}]+\}|\bdBm?\b|lj|nj|dž|.",convert,text,flags=re.I|re.S)


def detect(text):
    if re.search("[а-яђјљњћџ]",text.lower()):
        return "cyrl"
    tokens=canonical(words(text)).split()
    english=set("a an the how many are which will is can if when what of who from between through where at on find list trace show calculate compute give suggest follow inspect free routes customers does lose fiber cable service power optical path spare backup closure circuit".split())
    serbian=set("na iz u od do kako sta ima mi za da li je su ako koji koja koje koliko kad izmedju koje ko pronadji prati pokazi ispisi prikazi izracunaj kroz servis uslugu vlakna".split())
    if tokens and tokens[0] in serbian:
        return "latn"
    return "en" if sum(t in english for t in tokens)>sum(t in serbian for t in tokens) else "latn"


def localized(lang, sr, en, *args):
    fmt=en if lang=="en" else cyrillic(sr) if lang=="cyrl" else sr
    return fmt.format(*args)


def route(path):
    return path["source"]+" "+" ".join(f'→ {h["section"]}#{h["fiber"]} → {h["end"]}' for h in path["hops"])


def respond(intent, info, lang, question=""):
    def say(sr,en,*args):
        return localized(lang,sr,en,*args)
    def distance(path):
        return route(path)+f'  ({path["length_m"]} m)'
    if intent=="outage":
        return say("Broj pogođenih korisnika je {0} ({1}). Broj pogođenih usluga je {2} ({3}).",
                   "Affected customers {0} ({1}). Affected services {2} ({3}).",
                   len(info["customers"]),", ".join(info["customers"]) or "—",
                   len(info["affected"]),", ".join(info["affected"]) or "—")+(
                       say(" Neizvestan uticaj na {0}."," Uncertain impact on {0}.",", ".join(info["unknown"])) if info["unknown"] else "")
    if intent=="capacity":
        if "sites" in info:
            return say("{0} → {1} · slobodnih putanja kroz celu mrežnu trasu {2}.",
                       "{0} → {1} · free end-to-end paths {2}.",*info["sites"],info["free_paths"])
        def count(c,kind):
            spans=c["ranges"].get(kind,[])
            return str(c[kind])+(" ("+", ".join(spans)+")" if spans else "")
        return "\n".join(say("{0} · slobodno {1}, rezervisano {2}, zauzeto {3}, blokirano {4}, nepoznato {5}.",
            "{0} · free {1}, reserved {2}, used {3}, blocked {4}, unknown {5}.",
            s,*(count(c,k) for k in ("free","reserved","used","blocked","unknown"))) for s,c in info["sections"].items())
    if intent=="backup":
        lines=[say("Pojedinačni predlozi po usluzi","Individual proposals per service")]
        if len(info)>1:
            lines.append(say("Predlozi mogu koristiti isto vlakno. Kapacitet se ne rezerviše.",
                             "Proposals may share a fiber. No capacity is reserved."))
        for service,data in info.items():
            value=distance(data["backup"]) if data["backup"] else say("Nema potvrđene rezerve.","No verified backup.")
            lines.append(service+" · "+value)
        return "\n".join(lines)
    if intent=="trace":
        states={"terminal":say("odredište","terminal"),"open":say("bez nastavka","open"),"cycle":say("petlja","cycle")}
        return "\n".join(distance(path)+" · "+states[path["status"]] for path in info)
    if intent=="corridors":
        summary=say("Različitih trasa {0}, ukupno putanja {1}. Zajednički međučvorovi {2}.",
                   "Distinct routes {0}, total paths {1}. Shared intermediate sites {2}.",
                   len(info["corridors"]),info["paths"],", ".join(info["shared_sites"]) or "—")
        return "\n".join([summary]+[" → ".join(c["sections"])+f' ({c["paths"]}) · {c["length_m"]} m' for c in info["corridors"]])
    if intent=="closure":
        cables=sorted({row["cable"] for row in info["cables"].values()})
        summary=say("{0} · kablova {1} ({2}), deonica {3} ({4}).",
                   "{0} · cables {1} ({2}), sections {3} ({4}).",
                   info["site"],len(cables),", ".join(cables),len(info["cables"]),", ".join(info["cables"]))
        if not re.search(r"\b(spojev|vez|connections|splice ranges|splice table|splice mapping|splices|spliced|joins)",question):
            return summary
        def span(section,first,last):
            return section+"#"+first+("–"+last if first!=last else "")
        lines=[summary]
        for row in info["links"]:
            left=span(row["left"],row["first"],row["last"])
            right=span(row["right"],row["to_first"],row["to_last"])
            lines.append(f'{left} ↔ {right} · {row["kind"]} {row["splitter"]}'.strip())
        return "\n".join(lines)
    if intent=="budget":
        return say("{0} · procenjeni gubitak {1} dB, prijem {2} dBm, margina nakon rezerve {3} dB.",
                   "{0} · estimated loss {1} dB, receive power {2} dBm, margin after reserve {3} dB.",
                   info["service"],*[f"{info[k]:.2f}" for k in ("loss_db","rx_dbm","margin_db")])
    raise ValueError("other")


def answer(engine, text, language="auto", workspace=ROOT):
    lang=detect(text) if language=="auto" else language
    normalized,slots=engine.parse(text)
    check(normalized and not re.search(r"\b("+UNSUPPORTED+")",normalized),"other")
    intent,score=predict([normalized],workspace)[0]
    check(intent in CUES and score>=THRESHOLD and re.search(r"\b("+CUES[intent]+")",normalized),"other")
    return calculate(engine,lang,normalized,slots,intent,score)


def calculate(engine,lang,normalized,slots,intent,score):
    if intent=="outage" and any(k=="number" for k,_ in slots):
        check(re.search(r"\b(vlak|fiber|fibre|strand)",normalized),"outage")
    result=engine.execute(intent,slots)
    return dict(language=lang,intent=intent,score=round(score,6) if score is not None else None,entities=slots,
                answer=respond(intent,result,lang,normalized).strip(),result=result)


def main(session_type=None):
    version="0.6" if session_type else "0.5"
    parser=argparse.ArgumentParser(description=f"Klin {version} · pitanja o optičkoj mreži")
    if session_type:
        parser.add_argument("--candidate",action="store_true")
    parser.add_argument("question",nargs="?")
    parser.add_argument("--source",type=Path,default=EXAMPLE)
    parser.add_argument("--lang",choices=("auto","latn","cyrl","en"),default="auto")
    parser.add_argument("--json",action="store_true")
    args=parser.parse_args()
    engine=Questions(args.source)
    session=session_type(engine,args.lang,model="candidate" if args.candidate else "v6") if session_type else None
    def ask(text):
        try:
            response=session.turn(text) if session else answer(engine,text,args.lang)
            print(json.dumps(response,ensure_ascii=False) if args.json else response["answer"],flush=True)
            return 0
        except (ValueError,KeyError,OSError,csv.Error,OverflowError,sqlite3.Error) as error:
            lang=detect(text) if args.lang=="auto" else args.lang
            reason=str(error)
            if reason in HELP:
                message=localized(lang,*HELP[reason])
            elif reason.startswith("ID "):
                message=localized(lang,"Nepoznata oznaka {0}.","Unknown identifier {0}.",reason[3:])
            elif reason.startswith("ambiguous ID "):
                message=localized(lang,"Navedi vrstu objekta za oznaku {0}.","Specify the object type for {0}.",reason[13:])
            elif reason in ("optics.csv","services.csv"):
                message=localized(lang,"Nedostaju ispravni podaci u {0}.","Missing or invalid data in {0}.",reason)
            else:
                message=localized(lang,"Proveri ulaz ili podatke.","Check input or data.")+" "+reason
            print(json.dumps(dict(error=message),ensure_ascii=False) if args.json else message,file=sys.stderr)
            return 2
    if args.question is not None:
        return ask(args.question)
    if sys.stdin.isatty():
        menu="/help · /reset · /exit" if session else "/exit"
        print(f"Klin ML {version} · {menu}",flush=True)
    for line in sys.stdin:
        if line.strip()=="/exit":
            break
        if line.strip():
            ask(line.strip())
    return 0


if __name__=="__main__":
    try:
        sys.exit(main())
    except (ValueError,OSError,KeyError,csv.Error,OverflowError) as error:
        sys.exit(f"Klin | {error}")
