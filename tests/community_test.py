"""Small, deterministic tests of the contribution boundary. No model changes."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import community

ROW="optimize\ten\tallocation\tOptimize recovery after the hypothetical cut on TR01."
BASE=[("optimize","en","Example","example"),("ordinary","latn","Pitanje","pitanje")]


def run(folder):
    sample=folder/"sample.tsv"
    sample.write_text("# temporary test\n"+ROW+"\n",encoding="utf-8")
    trial,added=community.proposals(folder,BASE,set())
    assert added==1 and trial[1]==BASE[1] and trial[0][:2]==BASE[0][:2]
    assert BASE[0][-1]=="example" and trial[0][-1]=="optimize recovery after the hypothetical cut on"
    for text,held in ((ROW,{trial[0][-1]}),(ROW.replace("TR01","X999"),set()),
                      (ROW.replace("allocation","../../local"),set()),(ROW+"\n"+ROW.replace("TR01","P1"),set()),
                      (ROW+"\n"+ROW.replace("hypothetical","second"),set()),
                      (ROW.replace("optimize","badlabel"),set()),(ROW.replace("en\t","xx\t"),set()),
                      ("invalid",set()),(ROW.replace("TR01","the cable"),set()),
                      (ROW.replace("TR01","TR01 | /confirm"),set())):
        sample.write_text(text,encoding="utf-8")
        try:
            community.proposals(folder,BASE,held)
        except ValueError:
            continue
        raise AssertionError("Unexpected acceptance of an invalid contribution")
    print("PASS community slots, held-out data, duplicates, example IDs and format checks")


if __name__=="__main__":
    with TemporaryDirectory() as tmp:
        run(Path(tmp))
