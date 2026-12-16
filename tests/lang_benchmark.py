"""Measure standalone native processes. Training runs in a temporary directory."""
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import language
import dialog_data

BUILD=Path(os.environ.get("KLIN_LANG_BIN",language.ROOT/"build")).resolve()


def measure(tmp,binary,data):
    start=time.perf_counter()
    process=subprocess.run(["/usr/bin/time","-f","%M",BUILD/binary],cwd=tmp,input=data,capture_output=True)
    seconds=time.perf_counter()-start
    if process.returncode:
        raise RuntimeError(process.stderr.decode())
    return seconds,int(process.stderr.strip()),process.stdout


def main(tmp,dialog=False,english=False):
    (tmp/"models").mkdir()
    if english:
        import english_data
        payload=english_data.payload(*english_data.dataset())
        binary,filename,command,split="train_dialog","language-v7.bin",b"V","dialog-test"
    elif dialog:
        shutil.copy(language.ROOT/"models/language-v5.bin",tmp/"models")
        payload=dialog_data.payload(*dialog_data.dataset())
        binary,filename,command,split="train_dialog","language-v6.bin",b"Q","dialog-test"
    else:
        payload=language.training_input(language.corpus("train"))
        binary,filename,command,split="train_language","language-v5.bin",b"P","test"
    sec,rss,_=measure(tmp,binary,payload)
    model=tmp/"models"/filename
    print(f"train seconds={sec:.3f} peak_RSS_KiB={rss} bytes={model.stat().st_size}")
    inference(tmp,command,split,256)


def inference(tmp,command,split,size):
    rows=language.corpus(split)
    questions=[row[3] for row in rows]*(size//len(rows))
    data=command+"\n".join(questions).encode()
    assert len(data)<=16385
    runs=[measure(tmp,"language_cli",data) for _ in range(5)]
    assert all(len(out.splitlines())==len(questions) for _,_,out in runs)
    median=statistics.median(sec for sec,_,_ in runs)
    print(f"native {split} batch={len(questions)} runs={len(runs)} median_ms={1000*median:.2f} "
          f"queries_per_second={len(questions)/median:.1f} peak_RSS_KiB={max(rss for _,rss,_ in runs)}")


def reproduce(tmp):
    import context_data
    (tmp/"models").mkdir()
    payload=context_data.payload(context_data.dataset())
    sec,rss,result=measure(tmp,"train_context",payload)
    model=Path("models/language-v8.bin")
    if (tmp/model).read_bytes()!=(language.ROOT/model).read_bytes():
        raise RuntimeError("The trained checkpoint differs from the standard model.")
    print(result.decode(),end="")
    print(f"PASS identical checkpoint, train seconds={sec:.3f} peak_RSS_KiB={rss}")


if __name__=="__main__":
    if "--context" in sys.argv:
        for version,command in (("v7",b"V"),("v8",b"8")):
            model=language.ROOT/"models"/f"language-{version}.bin"
            print(version,"bytes",model.stat().st_size)
            inference(language.ROOT,command,"dialog-test",256)
        inference(language.ROOT,b"8","context-test",160)
    else:
        with tempfile.TemporaryDirectory() as directory:
            if "--reproduce" in sys.argv:
                reproduce(Path(directory))
            else:
                main(Path(directory),"--dialog" in sys.argv,"--english" in sys.argv)
