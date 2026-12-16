"""Input formats and geometry for the local Klin GIS adapter."""
import csv
import json
import math
import re
from pathlib import Path

SITES = ("center", "closure", "odf", "user")
JOINS = ("splice", "express", "patch", "split")
SECTIONS = "id cable start end fibers length_m"
LINKS = "site kind left first last right to_first to_last splitter"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def ident(value):
    check(isinstance(value, str) and re.fullmatch(r"[\w.\-]{1,96}", value),
          f"Neispravna oznaka {value!r}")
    return value


def integer(value):
    check(re.fullmatch(r"[0-9]{1,10}", str(value)), f"Očekivan ceo broj, dobijeno {value!r}")
    result = int(value)
    check(0 < result <= 2147483647, f"Broj van opsega {value}")
    return result


def csv_rows(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src, strict=True)
        check(sorted(reader.fieldnames or []) == sorted(fields.split()), f"Zaglavlje {path} mora imati {fields}")
        for row in reader:
            check(None not in row and None not in row.values(), f"{path} red {reader.line_num} ima pogrešan broj polja")
            yield {key: value.strip() for key, value in row.items()}


def point(pair):
    check(isinstance(pair, (list, tuple)) and len(pair) in (2, 3), "Očekivane su koordinate [lon, lat]")
    check(all(type(n) in (int, float) and math.isfinite(n) for n in pair), "Neispravna koordinata")
    x, y = pair[:2]
    check(-180 <= x <= 180 and -90 <= y <= 90, f"Koordinate van opsega {pair}")
    return [x, y]


def length(line):
    total = 0
    for a, b in zip(line, line[1:]):
        x, y, u, v = map(math.radians, [*a, *b])
        h = math.sin((v-y)/2)**2 + math.cos(y)*math.cos(v)*math.sin((u-x)/2)**2
        total += 12742000 * math.asin(math.sqrt(min(1, max(0, h))))
    return round(total)


def features(path):
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    check(isinstance(doc, dict) and doc.get("type") == "FeatureCollection" and
          isinstance(doc.get("features"), list), "Očekivan GeoJSON FeatureCollection")
    check("crs" not in doc, "Koristi GeoJSON WGS84 bez polja crs")
    for feature in doc["features"]:
        check(isinstance(feature, dict) and feature.get("type") == "Feature", "Očekivan GeoJSON Feature")
        prop, geo = feature["properties"], feature["geometry"]
        check(isinstance(prop, dict) and isinstance(geo, dict), "Nedostaje opis ili geometrija objekta")
        coords = geo["coordinates"]
        if geo["type"] == "Point":
            yield prop, point(coords)
        else:
            check(geo["type"] == "LineString" and isinstance(coords, list) and len(coords) >= 2,
                  "Dozvoljeni su Point i LineString sa bar dve tačke")
            yield prop, [point(p) for p in coords]


def load(source):
    source = Path(source)
    if source.is_dir():
        if (source/"nodes.csv").is_file() and not (source/"sites.csv").exists():
            # Explicit topology-only input. Never fabricate coordinates or estimate distances.
            points = [(r, []) for r in csv_rows(source/"nodes.csv","id kind")]
        else:
            points = [(r, point([float(r["lon"]), float(r["lat"])]))
                      for r in csv_rows(source/"sites.csv", "id kind lon lat")]
        lines = [(r, None) for r in csv_rows(source/"sections.csv", SECTIONS)]
        folder = source
    else:
        points, lines = [], []
        for row, coords in features(source):
            (lines if isinstance(coords[0], list) else points).append((row, coords))
        folder = source.parent
    nodes, sections = {}, {}
    for row, coords in points:
        key = ident(row["id"])
        check(key not in nodes and row["kind"] in SITES, f"Dupli čvor ili nepoznat tip {key}")
        nodes[key] = dict(id=key, kind=row["kind"], coords=coords)
    for row, coords in lines:
        key = ident(row["id"])
        check(key not in sections, f"Dupla deonica {key}")
        a, b = ident(row["start"]), ident(row["end"])
        start, end = nodes[a]["coords"], nodes[b]["coords"]
        measured = row.get("length_m") not in ("", None)
        line = coords or ([start, end] if start and end else [])
        if line:
            check(length([start, line[0]]) <= 2 and length([line[-1], end]) <= 2,
                  f"Krajevi geometrije {key} ne odgovaraju oznakama start i end")
        else:
            check(measured,"A topology-only source must provide length_m for every section.")
        meters = integer(row["length_m"] if measured else length(line))
        sections[key] = dict(id=key, cable=ident(row["cable"]), start=a, end=b, fibers=integer(row["fibers"]),
                             length_m=meters, coords=line, estimated=not measured)
    links = list(csv_rows(folder/"links.csv", LINKS))
    check(nodes and sections, "Prazna mreža")
    return nodes, sections, links


def geometry(geom_type, coords, **properties):
    check(coords,"A topology-only source has no geometry to export.")
    return dict(type="Feature", properties=properties, geometry=dict(type=geom_type, coordinates=coords))


def inventory(nodes, sections):
    items = [geometry("Point", n["coords"], id=n["id"], kind=n["kind"]) for n in nodes.values()]
    for s in sections.values():
        props = {k: s[k] for k in SECTIONS.split()}
        if s["estimated"]:
            del props["length_m"]
        items.append(geometry("LineString", s["coords"], **props))
    return dict(type="FeatureCollection", features=items)
