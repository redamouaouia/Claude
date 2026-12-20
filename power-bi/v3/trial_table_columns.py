"""V57: order and names of the columns of the statistics tables of the Trial synthesis pages (UAT feedback of lot 2,
request 3: "Change Column Heading Names" and "Change order of columns to that shown below", the client's mock-up).

- Summary Statistics, Trend Analyses and Histogram / Sigma Diagram: the columns of the statistics matrix follow the
  order of the mock-up: KPC, M, Nominal, LSL, USL, MIN, MAX, Mean, StDev, X-3σ, X+3σ, Cp, Cpk, OK count, Key field,
  Method. Target value becomes Nominal, IT min LSL, IT max USL, MinDist MIN and MaxDist MAX, the names of QDA.
- Selected KPC and Distinct parts, which the mock-up leaves out, are removed from the three matrices, with their
  widths and formats. Their measures stay in the model.
- The subtitle of the Summary Statistics matrix follows: MIN / MAX in red outside the tolerance. Its note on "–"
  goes with Distinct parts, the only column that showed it.
- The limit lines of the Trend Analyses and Histogram charts, above the matrices, are named LSL and USL as well.

The model does not change: the input is the user's .pbix (pbix_model.py rebuilds its model, checked by TOM) or the
V56 template (.pbit, its model as is).

Usage (python of the venv that has pbixray and Pillow, the .NET 8 SDK for tools/tmdl2json with a .pbix):
    python3 -I trial_table_columns.py <V56 .pbix or .pbit> <output .pbit>
"""
import json
import pathlib
import sys
import tempfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pbit_package as pkg  # noqa: E402
import trial_overview_layout as v56  # noqa: E402  (helper: model_schema)

T = "Quality Tracker"
PAGES = ("Summary Statistics", "Trend Analyses", "Histogram / Sigma Diagram")
OLD = [("Summary KPC", "KPC"), ("Summary IT Min", "IT min"), ("Summary IT Max", "IT max"), ("Summary Min", "MinDist"),
       ("Summary Max", "MaxDist"), ("Summary Mean", "Mean"), ("Summary StDev", "StDev"),
       ("Summary Minus 3 Sigma", "X-3σ"), ("Summary Plus 3 Sigma", "X+3σ"), ("Summary Cp", "Cp"),
       ("Summary Cpk", "Cpk"), ("Summary OK Count", "OK count"), ("Summary M", "M"),
       ("Summary KPC Code", "Selected KPC"), ("Summary Target Value", "Target value"),
       ("Summary Distinct Parts", "Distinct parts"), ("Summary Key Field", "Key field"), ("Summary Method", "Method")]
NEW = [("Summary KPC", "KPC"), ("Summary M", "M"), ("Summary Target Value", "Nominal"), ("Summary IT Min", "LSL"),
       ("Summary IT Max", "USL"), ("Summary Min", "MIN"), ("Summary Max", "MAX"), ("Summary Mean", "Mean"),
       ("Summary StDev", "StDev"), ("Summary Minus 3 Sigma", "X-3σ"), ("Summary Plus 3 Sigma", "X+3σ"),
       ("Summary Cp", "Cp"), ("Summary Cpk", "Cpk"), ("Summary OK Count", "OK count"),
       ("Summary Key Field", "Key field"), ("Summary Method", "Method")]
REMOVED = sorted({m for m, _ in OLD} - {m for m, _ in NEW})
SUBTITLE = "One row per characteristic, trial values · Cpk: blue ≥ 1.67, amber 1.33–1.66, red < 1.33 · {}"
OLD_SUBTITLE = SUBTITLE.format("MinDist / MaxDist in red outside the tolerance · – : not in the data product yet")
NEW_SUBTITLE = SUBTITLE.format("MIN / MAX in red outside the tolerance")
LIMITS = {"IT min": "LSL", "IT max": "USL"}  # limit lines of the charts above the matrices
CHARTS = {"Trend Analyses": ("lineChart", "TS Trend IT Min"),  # chart above the matrix: (type, a field it shows)
          "Histogram / Sigma Diagram": ("lineClusteredColumnComboChart", "TS Gauss Curve")}


def literal(text):
    return {"expr": {"Literal": {"Value": "'" + text.replace("'", "''") + "'"}}}


def page_ids(defs):
    pages = {defs[f"pages/{p}/page.json"]["displayName"]: p for p in defs["pages/pages.json"]["pageOrder"]}
    missing = [name for name in PAGES if name not in pages]
    if missing:
        sys.exit(f"pages not found: {missing}")
    return {name: pages[name] for name in PAGES}


def find(defs, page, kind, field):
    """(key, doc) of the only visual of the page of this type that uses this field."""
    found = [(k, d) for k, d in defs.items() if k.startswith(f"pages/{page}/visuals/") and k.endswith("/visual.json")
             and d.get("visual", {}).get("visualType") == kind
             and f'"Property": "{field}"' in json.dumps(d.get("visual", {}).get("query", {}))]
    if len(found) != 1:
        sys.exit(f"page {page}: {len(found)} visuals {kind} with {field}, one expected")
    return found[0]


def change_matrix(name, doc):
    projections = doc["visual"]["query"]["queryState"]["Values"]["projections"]
    current = [(p["field"]["Measure"]["Property"], p.get("displayName")) for p in projections]
    if current == NEW:
        sys.exit(f"{name}: V57 is already applied")
    if current != OLD:
        sys.exit(f"{name}: columns {current}, not those of V56")
    by_measure = {p["field"]["Measure"]["Property"]: p for p in projections}
    projections[:] = [by_measure[m] for m, _ in NEW]
    for measure, label in NEW:
        by_measure[measure]["displayName"] = label
        by_measure[measure]["nativeQueryRef"] = label
    gone = {f"{T}.{m}" for m in REMOVED}
    objects = doc["visual"]["objects"]
    dropped = 0
    for key in list(objects):
        kept = [o for o in objects[key] if o.get("selector", {}).get("metadata") not in gone]
        dropped += len(objects[key]) - len(kept)
        objects[key] = kept
    left = [m for m in REMOVED if f'"{m}"' in json.dumps(doc) or f'"{T}.{m}"' in json.dumps(doc)]
    if left:
        sys.exit(f"{name}: the removed columns {left} are still referred to")
    print(f"{name}: {len(NEW)} columns in the order of the mock-up, {len(REMOVED)} removed "
          f"({dropped} formats and widths)")


def change_subtitle(doc):
    text = doc["visual"]["visualContainerObjects"]["subTitle"][0]["properties"]["text"]
    if text != literal(OLD_SUBTITLE):
        sys.exit(f"subtitle of the Summary Statistics matrix: {text}, not the one of V56")
    doc["visual"]["visualContainerObjects"]["subTitle"][0]["properties"]["text"] = literal(NEW_SUBTITLE)
    print("Summary Statistics: subtitle with MIN / MAX")


def rename_limits(name, doc):
    """Limit lines named IT min / IT max: series of the trend chart, reference lines of the Gaussian chart."""
    renamed = 0
    for state in doc["visual"]["query"]["queryState"].values():
        for p in state["projections"]:
            if p.get("displayName") in LIMITS:
                p["displayName"] = p["nativeQueryRef"] = LIMITS[p["displayName"]]
                renamed += 1
    for line in doc["visual"].get("objects", {}).get("xAxisReferenceLine", []):
        label = line["properties"].get("displayName")
        old = {literal(k)["expr"]["Literal"]["Value"]: v for k, v in LIMITS.items()}
        value = label and label["expr"]["Literal"]["Value"]
        if value in old:
            line["properties"]["displayName"] = literal(old[value])
            renamed += 1
    if renamed != len(LIMITS):
        sys.exit(f"{name}: {renamed} limit lines named {sorted(LIMITS)}, {len(LIMITS)} expected")
    print(f"{name}: limit lines named {' and '.join(LIMITS.values())}")


def change_report(defs):
    pages = page_ids(defs)
    changed = []
    for name, page in pages.items():
        _, doc = find(defs, page, "pivotTable", "Summary KPC")
        change_matrix(name, doc)
        if name == "Summary Statistics":
            change_subtitle(doc)
        changed.append(doc["name"])
        if name in CHARTS:
            _, chart = find(defs, page, *CHARTS[name])
            rename_limits(name, chart)
            changed.append(chart["name"])
    marked = [k for k, d in defs.items() if k.startswith("bookmarks/") and any(n in json.dumps(d) for n in changed)]
    if marked:
        sys.exit(f"bookmarks {marked} hold a changed visual: applying them could bring back the former columns")


def main(src, dst):
    with zipfile.ZipFile(src) as zin, tempfile.TemporaryDirectory() as tmp:
        schema_path, schema = v56.model_schema(zin, src, tmp)
        defs = pkg.definitions(zin)
        change_report(defs)
        pkg.check_fields(defs, schema)
        diagram = json.loads(zin.read("DiagramLayout").decode("utf-16-le").lstrip("\ufeff"))
        pkg.write_template(zin, defs, {}, (), dst, schema_path, diagram)
    print(f"written: {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
