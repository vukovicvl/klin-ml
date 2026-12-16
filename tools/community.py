"""Validate synthetic contributions and train an isolated recovery candidate."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import ask
import context_data
import evaluate_workflows
import language as lang
from language import check
import recovery_data as recovery
import workflow_data

SOURCES=("allocation","resilience","trunk-plans")
DIRECTORY=lang.ROOT/"community"


def proposals(folder,base,excluded):
    # Match fixed trainer slots to preserve class and language quotas exactly.
    slots=defaultdict(list)
    for i,(label,group,_,_) in enumerate(base):
        slots[label,group].append(i)
    result=base.copy()
    used=set(excluded)
    used.update(row[-1] for row in base)
    engines={}
    added=0
    for file in sorted(folder.glob("*.tsv")):
        check(file.is_file() and not file.is_symlink(),"Expected a regular community TSV file.")
        for line_number,line in enumerate(file.read_text(encoding="utf-8").splitlines(),1):
            if not line.strip() or line.startswith("#"):
                continue
            location=f"{file.name} line {line_number}"
            try:
                fields=line.split("\t")
                check(len(fields)==4,"Expected label, language, source and question separated by tabs.")
                label,group,source,text=fields
                check(label in recovery.LABELS and group in workflow_data.GROUPS,"Unknown label or language.")
                check(source in SOURCES,"Use an included synthetic network.")
                if source not in engines:
                    engines[source]=ask.Questions(lang.ROOT/"examples"/source)
                phrase,entities=engines[source].parse(text)
                check(entities and 1<=len(phrase.split())<=23 and len(phrase.encode())<=256,
                      "Use a short question with a known example identifier.")
                check(phrase not in used,"Duplicate normalized question or overlap with an existing split.")
                check(slots[label,group],"Too many examples for this class and language in the fixed corpus.")
                result[slots[label,group].pop()]=(label,group,text,phrase)
                used.add(phrase)
                added+=1
            except ValueError as exc:
                raise ValueError(f"{location} · {exc}") from exc
    return result,added


def dataset():
    base=recovery.dataset()
    earlier=context_data.dataset()+workflow_data.dataset()+workflow_data.test_rows()+recovery.test_rows()
    excluded=context_data.held_out()|{row[-1] for row in earlier}
    return proposals(DIRECTORY,base,excluded)


def metrics(workspace):
    values=evaluate_workflows.evaluate(workspace,data=recovery)
    return {key:values[key] for key in ("total","correct","routed","declined","wrong","optimize_routed")}


def experiment(rows,count):
    payload=recovery.payload(rows)
    output=lang.ROOT/"build"/"community"
    output.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output) as directory:
        work=Path(directory)
        (work/"models").mkdir()
        for name in ("language-v5","language-v6","language-v7","language-v8","reply-v7",
                     "graph-v9","workflows-v10","plans-v11"):
            shutil.copyfile(lang.ROOT/"models"/(name+".bin"),work/"models"/(name+".bin"))
        print(lang.native("workflow",payload,work).decode(),end="")
        model=(work/recovery.MODEL).read_bytes()
        stats=dict(proposals=count,training_sha256=hashlib.sha256(payload).hexdigest(),
                   candidate_sha256=hashlib.sha256(model).hexdigest(),
                   baseline=metrics(lang.ROOT),candidate=metrics(work))
    report=json.dumps(stats,indent=2,sort_keys=True)+"\n"
    (output/"recovery-v12-candidate.bin").write_bytes(model)
    (output/"comparison.json").write_text(report,encoding="utf-8")
    print(report,end="")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train",action="store_true")
    try:
        args=parser.parse_args()
        rows,count=dataset()
        print(f"Validated {count} community examples in {len(rows)} training rows.",flush=True)
        if args.train:
            check(count,"Add a synthetic training question to community/*.tsv first.")
            experiment(rows,count)
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
