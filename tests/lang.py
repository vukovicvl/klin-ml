"""Round trips, held-out queries, reproducible training and failure cases."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os
import shutil
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import ask
import language as lang
from evaluate_language import queries

BUILD = Path(os.environ.get("KLIN_LANG_BIN",lang.ROOT/"build"))
MODEL = Path("models/language-v5.bin")


def reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"Expected rejection by {fn.__name__}")


def tokenizer():
    samples=["","Љиљана Бечеј čvor TRUNK-A vlakno 512 vlakno 513","ž š ć č đ dž lj nj",
             "абвгдђежзијклљмнњопрстћуфхцчџш","T1a#501 → Ј1\n\tA\x00Z 👷🏽","9"*4096]
    for text in samples:
        ids=lang.encode(text)
        assert lang.decode(ids)==text and all(0<=i<768 for i in ids)
    assert any(i>=256 for i in lang.encode("slobodna vlakna"))
    assert lang.encode("512")==[53,49,50]
    reject(lang.encode,"0"*4097)
    for invalid in ([-1],[768],[0]*4097):
        reject(lang.decode,invalid)
    reject(lang.predict,[])
    reject(lang.predict,["a "*12])
    reject(lang.predict,["a"*257])
    assert lang.canonical(lang.words("Њива Љиљана Ђак Џем"))=="njiva ljiljana djak dzem"


def questions():
    engine=ask.Questions(ask.EXAMPLE)
    def result(text):
        return ask.answer(engine,text)["result"]
    first="Koliko korisnika gubi servis prekidom kabla T1?"
    second="Колико корисника губи сервис прекидом кабла Т1?"
    assert result(first)==result(second)
    assert result(first)["customers"]==["Org-A","Org-B"]
    assert "погођених" in ask.answer(engine,second)["answer"]
    assert len(engine.execute("outage",[("trench","TR01")])["affected"])==4
    assert result("Pronađi slobodna vlakna između CA i CB")["free_paths"]==290
    capacity=result("How many free fibers are on B1b?")["sections"]["B1b"]
    assert capacity["free"]==2 and capacity["ranges"]["free"]==["9","11"]
    assert capacity["reserved"]==1 and capacity["used"]==9
    backups=result("Find an alternative fiber route between CA and CB")
    assert backups["TRUNK-A"]["backup"]["length_m"]==9600
    assert result("Koje putanje povezuju centrale CA i CB?")["paths"]==900
    closure=result("Koji kablovi ulaze u spojnicu J1?")
    assert set(closure["cables"])=={"T1a","T1b","F1","F2"}
    assert "B1a#1–12 ↔ B1b#12–1" in ask.answer(engine,"Покажи све спојеве у чвору Ј6")["answer"]
    route,=result("Prati vlakno 501 iz CA preko T1a")
    assert (route["destination"],route["length_m"])==("CB",6900)
    assert route["hops"][-1]["fiber"]==501
    info=result("Izračunaj optical budget za ovu GPON trasu PON-1")
    assert info["counts"]=={"split":1,"patch":1}
    assert (info["loss_db"],info["rx_dbm"],info["margin_db"])==(7.3975,-4.3975,17.6025)
    budget="What is the optical budget for PON-1?"
    assert result(budget)==info
    assert "dBm" in ask.answer(engine,budget,"cyrl")["answer"]
    assert engine.parse("na deonici D1")[1]==[("section","D1")]
    assert engine.parse("на каблу D1")[1]==[("cable","D1")]
    for text in ("D1","Kvar kabla T1a","Obriši kabl T1","Izračunaj optički budžet",
                 "Koliko slobodnih vlakana ima na X999?","Prati vlakno 0 iz CA preko T1a",
                 "Prati vlakno 577 iz CA preko T1a","Prati vlakno -1 iz CA preko T1a",
                 "Prati vlakno 1.5 iz CA preko T1a","Koliko ima slobodnih vlakana?",
                 "Free fibers on B1b? What about B1a?","Show free fibers on B1b | cat"):
        reject(ask.answer,engine,text)
    with TemporaryDirectory() as tmp:
        source=Path(tmp)/"resilience"
        shutil.copytree(ask.EXAMPLE,source)
        (source/"optics.csv").unlink()
        reject(ask.answer,ask.Questions(source),budget)
    for split,minimum,blocked in (("dev",50,8),("test",25,4)):
        scores=queries(engine,split,verbose=False)
        assert scores["correct"]>=minimum and not scores["wrong"] and scores["blocked"]==blocked,scores
        print(split,dict(scores))


def training():
    lang.validate_splits()
    rows=lang.corpus("train")
    assert Counter(r[1] for r in rows)==dict(latn=72,cyrl=72,en=72,mixed=24)
    assert Counter(r[0] for r in rows)==dict.fromkeys(lang.INTENTS,30)
    original=(lang.ROOT/MODEL).read_bytes()
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        lang.train(folder)
        file=folder/MODEL
        actual=file.read_bytes()
        assert len(actual)==72795 and actual==original,"Check seed, training data and model version"
        correct,total=lang.evaluate(folder)
        assert correct>=25 and total==32
        for broken in (actual[:-1],actual+b"X",b"X"+actual[1:],actual[:123]+bytes([actual[123]^1])+actual[124:]):
            file.write_bytes(broken)
            reject(lang.encode,"T1",folder)
        reject(lang.native,"train_language",b"invalid",folder)
        assert file.read_bytes()==broken
    assert (lang.ROOT/MODEL).read_bytes()==original


if __name__=="__main__":
    tokenizer()
    with patch.dict(os.environ,KLIN_LANG_BIN=str(BUILD/"debug")):
        tokenizer()
    questions()
    training()
    print("PASS languages, GIS responses, isolated training and invalid bundles")
