"""Compare intent decisions and complete, single-turn GIS dispatch separately."""
from collections import Counter

import ask
import dialog_data
from dialog import Conversation
from language import ROOT, corpus, predict


def metrics(engine,model,split,workspace=ROOT,details=False):
    rows=corpus(split)
    raw=predict([row[3] for row in rows],workspace,model)
    score=Counter()
    if model.startswith(("v7","v8")):
        from assistant import Assistant
        session_type=Assistant
    else:
        session_type=Conversation
    for (expected,language,text,_),(guess,_) in zip(rows,raw,strict=True):
        score["total"]+=1
        if guess==expected:
            score["correct"]+=1
            score[language]+=1
        try:
            if model=="v5":
                result=ask.answer(engine,text,workspace=workspace)
            else:
                result=session_type(engine,model=model,workspace=workspace).turn(text)
            if result.get("classifier") in ("v6","v6+v7") and model.startswith(("v7","v8")):
                score["fallback"]+=1
            actual=result["intent"]
        except ValueError as error:
            if str(error) not in ask.HELP:
                raise
            actual=None
        if actual is None:
            outcome="blocked" if expected=="other" else "declined"
        else:
            outcome="executed" if actual==expected else "wrong"
        score[outcome]+=1
        score[language+"_"+outcome]+=1
        if details and outcome in ("wrong","declined"):
            print(outcome,expected,actual or "—",text)
    return score


def compare(english=False):
    engine=ask.Questions(ask.EXAMPLE)
    models=["v5","v6"]
    if (ROOT/"models/language-v6-candidate.bin").is_file():
        models.append("candidate")
    splits=("dev","test","dialog-test")
    if english:
        import english_data
        english_data.dataset()
        models=["v6","v7"]
        if (ROOT/"models/language-v7-candidate.bin").is_file():
            models.append("v7-candidate")
        splits=("dialog-test",english_data.TEST)
    else:
        dialog_data.dataset()
    for split in splits:
        for model in models:
            s=metrics(engine,model,split,details=model==("v7" if english else "v6") and split==splits[-1])
            print(split,model,f"intent={s['correct']}/{s['total']}",
                  " ".join(f"{k}={s[k]}" for k in
                           ("latn","cyrl","en","mixed","executed","declined","wrong","blocked","fallback")))


if __name__=="__main__":
    import sys
    compare("--english" in sys.argv)
