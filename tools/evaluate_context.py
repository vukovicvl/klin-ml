"""Report model accuracy separately from read-only GIS dispatch."""
from collections import Counter

import ask
import context_data
from evaluate_dialog import metrics
import language as lang


def compare():
    rows=context_data.dataset()
    print("Training",len(rows),"longer than 11 words",sum(len(r[3].split())>11 for r in rows))
    engine=ask.Questions(ask.EXAMPLE)
    for split in ("dialog-test","english-test",context_data.TEST):
        counts=Counter(r[1] for r in lang.corpus(split))
        models=["v8"] if split==context_data.TEST else ["v7","v8"]
        if (lang.ROOT/"models/language-v8-candidate.bin").is_file():
            models.append("v8-candidate")
        for model in models:
            s=metrics(engine,model,split,details=split==context_data.TEST)
            print(split,model,f"intent={s['correct']}/{s['total']}",
                  " ".join(f"{g}={s[g]}/{counts[g]}" for g in ("en","latn","cyrl","mixed")),
                  " ".join(f"{k}={s[k]}" for k in ("executed","declined","wrong","blocked","fallback")))


if __name__=="__main__":
    compare()
