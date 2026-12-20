"""V54: the Cpk detail table of Capability lists the highest Cpk, best first, when Pass alone is chosen in the Status
filter; by default (no status, Fail, or both) it keeps the lowest Cpk, worst first.

A Power BI table keeps the sort it was saved with: a slicer cannot change its direction. The table is therefore
sorted on a measure whose order follows the Status filter, shown as a rank column "#":
- [Cpk Detail Rank], the key of its Top 100 filter, is minus the Cpk (the lowest first), or the Cpk when Pass alone
  is chosen (the highest first);
- [Cpk Detail Order] ("#", first column, the sort of the table) is 1 for the row with the highest key among the
  rows of the table, then 2, 3... : 1 is the worst Cpk by default, the best one with Pass alone;
- [Cpk Detail Subtitle] gives the subtitle: "The 100 lowest Cpk..., worst first" or "The 100 highest Cpk...,
  best first".
The column "#" takes its width from Plant and Goal: the table keeps its total width.

Built from the user's .pbix (pbix_model.py rebuilds its model).

Usage (python of the venv that has pbixray, the .NET 8 SDK for tools/tmdl2json):
    python3 -I cpk_detail_sort.py <user .pbix> <output .pbit>
"""
import copy
import json
import pathlib
import sys
import tempfile
import uuid
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cpk_goal_from_method as v52  # noqa: E402  (helpers: unknown_references, tom_schema)
import pbit_package as pkg  # noqa: E402
import pbix_model  # noqa: E402

T = "Quality Tracker"
RANK, BEST, ORDER, SUBTITLE = "Cpk Detail Rank", "Cpk Detail Best First", "Cpk Detail Order", "Cpk Detail Subtitle"
ROWS = ("'Quality Tracker'[Plant], 'Quality Tracker'[Characteristic], 'Quality Tracker'[Part], "
        "'Quality Tracker'[Process Name]")  # the columns of the detail table: one row per plant, characteristic...
TAIL = " · select a part or a test to see its characteristics"
OLD_SUBTITLE = "The 100 lowest Cpk of the current filters" + TAIL
RANK_EXPR = (
    "VAR c = [Cpk Value]\n"
    "VAR s = IF(c >= [Cpk Threshold], \"Pass\", \"Fail\")\n"
    "RETURN\n"
    "\tIF(\n"
    "\t\tNOT ISBLANK(c) && (NOT ISFILTERED('Cpk Status'[Status]) || s IN VALUES('Cpk Status'[Status])),\n"
    "\t\tIF([Cpk Detail Best First], c, -c)\n"
    "\t)")
OLD_RANK_EXPR = RANK_EXPR.replace("IF([Cpk Detail Best First], c, -c)", "-c")
NEW_MEASURES = [  # inserted after Cpk Detail Rank, in this order
    {"name": BEST,
     "expression": "SELECTEDVALUE('Cpk Status'[Status]) = \"Pass\"",
     "description": "TRUE when Pass alone is chosen in the Status filter: the detail table of Capability then lists "
                    "the highest Cpk, best first."},
    {"name": ORDER,
     "expression": (
         "VAR r = [Cpk Detail Rank]\n"
         "VAR _rows =\n"
         "\tFILTER(\n"
         "\t\tADDCOLUMNS(\n"
         f"\t\t\tALLSELECTED({ROWS}),\n"
         "\t\t\t\"@r\", [Cpk Detail Rank]\n"
         "\t\t),\n"
         "\t\tNOT ISBLANK([@r])\n"
         "\t)\n"
         "RETURN\n"
         "\tIF(NOT ISBLANK(r), COUNTROWS(FILTER(_rows, [@r] > r)) + 1)"),
     "formatString": "0",
     "description": "Column # of the detail table, which is sorted on it: rank of the row among the rows of the "
                    "table (plant, characteristic, part, test), 1 for the lowest Cpk, or for the highest when Pass "
                    "alone is chosen."},
    {"name": SUBTITLE,
     "expression": (
         "IF(\n"
         "\t[Cpk Detail Best First],\n"
         f"\t\"The 100 highest Cpk of the current filters, best first{TAIL}\",\n"
         f"\t\"The 100 lowest Cpk of the current filters, worst first{TAIL}\"\n"
         ")"),
     "description": "Subtitle of the detail table of Capability: which 100 Cpk it lists, in which order."},
]
RANK_DESCRIPTION = ("Key of the Top 100 of the detail table, for the characteristics of the chosen status: minus "
                    "the Cpk (the lowest first), or the Cpk when Pass alone is chosen (the highest first).")
HASH_WIDTH = 36  # px of the column #, taken from Plant and Goal
WIDTHS = {f"{T}.Plant": (60, 48), f"{T}.Cpk Threshold": (80, 56)}  # metadata: (current, new) width
GREY = "'#7A889C'"  # the colour of the column headers


def text(e):
    return "\n".join(e) if isinstance(e, list) else e


def change_model(db):
    model = db["model"]
    qt = next(t for t in model["tables"] if t["name"] == T)
    measures = {m["name"]: m for m in qt["measures"]}
    if ORDER in measures:
        sys.exit(f"this file already has [{ORDER}]: V54 is already applied")
    rank = measures.get(RANK)
    if rank is None or text(rank["expression"]).strip() != OLD_RANK_EXPR:
        sys.exit(f"[{RANK}] is not the one of V53: {text(rank['expression']) if rank else 'missing'}")
    taken = {m["name"] for t in model["tables"] for m in t.get("measures", [])} | {
        c["name"] for t in model["tables"] for c in t.get("columns", [])}
    if taken & {m["name"] for m in NEW_MEASURES}:
        sys.exit(f"names already used: {sorted(taken & {m['name'] for m in NEW_MEASURES})}")
    unknown = v52.unknown_references(model)
    rank["expression"] = RANK_EXPR
    rank["description"] = RANK_DESCRIPTION
    at = qt["measures"].index(rank) + 1
    qt["measures"][at:at] = [dict(m, lineageTag=str(uuid.uuid4()), displayFolder=rank.get("displayFolder"))
                             for m in NEW_MEASURES]
    print(f"measures: [{RANK}] changed, {', '.join(m['name'] for m in NEW_MEASURES)} added "
          f"(folder {rank.get('displayFolder')})")
    broken = sorted(v52.unknown_references(model) - unknown)
    if broken:
        sys.exit(f"DAX referring to columns or measures that do not exist: {broken}")
    print(f"DAX references: all known ({len(unknown)} local names of table constructors, as in the source)")


def measure(name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": T}}, "Property": name}}


def literal(value):
    return {"expr": {"Literal": {"Value": value}}}


def change_table(doc):
    vis = doc["visual"]
    projections = vis["query"]["queryState"]["Values"]["projections"]
    refs = [p["queryRef"] for p in projections]
    if f"{T}.Cpk Value" not in refs or f"{T}.{ORDER}" in refs:
        sys.exit(f"unexpected columns in the detail table: {refs}")
    sort = vis["query"].get("sortDefinition", {}).get("sort", [])
    if [(s["field"].get("Measure", {}).get("Property"), s["direction"]) for s in sort] != [("Cpk Value", "Ascending")]:
        sys.exit(f"the detail table is not sorted on Cpk, lowest first: {json.dumps(sort)[:300]}")
    projections.insert(0, {"field": measure(ORDER), "queryRef": f"{T}.{ORDER}", "nativeQueryRef": ORDER,
                           "displayName": "#"})
    vis["query"]["sortDefinition"] = {"sort": [{"field": measure(ORDER), "direction": "Ascending"}]}
    objects = vis["objects"]
    widths = {o["selector"]["metadata"]: o for o in objects["columnWidth"]}
    for ref, (old, new) in WIDTHS.items():
        value = widths[ref]["properties"]["value"]["expr"]["Literal"]["Value"]
        if value != f"{old}D":
            sys.exit(f"width of {ref} is {value}, not {old}D")
        widths[ref]["properties"]["value"] = literal(f"{new}D")
    if sum(old - new for old, new in WIDTHS.values()) != HASH_WIDTH:
        sys.exit("the column # must take exactly the width given by the other columns")
    objects["columnWidth"].insert(0, {"properties": {"value": literal(f"{HASH_WIDTH}D")},
                                      "selector": {"metadata": f"{T}.{ORDER}"}})
    style = next(o for o in objects["columnFormatting"] if o["selector"]["metadata"] == f"{T}.Cpk Value")
    hash_style = copy.deepcopy(style)
    hash_style["properties"]["fontColor"] = {"solid": {"color": literal(GREY)}}
    hash_style["selector"] = {"metadata": f"{T}.{ORDER}"}
    objects["columnFormatting"].insert(0, hash_style)
    subtitle = vis["visualContainerObjects"]["subTitle"][0]["properties"]
    if subtitle["text"] != literal(f"'{OLD_SUBTITLE}'"):
        sys.exit(f"unexpected subtitle: {json.dumps(subtitle['text'], ensure_ascii=False)}")
    subtitle["text"] = {"expr": measure(SUBTITLE)}


def change_report(defs):
    """The only table whose Top N filter ranks on [Cpk Detail Rank]."""
    tables = [k for k, d in defs.items() if "/visuals/" in k and d.get("visual", {}).get("visualType") == "tableEx"
              and any(f.get("type") == "TopN" and RANK in json.dumps(f) for f in d.get("filterConfig", {}).get(
                  "filters", []))]
    if len(tables) != 1:
        sys.exit(f"expected the Cpk detail table, found {len(tables)}: {tables}")
    change_table(defs[tables[0]])
    print(f"report: column #, its sort, widths and subtitle in {tables[0]}")
    users = [k for k, d in defs.items() if RANK in json.dumps(d) and k != tables[0]]
    if users:
        sys.exit(f"other visuals use [{RANK}], whose order changes: {users}")


def main(src, dst):
    db = pbix_model.convert(src)
    change_model(db)
    with zipfile.ZipFile(src) as zin, tempfile.TemporaryDirectory() as tmp:
        model_path, schema_path = pathlib.Path(tmp, "model.json"), pathlib.Path(tmp, "DataModelSchema")
        model_path.write_text(json.dumps(db, ensure_ascii=False), encoding="utf-8")
        schema = v52.tom_schema(model_path, schema_path)
        defs = pkg.definitions(zin)
        change_report(defs)
        pkg.check_fields(defs, schema)
        diagram = json.loads(zin.read("DiagramLayout").decode("utf-16-le").lstrip("\ufeff"))
        pkg.write_template(zin, defs, {}, (), dst, schema_path, diagram)
    print(f"written: {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
