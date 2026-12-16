"""Build the offline explorer for the synthetic transport example."""
import json
from pathlib import Path
import sys

from gis import Network, ROOT


def main():
    net = Network(ROOT/"examples"/"transport")
    paths = net.paths((4,))
    routes = {}
    for path in paths:
        steps = [[h["section"],h["fiber"],h["end"]] for h in path["hops"]]
        key = path["source"]+"/"+steps[0][0]+"/"+str(steps[0][1])
        routes.setdefault(key, []).append([path["status"],path["length_m"],steps])
    data = dict(nodes=net.nodes, segments=net.segments, routes=routes, warnings=net.review("J1")["warnings"])
    template = Path(__file__).with_name("explorer.html").read_text(encoding="utf-8")
    dest = Path(sys.argv[1])
    dest.parent.mkdir(exist_ok=True, parents=True)
    payload = json.dumps(data, ensure_ascii=False, separators=(",",":")).replace("<","\\u003c")
    dest.write_text(template.replace("__TRANSPORT_DATA__",payload),encoding="utf-8")
    print(f"{dest}  {len(routes)} početnih vlakana, {len(paths)} putanja")


if __name__ == "__main__":
    main()
