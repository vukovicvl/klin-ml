"""Klin ML 1.2. English by default, Serbian when requested or clearly detected."""
import argparse
import csv
from dataclasses import replace
import json
from pathlib import Path
import re
import sqlite3
import sys

import ask
import closure_graph
import context_data
import dialog
import english_data
import language as lang
import network_memory
import recovery
import replies
import reviews
import scenarios
import splice_graph
import workflows

HELP="""Ask about the fiber network. Try "Which cables enter closure J1?"
Use "What about J2?" to change the site, or /reset to clear context.
Try "If cable T1 breaks, which services are affected and what backups are available?"
/restore ID                  Simulate a failure and check backup paths and splices
/optimize T1 [+ B1]          Compare greedy and global recovery assignments
                             Optional --separate-trenches and --require-margin
/compare T1 vs TR01 vs T1+B1 Compare independent scenarios, combining failures with +
/simulate T1 + B1            Simulate simultaneous failures
/policy T1                   Compare standard and separate-trench plans
/why TRUNK-A [B1a [4]]       Explain a standalone backup choice
/run QUESTION | QUESTION     Run up to six independent questions
/graph SITE                  Show joined sections and splice review
/splices SITE                Check splices and remote centers with the graph model
/splices SITE SECTION FIBER  Predict a peer for one spliced or open end
/remember NAME               Save the last successful query locally
/memory · /recall NAME       List queries or run a saved one
/forget NAME                 Delete one saved query
/review · /correct INTENT    Inspect the training phrase or correct its intent
/confirm                     Save this phrase and label locally for later training
/exit                        End this session
Choose from outage, capacity, backup, trace, corridors, closure, budget and other."""
ALIASES={"/pregled":"/review","/ispravi":"/correct","/potvrdi":"/confirm","/spojevi":"/splices",
         "/oporavak":"/restore",**scenarios.ALIASES}
EXTRA={
    "outage":"fault|impact|sever|disconnect|offline|broken|losing|lost|damage|affect|go down",
    "capacity":"unused|unoccupied|occupied|vacant|occupancy|utilization|utilisation|availability|usage|in use|usable|can (i|we) (still )?use",
    "backup":"back up|standby|fallback|diverse|redundan|another|druga|drugu",
    "trace":"track|core|destination|far end",
    "corridors":"links|path|route|link|share|common|intermediate",
    "closure":"joint|cables|connection|section|spliced|mapping",
    "budget":"losses|signal|margin|decibel|receiver|gubit|slabljen",
}
SERBIAN=set("""ko koliko koji koje koja kroz kuda gde pokazi proveri pronadji navedi prati
izracunaj prikazi izlistaj izmedju kabl vlakana vlakno vlakna opticki spojnicu spojnici spojnica kablova
deonice deonici slobodnih slobodna optickog strana trase rezervna prekid prekida kako sta ukupno
gubi korisnika ima mogu moze putanja budzet vezu korisnici ako posle ispisi uslugu da li trazim je su
od iz na za u do ko trasa snage do proceni izracunati isprati pokazi preko servis daj
uporedi zasto objasni kvarove istovremeno zajedno puknu optimizuj optimiziraj oporavak""".split())
ENGLISH=set("""show how which what who where are is has does do can please the from on of to in for
over between cable closure splice route routes path loss trace free available fiber fibers fibre fibres
strand strands link power find calculate check list count follow give estimate affected outage capacity""".split())


def detect(text):
    if re.search("[а-яђјљњћџ]",text.lower()):
        return "cyrl"
    tokens=lang.canonical(lang.words(text)).split()
    sr=sum(t in SERBIAN for t in tokens)
    en=sum(t in ENGLISH for t in tokens)
    if text.lower().startswith("a ") and en==0:
        return "latn"
    return "latn" if sr>en or re.search("[đčćšž]",text.lower()) else "en"


class Assistant(dialog.Conversation):
    cues={k:ask.CUES[k]+"|"+v for k,v in EXTRA.items()}
    # Distinguish the noun in an optical budget from the imperative "reserve".
    _verbs=dialog.DENY.pattern+r"|\b(allocate|assign|book|modify|disconnect\b|export|purchase|buy|owner|owns|install\b|email|upload|print\b|maintains|remov|delete|prebaci|vlasnik)"
    _reserve=r"(?<!the )(?<!after )(?<!power )(?<!much )"
    deny=re.compile(_verbs.replace(r"reserve\b",_reserve+r"reserve\b"))
    context_deny=re.compile(_verbs.replace(r"reserve\b",_reserve+r"(?<!engineering )reserve\b"))

    def __init__(self,engine,language="auto",model="v8",workspace=lang.ROOT,graph_candidate=False):
        super().__init__(engine,language,model,workspace)
        self.graph_candidate=graph_candidate
        self.limit=23 if model.startswith("v8") else 11
        if self.limit==23:
            self.deny=self.context_deny
        self.input_language="en"
        self.classifier=model

    def follow(self,phrase):
        # "I need ..." starts an English request. Serbian "i" means "and".
        if self.limit==23 and self.input_language=="en" and phrase.startswith("i "):
            return None
        return super().follow(phrase)

    def resolve(self,text,previous):
        self.input_language=detect(text)
        # A common English hyphenated adjective is not an inventory identifier.
        text=re.sub(r"\bend-to-end\b","end to end",text,flags=re.I)
        text=re.sub(r"^(what about|how about|and) (fibre|core)\b",r"\1 fiber",text,flags=re.I)
        req=super().resolve(text,previous)
        phrase=req.phrase
        if self.limit==11 and len(phrase.split())>11:
            phrase=re.sub(r"^(?:please |could you |can you |would you |tell me |show me )+","",phrase)
        lang.check(0<len(phrase.split())<=self.limit and len(phrase.encode())<=256,
                   f"Use at most {self.limit} words and 256 bytes excluding IDs.")
        output=self.input_language if self.language=="auto" else self.language
        return replace(req,language=output,phrase=phrase)

    def classify(self,query):
        self.classifier=self.model
        choice,confidence=super().classify(query)
        if (self.input_language!="en" and len(query.phrase.split())<=11 and
                (self.model=="v8" or (self.model=="v7" and confidence<ask.THRESHOLD))):
            second,score=lang.predict([query.phrase],self.workspace,"v6")[0]
            if score>=ask.THRESHOLD and confidence<ask.THRESHOLD:
                self.classifier="v6"
                choice,confidence=second,score
            elif self.model=="v8" and second!=choice and score>=ask.THRESHOLD and second in self.cues:
                # Only allow two earlier classifiers to outvote
                # a confident Serbian prediction before any GIS call.
                third,prob=lang.predict([query.phrase],self.workspace,"v7")[0]
                if (third==second and prob>=ask.THRESHOLD
                        and re.search(r"\b("+self.cues[second]+")",query.phrase)):
                    self.classifier="v6+v7"
                    choice,confidence=second,min(score,prob)
        if choice=="backup" and re.search(r"\b(snag|power|loss|budzet|budget|slabljen)",query.phrase):
            raise ValueError("other")
        return choice,confidence

    def render(self,response):
        if response["intent"]=="closure":
            response["result"]["adjacency"]=closure_graph.adjacency(response["result"])
        try:
            replies.render(response,self.workspace)
        except (ValueError,OSError):
            # Preserve the deterministic rendering if the optional decoder fails.
            response["decoder"]="fallback"
        return response

    def run(self,manual=None):
        self.classifier=None
        if self.model.startswith("v8") and self.pending and workflows.requested(self.pending):
            # Compound requests must never become single-intent training labels.
            query=self.pending
            self.reset()
            lang.check(manual is None and not self.deny.search(query.phrase),"other")
            result=workflows.answer(self.engine,query,self.workspace,self.graph_candidate)
            self.previous=query
            return result
        if manual=="other":
            lang.check(self.pending and self.pending.phrase,"No question to correct.")
            self.label="other"
            self.previous=None
            return dict(intent="other",answer="Marked as unsupported. Use /confirm to save the label.")
        response=super().run(manual)
        return self.render(dict(**response,classifier=self.classifier))

    def bookmark(self,action,name):
        if action=="recall":
            self.reset()
            fresh=ask.Questions(self.engine.source)
            intent,slots=network_memory.command(self.workspace,fresh,action,name)
            self.engine=fresh
            output="en" if self.language=="auto" else self.language
            # Replay typed arguments only. Never store or train on recalled prose.
            result=ask.calculate(fresh,output,"fiber connections",slots,intent,None)
            return self.render(dict(**result,recalled=name,model=self.model))
        slots=self.previous.slots if self.previous else ()
        items=network_memory.command(self.workspace,self.engine,action,name,self.label,slots)
        if action=="memory":
            return dict(answer=", ".join(items) or "No saved queries.",names=items)
        return dict(answer=("Saved " if action=="remember" else "Forgot ")+name+".")

    def batch(self,parts):
        self.reset()
        questions=[q.strip() for q in parts]
        lang.check(2<=len(questions)<=6 and all(q and "/" not in q and "|" not in q
                   and not scenarios.SEQUENCE.search(q) for q in questions),"batch")
        operations=[]
        for question in questions:
            # Do not inherit slots, manual corrections or pending reviews between questions.
            single=Assistant(self.engine,self.language,self.model,self.workspace,self.graph_candidate)
            operations.append(single.turn(question))
        return dict(model="v11",intent="batch",read_only=True,steps=[op["intent"] for op in operations],
                    result=dict(operations=operations),
                    answer="\n".join(f'{i}. {op["answer"]}' for i,op in enumerate(operations,1)))

    def turn(self,text):
        text=text.strip()
        if not text.startswith("/"):
            if self.model.startswith("v8"):
                parts=scenarios.SEQUENCE.split(text)
                if len(parts)>1:
                    return self.batch(parts)
                phrase=lang.canonical(lang.words(text))
                if recovery.SIGNAL.search(phrase):
                    self.reset()
                    request=recovery.natural(self.engine,text,self.workspace,self.deny)
                    output=detect(text) if self.language=="auto" else self.language
                    return recovery.answer(self.engine,request,output,self.workspace,self.graph_candidate)
                if scenarios.signals(phrase):
                    self.reset()
                    request=scenarios.natural(self.engine,text,self.workspace,self.deny)
                    output=detect(text) if self.language=="auto" else self.language
                    return scenarios.answer(self.engine,request,output,self.workspace,self.graph_candidate)
            return super().turn(text)
        cmd,_,arg=text.partition(" ")
        cmd=ALIASES.get(cmd,cmd)
        arg=arg.strip()
        if cmd=="/run":
            return self.batch(arg.split("|"))
        if cmd in recovery.COMMANDS:
            self.reset()
            request=recovery.explicit(self.engine,arg)
            output=self.language
            if output=="auto":
                output="latn" if cmd=="/optimizuj" else "en"
            return recovery.answer(self.engine,request,output,self.workspace,self.graph_candidate)
        if cmd in scenarios.COMMANDS:
            self.reset()
            request=scenarios.explicit(self.engine,cmd,arg)
            output=self.language
            if output=="auto":
                output="latn" if text.partition(" ")[0] in scenarios.ALIASES else "en"
            return scenarios.answer(self.engine,request,output,self.workspace,self.graph_candidate)
        if cmd=="/help":
            help_text=(dialog.HELP+"\n/spojevi ČVOR [DEONICA VLAKNO] proverava spojeve i centrale"
                       "\n/oporavak ID simulira prekid i traži rezervne trase"
                       "\n/optimizuj T1 poredi dodelu redom i zajednički izbor rezervi"
                       "\n--separate-trenches razdvaja rovove, --require-margin zahteva potvrđenu marginu"
                       "\n/uporedi T1 vs TR01 vs T1+B1 poredi prekide, /simuliraj T1+B1 ih spaja"
                       "\n/politika T1 poredi planove sa i bez razdvajanja rovova"
                       "\n/zasto TRUNK-A E1a objašnjava izbor rezerve, /pokreni PITANJE | PITANJE odvaja upite"
                       if self.language in ("latn","cyrl") else HELP)
            return dict(answer=help_text)
        if cmd=="/reset":
            self.reset()
            return dict(answer="Session context cleared.")
        if cmd=="/review":
            lang.check(self.pending,"No question to review.")
            return dict(answer=f"{self.label or '—'} · {self.pending.phrase}")
        if cmd=="/correct":
            self.label=None
            lang.check(arg in lang.INTENTS,"Unknown intent. Use /help for the list.")
            return self.run(arg)
        if cmd=="/confirm":
            lang.check(self.pending and self.label,"No answer to confirm.")
            if self.model.startswith("v8"):
                saved=context_data.confirm(self.workspace,self.label,self.pending.phrase)
            else:
                saved=reviews.confirm(self.workspace,self.label,self.pending.phrase,
                                      english_data.dataset,english_data.held_out)
            return dict(saved=saved,answer="Review saved." if saved else "Review already saved.")
        if cmd in ("/remember","/memory","/forget","/recall"):
            return self.bookmark(cmd[1:],arg)
        if cmd=="/graph":
            self.reset()
            data=closure_graph.view(self.engine,arg,self.workspace)
            return dict(answer=closure_graph.describe(data),result=data)
        if cmd=="/restore":
            self.reset()
            phrase,slots=self.engine.parse(arg)
            lang.check(phrase in ("","section","cable","deonica","kabl","trench","duct","site","fiber","vlakno"),
                       "outage")
            output=self.language
            if output=="auto":
                output="latn" if text.startswith("/oporavak ") else "en"
            query=dialog.Request(phrase,tuple(slots),output,False)
            return workflows.answer(self.engine,query,self.workspace,self.graph_candidate,explicit=True)
        if cmd=="/splices":
            self.reset()
            data=splice_graph.inspect(self.engine.net,arg.split(),self.workspace,self.graph_candidate)
            language=self.language
            if language=="auto":
                language="latn" if text.startswith("/spojevi ") else "en"
            return dict(answer=splice_graph.describe(data,language),result=data)
        raise ValueError("Unknown command. Use /help.")


def message(reason,text,language):
    output=detect(text) if language=="auto" else language
    if reason in ask.HELP:
        return ask.localized(output,*ask.HELP[reason])
    if reason=="optimize":
        return ask.localized(output,"Probaj /optimizuj T1 ili /optimizuj T1+B1 --separate-trenches.",
                             "Try /optimize T1 or /optimize T1+B1 --separate-trenches.")
    if reason=="scenario":
        return ask.localized(output,"Probaj /uporedi T1 vs TR01, /simuliraj T1+B1, /politika T1 ili /zasto TRUNK-A E1a.",
                             "Try /compare T1 vs TR01, /simulate T1+B1, /policy T1 or /why TRUNK-A E1a.")
    if reason=="batch":
        return ask.localized(output,"Navedi od dva do šest potpunih pitanja bez komandi.",
                             "Provide two to six complete questions without commands.")
    if reason=="workflow":
        return ask.localized(output,"Nejasan zahtev. Probaj /oporavak ID ili /spojevi ČVOR [DEONICA VLAKNO].",
                             "Unclear workflow. Try /restore ID or /splices SITE [SECTION FIBER].")
    if reason.startswith("ID "):
        return ask.localized(output,"Nepoznata ili neodgovarajuća oznaka {0}.",
                             "Unknown or incompatible identifier {0}.",reason[3:])
    if reason.startswith("ambiguous ID "):
        return "Specify the object type for "+reason[13:]+", for example cable or section."
    if reason in ("optics.csv","services.csv"):
        return "Missing or invalid data in "+reason+"."
    if reason in ("question","number"):
        return "Check the question and fiber number. Use one question per line."
    if output=="en" and re.search("[šđčćž]",reason.lower()):
        return "Check the site, section, fiber number and network records."
    return reason


def main():
    parser=argparse.ArgumentParser(description="Klin ML 1.2 · Ask about a local fiber network.")
    parser.add_argument("question",nargs="?",help="Omit to start a conversation")
    parser.add_argument("--source",type=Path,default=ask.EXAMPLE,help="Network directory or GeoJSON file")
    parser.add_argument("--lang",choices=("auto","en","latn","cyrl"),default="auto",
                        help="Reply language. Auto favors English and recognizes Serbian.")
    parser.add_argument("--model",choices=("v7","v8"),default="v8")
    parser.add_argument("--candidate",action="store_true",help="Use the locally reviewed model")
    parser.add_argument("--graph-candidate",action="store_true",help="Use the local graph model for splice reviews and workflows")
    output=parser.add_mutually_exclusive_group()
    output.add_argument("--json",action="store_true",help="Emit one JSON object per turn")
    output.add_argument("--geojson",action="store_true",help="Emit a GIS layer for one workflow")
    args=parser.parse_args()
    if args.geojson and (not args.question or not args.question.strip() or (args.question.strip().startswith("/") and
                        ALIASES.get(args.question.split()[0],args.question.split()[0])
                        not in ("/restore","/compare","/simulate","/policy",*recovery.COMMANDS))):
        parser.error("--geojson requires a workflow or outage scenario.")
    errors=(ValueError,KeyError,OSError,csv.Error,OverflowError,sqlite3.Error)
    def emit(data,error=False):
        print(json.dumps(data,ensure_ascii=False) if args.json else data["error" if error else "answer"],
              file=sys.stderr if error else sys.stdout,flush=True)
    try:
        session=Assistant(ask.Questions(args.source),args.lang,args.model+("-candidate" if args.candidate else ""),
                          graph_candidate=args.graph_candidate)
    except errors:
        emit(dict(error=f"Cannot load network from {args.source}. Check the GIS files."),True)
        return 2
    if sys.stdin.isatty() and args.question is None and not args.json:
        print(f"Klin ML 1.2 · Language {args.model} · Ask a network question or type /help. Use /exit to leave.",flush=True)
    for text in [args.question] if args.question is not None else sys.stdin:
        if text.strip()=="/exit":
            break
        if not text.strip() and args.question is None:
            continue
        try:
            result=session.turn(text)
            if args.geojson:
                print(json.dumps(workflows.geojson(session.engine.net,result),ensure_ascii=False))
            else:
                emit(result)
        except errors as exc:
            emit(dict(error=message(str(exc),text,args.lang)),True)
            if args.question is not None:
                return 2
    return 0


if __name__=="__main__":
    sys.exit(main())
