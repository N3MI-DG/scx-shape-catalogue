#!/usr/bin/env python3
"""Add designs to the catalogue.

  add_designs.py TABLE.csv [--hold DECISIONS.md] [--explain review/data.js]

TABLE.csv has one row per design: case, title, how_to_build, surfaces, side, material_angle, edge, feature,
instruction, size_level, result, message, file (the .sc, relative to the table). Designs marked "hold" in
DECISIONS.md (the review page's export) go to the folder retired instead: kept, but not in the catalogue, so they
are never tested or shown. A design already in the catalogue is updated in place.

Files are copied with every feature switched on and without their saved results into designs/001, 002, ... with 500 in each. The folders mean
nothing: data/designs.json says what a design is.
"""
import argparse, csv, json, re, sys
from pathlib import Path
from catalogue import *

RETIRED = ROOT / "retired"
BASE = re.compile(r"^(First|Second|Third|Block|Then\d*)$")
HELPERS = {"sketch", "move", "remove", "surface_offset"}
# feature type in the file -> the tag on the page
FEATURE = {
    "fillet": "Fillet", "chamfer": "Chamfer", "shell": "Shell", "offset_face": "Offset face", "draft": "Draft",
    "parting_draft": "Draft", "thread": "Thread", "mirror": "Mirror", "split": "Split body", "pattern": "Pattern",
    "hole": "Hole", "combine": "Boolean", "scale": "Scale", "emboss": "Emboss", "pipe": "Pipe", "transform_face": "Move face",
    "split_face": "Split face", "dome": "Dome", "solid_sweep": "Solid sweep", "replace_face": "Replace face",
    "vertex_chamfer": "Vertex chamfer", "loft": "Loft", "rib": "Rib", "thicken": "Thicken", "lip": "Lip", "boss": "Screw boss",
    "delete_face": "Delete face", "extrude": "Boolean", "revolve": "Boolean", "cylinder": "Boolean", "sphere": "Boolean", "box": "Boolean",
}
SURFACE = {
    "plane": "Flat", "cylinder": "Cylinder", "cone": "Cone", "sphere": "Ball", "torus": "Ring", "elliptic cylinder": "Elliptic",
    "drafted ellipse": "Elliptic", "revolved freeform": "Turned freeform", "spline extrusion": "Extruded spline",
    "swept surface": "Swept", "lofted surface": "Lofted", "helical coil": "Helical",
}
SIZE = {"near limit": "Near the size limit", "large": "Large blend"}


def tested(doc):
    """The features under test: what comes after the base shapes, without the sketches and copies they use."""
    f = doc["features"]
    last = max(i for i, x in enumerate(f) if BASE.match(x["name"]))
    found = [x["id"] for x in f[last + 1:] if x["type"] not in HELPERS and x["name"] != "Tool"]
    return found or [f[-1]["id"]]


def tags(row, doc, ids):
    kinds = {x["id"]: x for x in doc["features"]}
    features = []
    for i in ids:
        x = kinds[i]
        tag = "Hole" if x["name"] == "EdgeHole" else FEATURE.get(x["type"], x["type"].replace("_", " ").capitalize())
        if tag not in features:
            features.append(tag)
    pairs = [p.strip() for p in row["surfaces"].split(";") if p.strip()]
    shapes = []
    for s in (s.strip() for p in pairs for s in p.split("×")):
        if SURFACE.get(s, s) not in shapes:
            shapes.append(SURFACE.get(s, s))
    tests = [row["feature"][0].upper() + row["feature"][1:]]
    if pairs:
        tests.append({"inside": "Inside edge", "outside": "Outside edge"}[row["side"]])
        tests.append({"closed loop": "Closed loop", "has ends": "Edge with ends"}[row["edge"]])
    if row["size_level"] in SIZE:
        tests.append(SIZE[row["size_level"]])
    return features, shapes, tests, pairs


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("table", type=Path)
    a.add_argument("--hold", type=Path, action="append", default=[])
    a.add_argument("--explain", type=Path, help="data.js of a review page: its plain explanation of each failure")
    a = a.parse_args()
    hold = {i for f in a.hold for i, word in re.findall(r"^### (C\d+): (\w+)", f.read_text(encoding="utf-8"), re.M) if word == "hold"}
    why = {}
    if a.explain:
        text = a.explain.read_text(encoding="utf-8")
        for c in json.loads(text[text.index("window.CASES=") + 13:].strip().rstrip(";")):
            why[c["id"]] = {"error": c["err"], "text": c["why"]}
    have = designs()
    count = {}
    for d in have.values():
        k = d["file"].split("/")[1]
        count[k] = count.get(k, 0) + 1
    new = held = 0
    for row in csv.DictReader(a.table.open(encoding="utf-8", newline="")):
        i = row["case"]
        if i in hold:
            held += 1
            if i in have:
                print(f"{i} is on hold, but already in the catalogue: left there")
                continue
        source = a.table.parent / row["file"]
        doc = document(source)
        for x in doc["features"]:  # some were saved switched off because they never finish: every feature is tested
            x["suppressed"] = False
        if i in hold:
            RETIRED.mkdir(exist_ok=True)
            write_design(RETIRED / source.name, doc)
            continue
        ids = tested(doc)
        features, shapes, tests, pairs = tags(row, doc, ids)
        if i in have:
            file = have[i]["file"]
        else:
            k = next((k for k in sorted(count) if count[k] < PER_FOLDER), f"{len(count) + 1:03}")
            count[k] = count.get(k, 0) + 1
            file = f"designs/{k}/{source.name}"
            new += 1
        (ROOT / file).parent.mkdir(parents=True, exist_ok=True)
        write_design(ROOT / file, doc)
        (RETIRED / source.name).unlink(missing_ok=True)  # it was on hold before
        d = dict(title=row["title"], file=file, build=row["how_to_build"], test=row["instruction"], features=features, shapes=shapes,
                 tests=tests, pairs=pairs, angle=row["material_angle"], steps=ids)
        if "delete the fillet" in row["feature"]:
            d["undo"] = True  # taking the fillet away again must give back the shape before it
        if i in why:
            d["why"] = why[i]
        elif "why" in have.get(i, {}):
            d["why"] = have[i]["why"]
        have[i] = d
    write(DATA / "designs.json", {"designs": have})
    print(f"{new} added, {held} on hold, {len(have)} in the catalogue; folders: " + ", ".join(f"{k} {n}" for k, n in sorted(count.items())))


if __name__ == "__main__":
    main()
