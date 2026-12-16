"""One turn of memory and explicit review of read-only optical-network queries."""
import csv
import re
import sys
from dataclasses import dataclass, replace

import ask
import language as lang
import reviews

HELP = """Unesi pitanje o mreži. Za nastavak koristi npr. „A na E4b?” ili „A vlakno 15?”.
/pregled prikazuje formulaciju i oznaku za obuku
/ispravi NAMERA ponavlja proračun sa ručno izabranom namerom
/potvrdi lokalno beleži samo oznaku i normalizovanu formulaciju
/reset briše kontekst sesije, /exit zatvara razgovor
Namere su outage, capacity, backup, trace, corridors, closure, budget i other."""
# Only a short, explicit continuation may reuse the last successful request.
FOLLOW = re.compile(r"^(a|i|what about|how about|and)(?: |$)")
REPLACE = re.compile(
    r"(?:|na|za|iz|u|in|on|for|at|from|izmedju i|between and|od do|from to|"
    r"(?:(?:na|za|u|on|for|at|in) )?(?:vlakno|vlakno broj|fiber|strand|deonici|section|"
    r"kablu|kabl|cable|spojnici|spojnicu|closure|servis|uslugu|service))"
)
SHORT = {
    "koliko je slobodnih":"koliko je slobodnih vlakana",
    "koliko ima slobodnih":"koliko ima slobodnih vlakana",
    "koliko je zauzetih":"koliko je zauzetih vlakana",
    "slobodna":"slobodna vlakna",
    "how many are free":"how many free fibers",
    "budzet":"izracunaj opticki budzet",
    "opticki budzet":"izracunaj opticki budzet",
    "rezerva":"pronadji rezervnu trasu",
    "rezervna trasa":"pronadji rezervnu trasu",
    "rezervna putanja":"pronadji rezervnu putanju",
    "backup":"find a backup route",
    "ako pukne":"ko gubi servis ako pukne kabl",
}
# Missing IDs may be inherited only for known, complete continuations.
# An unrecognized name in a new question must never select the old service.
ELLIPSIS = set(SHORT) | {
    "koliko je slobodnih vlakana","koliko ima slobodnih vlakana",
    "koliko je zauzetih vlakana","koliko ima zauzetih vlakana",
    "slobodna vlakna","zauzeta vlakna","koje su trase","koliko ima trasa",
    "optical budget","backup route","how many free fibers","free fibers",
}
DENY = re.compile(r"\b("+ask.UNSUPPORTED+r"|zauzmi|oslobodi|sacuvaj|premesti|preimenuj|cancel|rename|move|release|save)")


@dataclass(frozen=True)
class Request:
    phrase: str
    slots: tuple
    language: str
    continued: bool
    corrected: str | None = None


class Conversation:
    cues=ask.CUES
    deny=DENY

    def follow(self,phrase):
        return FOLLOW.match(phrase)

    def __init__(self, engine, language="auto", model="v6", workspace=lang.ROOT):
        self.engine=engine
        self.language=language
        self.model=model
        self.workspace=workspace
        self.reset()

    def reset(self):
        self.previous=None
        self.pending=None
        self.label=None

    def resolve(self,text,previous):
        phrase,slots=self.engine.parse(text)
        slots=tuple(slots)
        output=ask.detect(text) if self.language=="auto" else self.language
        follow=self.follow(phrase)
        if not follow:
            return Request(phrase,slots,output,False)
        if self.language=="auto" and output!="cyrl":
            output="en" if follow[1] in ("and","what about","how about") else "latn"
        rest=phrase[follow.end():]
        if REPLACE.fullmatch(rest):
            lang.check(previous and slots,"other")
            if rest.startswith(("vlakno","fiber","strand")):
                lang.check(len(slots)==1 and slots[0][0]=="number","trace")
            if len(slots)==1 and slots[0][0]=="number":
                lang.check(any(k=="number" for k,_ in previous.slots),"trace")
                slots=tuple(slots[0] if k=="number" else (k,v) for k,v in previous.slots)
            return Request(previous.phrase,slots,output,True,previous.corrected)
        if not slots:
            lang.check(previous and rest in ELLIPSIS,"other")
            return Request(SHORT.get(rest,rest),previous.slots,output,True)
        return Request(SHORT.get(rest,rest),slots,output,False)

    def classify(self,query):
        return lang.predict([query.phrase],self.workspace,self.model)[0]

    def run(self,manual=None):
        query=self.pending
        lang.check(query and query.phrase,"other")
        self.label=None
        self.previous=None
        if manual=="other":
            self.label=manual
            return dict(intent="other",answer="Upit je označen kao nepodržan. Potvrdi sa /potvrdi.")
        lang.check(not self.deny.search(query.phrase),"other")
        manual=manual or query.corrected
        if manual is None:
            intent,score=self.classify(query)
            lang.check(score>=ask.THRESHOLD,"other")
        else:
            intent,score=manual,None
        lang.check(intent in self.cues and re.search(r"\b("+self.cues[intent]+")",query.phrase),"other")
        if intent=="closure" and re.search(r"\b(spojnic|closure|enclosure)",query.phrase):
            lang.check(all(self.engine.net.nodes[n]["kind"]=="closure"
                           for k,n in query.slots if k=="site"),"closure")
        result=ask.calculate(self.engine,query.language,query.phrase,query.slots,intent,score)
        self.previous=replace(query,corrected=manual)
        self.label=intent
        return dict(**result,continued=query.continued,manual=manual is not None,model=self.model)

    def turn(self,text):
        text=text.strip()
        if text=="/help":
            return dict(answer=HELP)
        if text=="/reset":
            self.reset()
            return dict(answer="Kontekst je obrisan.")
        if text=="/pregled":
            lang.check(self.pending,"Nema pitanja za pregled.")
            return dict(answer=f"{self.label or '—'} · {self.pending.phrase}")
        if text.startswith("/ispravi "):
            self.label=None
            label=text.split(maxsplit=1)[1]
            lang.check(label in lang.INTENTS,"Nepoznata namera. Pogledaj /help.")
            return self.run(manual=label)
        if text=="/potvrdi":
            lang.check(self.pending and self.label,"Nema odgovora za potvrdu.")
            saved=reviews.confirm(self.workspace,self.label,self.pending.phrase)
            return dict(saved=saved,answer="Potvrda je zabeležena." if saved else "Potvrda već postoji.")
        lang.check(not text.startswith("/"),"Nepoznata komanda. Pogledaj /help.")
        previous=self.previous
        self.reset()
        self.pending=self.resolve(text,previous)
        return self.run()


if __name__=="__main__":
    try:
        sys.exit(ask.main(Conversation))
    except (ValueError,OSError,KeyError,csv.Error,OverflowError) as error:
        sys.exit(f"Klin | {error}")
