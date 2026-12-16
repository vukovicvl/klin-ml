"""Compare the native router and the guarded English-first assistant."""
from collections import Counter

import ask
from assistant import Assistant
import language as lang
import plan_data
import recovery_data
import workflow_data


def evaluate(workspace=lang.ROOT,details=False,*,data=workflow_data):
    rows=data.test_rows()
    development_size=len(rows) if data is not recovery_data else len(rows)-len(data.extra_rows())
    predicted=data.predict([row[-1] for row in rows],workspace)
    engines={}
    summary=Counter()
    for index,((expected,group,src,text,_),(choice,score)) in enumerate(zip(rows,predicted,strict=True)):
        summary["total"]+=1
        if choice==expected:
            summary["correct"]+=1
            summary[group]+=1
        if src not in engines:
            engines[src]=ask.Questions(lang.ROOT/"examples"/src)
        chat=Assistant(engines[src],workspace=workspace)
        try:
            result=chat.turn(text)
            intent=result["intent"]
            ordinary=intent in lang.INTENTS or (data in (plan_data,recovery_data) and intent in workflow_data.LABELS)
            actual=data.LABELS[0] if ordinary else intent
        except ValueError as exc:
            if str(exc) not in (*ask.HELP,"workflow","scenario","optimize"):
                raise
            actual=None
        status="declined" if actual is None else "routed" if expected==actual else "wrong"
        summary[status]+=1
        summary[expected+"_"+status]+=1
        if data is recovery_data:
            subset="development" if index<development_size else "extra"
            summary[subset+"_"+status]+=1
            summary[subset+"_correct"]+=int(choice==expected)
        if details and status!="routed":
            print(status,expected,choice,round(score,3),text)
    return summary


def report(data,name):
    data.dataset()
    counts=evaluate(details=True,data=data)
    print(name,"prediction",counts["correct"],"/",counts["total"])
    print("routed",counts["routed"],"declined",counts["declined"],"wrong",counts["wrong"])
    if data is recovery_data:
        for name in ("development","extra"):
            print(name,*[f"{k}={counts[name+'_'+k]}" for k in ("correct","routed","declined","wrong")])
    for label in data.LABELS:
        print(label,*[f"{k}={counts[label+'_'+k]}" for k in ("routed","declined","wrong")])


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--plans",action="store_true")
    mode.add_argument("--recovery",action="store_true")
    args=parser.parse_args()
    if args.recovery:
        report(recovery_data,"recovery")
    elif args.plans:
        report(plan_data,"plan")
    else:
        report(workflow_data,"workflow")
