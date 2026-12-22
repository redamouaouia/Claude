"""V60: the Cpk of the Series production pages also counts the values without a status (Not evaluated), as QDA
does; the refresh cards show the date of the latest data; two Trial pages say "trial values" in their subtitle.

- Query of Quality Tracker (refresh policy and partitions): the Cpk condition (in_cpk) and the look-back for the
  first moving range (prev) no longer require characteristic_status OK or KO. A numerical value of a variable
  characteristic with at least one limit enters the Cpk whatever its result: Pass, Fail or Not evaluated, as in
  QDA. Measured Value and Measured At (Trend Chart) follow. The Pass / Fail percentages, which count results, do
  not change, and the Trial pages already kept these values.
- Refresh cards: the date of the latest data loaded (the last posting date, all plants), then the time of the last
  refresh (UTC). When the data product stops, the first date stops while the refresh time goes on.
  - [Last Refresh], one line (Welcome, and the home pages of Series production and Trial synthesis):
    "Data to 14/03/2026, refresh 15/03 06:05 UTC";
  - [Last Refresh Rail], new, for the card of the 12 pages with the rail (102 px wide, two lines):
    "Data to 14/03/2026," then "refresh 15/03 06:05". The time zone does not fit there; it was already cut off.
  - The 12 rail cards use the new measure at 8 pt instead of 8.5, so that each line fits with a margin. The Welcome
    card goes to 8 pt and 220 px wide (still inside its pill) for its line. Text widths, measured with Selawik
    (Microsoft's open font with the widths of Segoe UI; dates have the same width whatever the digits): two lines
    of 95 and 91 px in the 102 px rail card, 211 px in the 220 px Welcome card, 224 px in the 420 px home cards.
- Subtitles of Trend Analyses and Histogram / Sigma Diagram: "... · 12 trial values" instead of "12 values", as on
  Summary Statistics: these pages only use the trial and development inspections.

Input: the user's .pbix (pbix_model.py rebuilds its model) or the V59 template (.pbit); the changed model is
checked by TOM.

Usage (python of the venv that has pbixray, the .NET 8 SDK for tools/tmdl2json, and Microsoft's visual catalog):
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data \
        python3 -I cpk_not_evaluated.py <V59 .pbix or .pbit> "out/QDA Visual Management V60.pbit"
"""
import json
import os
import pathlib
import sys
import tempfile
import uuid
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cpk_goal_from_method as v52  # noqa: E402  (helpers: tom_schema, unknown_references)
import design_r as R  # noqa: E402
import pbit_package as pkg  # noqa: E402
import restyle  # noqa: E402  (helper: check_capabilities)
import two_decimals_labels_name as v59  # noqa: E402  (helpers: read_model, find_page, lit)

T = "Quality Tracker"

# ----------------------------------------------------------------------------------------------- query
STATUS_OLD = "characteristic_type = 'variable' AND characteristic_status IN ('OK', 'KO') AND characteristic_value_num"
STATUS_NEW = "characteristic_type = 'variable' AND characteristic_value_num"
STATUS_COUNT = 2  # in each query: in_cpk (src) and the look-back of the first moving range (prev)

# ----------------------------------------------------------------------------------------------- measures
REFRESH, RAIL = "Last Refresh", "Last Refresh Rail"
OLD_REFRESH = ("\"Last refresh · \" & FORMAT(CALCULATE(MAX('Quality Tracker'[Refreshed At]), REMOVEFILTERS()), "
               "\"dd/mm/yyyy hh:nn\") & \" UTC\"")


def refresh_dax(zone):
    return ("VAR _data = CALCULATE(MAX('Quality Tracker'[Date]), REMOVEFILTERS())\n"
            "VAR _refresh = CALCULATE(MAX('Quality Tracker'[Refreshed At]), REMOVEFILTERS())\n"
            "RETURN\n"
            "\tIF(ISBLANK(_data), \"No data\", \"Data to \" & FORMAT(_data, \"dd/mm/yyyy\"))\n"
            f"\t\t& \", refresh \" & FORMAT(_refresh, \"dd/mm hh:nn\"){zone}")


REFRESH_MEASURE = {
    "expression": refresh_dax(' & " UTC"'),
    "description": ("Data and refresh line (Welcome and the home pages, one line): the date of the latest data loaded "
                    "(last posting date, all plants: when the data product stops, it stops too) and the time of the "
                    "last refresh of the model (UTC). V60."),
}
RAIL_MEASURE = {
    "name": RAIL,
    "expression": refresh_dax(""),
    "description": ("Last Refresh for the card of the rail (102 px, two lines): 'Data to <date>,' then 'refresh "
                    "<date> <time>', without the time zone, which does not fit (the time is UTC). V60."),
    "displayFolder": "Report",
    "lineageTag": str(uuid.uuid5(uuid.NAMESPACE_URL, "qda-visual-management/Quality Tracker/Last Refresh Rail")),
}

UNIT_OLD = 'IF(_v = 1, " value", " values")'
UNIT_NEW = 'IF(_v = 1, " trial value", " trial values")'
SUBTITLES = ("TS Trend Subtitle", "TS Gauss Subtitle")

DESCRIPTIONS = {  # column: (old part, new part)
    "Measured Value": ("as it enters the Cpk (Pass or Fail, below 100 000, at least one limit)",
                       ("as it enters the Cpk (Pass, Fail or not evaluated, as QDA since V60; below 100 000, at least "
                        "one limit)")),
    "Cpk Value Count": ("(variable characteristics, Pass or Fail)",
                        "(variable characteristics, Pass, Fail or not evaluated, as QDA since V60)"),
}

# ----------------------------------------------------------------------------------------------- report
RAIL_CARD = R.REFRESH  # (x, y, width, height) of the refresh card of the rail pages
WELCOME, WELCOME_OLD, WELCOME_NEW = "Welcome", (996, 41, 208, 32), (992, 41, 220, 32)  # inside its pill (964 to 1216)
HOMES, HOME_CARD = ("Series production", "Trial synthesis"), (792, 638, 420, 32)
OLD_SIZE, NEW_SIZE = "8.5D", "8D"
RAIL_PAGES = 12


def text(e):
    return "\n".join(e) if isinstance(e, list) else (e or "")


# ----------------------------------------------------------------------------------------------- model
def change_query(m, where):
    m = text(m)
    if m.count(STATUS_OLD) != STATUS_COUNT:
        if m.count(STATUS_OLD) == 0 and m.count(f"coalesce({STATUS_NEW}") == 1:  # in_cpk without the status
            sys.exit("the Cpk condition no longer requires the OK / KO status: V60 is already applied")
        sys.exit(f"{where}: {m.count(STATUS_OLD)} occurrences of the Cpk condition with the status, {STATUS_COUNT} "
                 "expected (not the V59 query)")
    m = m.replace(STATUS_OLD, STATUS_NEW)
    if "characteristic_status IN" in m:
        sys.exit(f"{where}: another condition on characteristic_status is left")
    return m


def change_model(db):
    model = db["model"]
    qt = next(t for t in model["tables"] if t["name"] == T)
    unknown = v52.unknown_references(model)
    qt["refreshPolicy"]["sourceExpression"] = change_query(qt["refreshPolicy"]["sourceExpression"], "refresh policy")
    for p in qt["partitions"]:
        p["source"]["expression"] = change_query(p["source"]["expression"], f"partition {p['name']}")

    measures = {m["name"]: m for m in qt["measures"]}
    if RAIL in measures:
        sys.exit(f"[{RAIL}] exists: V60 is already applied")
    refresh = measures[REFRESH]
    if " ".join(text(refresh["expression"]).split()) != OLD_REFRESH:
        sys.exit(f"[{REFRESH}]: not the V59 measure:\n{text(refresh['expression'])}")
    refresh.update(REFRESH_MEASURE)
    at = qt["measures"].index(refresh) + 1
    qt["measures"].insert(at, dict(RAIL_MEASURE))

    for name in SUBTITLES:
        expr = text(measures[name]["expression"])
        if expr.count(UNIT_OLD) != 1:
            sys.exit(f"[{name}]: {expr.count(UNIT_OLD)} occurrences of {UNIT_OLD}, 1 expected (not the V59 measure)")
        measures[name]["expression"] = expr.replace(UNIT_OLD, UNIT_NEW)

    columns = {c["name"]: c for c in qt["columns"]}
    for name, (old, new) in DESCRIPTIONS.items():
        d = text(columns[name].get("description"))
        if d.count(old) != 1:
            sys.exit(f"{T}[{name}]: description without {old!r} (not the V59 model)")
        columns[name]["description"] = d.replace(old, new)

    if v52.unknown_references(model) != unknown:
        sys.exit("the DAX references changed")
    print(f"query: the Cpk condition and the look-back no longer require the OK / KO status (refresh policy and "
          f"{len(qt['partitions'])} partition(s)); [{REFRESH}] with the data date, new [{RAIL}]; "
          f"'trial values' in {len(SUBTITLES)} subtitles; {len(DESCRIPTIONS)} column descriptions")


# ----------------------------------------------------------------------------------------------- report
def place(doc):
    p = doc["position"]
    return tuple(round(p[k]) for k in ("x", "y", "width", "height"))


def set_size(doc, old, new):
    labels = doc["visual"]["objects"]["labels"][0]["properties"]
    if labels.get("fontSize") != v59.lit(old):
        sys.exit(f"refresh card {doc['name']}: font size {labels.get('fontSize')}, {old} expected")
    labels["fontSize"] = v59.lit(new)


def change_report(defs):
    pages = {k.split("/")[1]: v["displayName"] for k, v in defs.items()
             if k.endswith("/page.json") and k.count("/") == 2}
    cards = []
    for k, v in defs.items():
        if k.endswith("/visual.json") and v.get("visual", {}).get("visualType") == "card":
            proj = v["visual"].get("query", {}).get("queryState", {}).get("Values", {}).get("projections", [])
            props = [p["field"].get("Measure", {}).get("Property") for p in proj]
            if RAIL in props:
                sys.exit(f"a card already shows [{RAIL}]: V60 is already applied")
            if props == [REFRESH]:
                cards.append((pages[k.split("/")[1]], k, v, proj[0]))
    rail = [c for c in cards if place(c[2]) == RAIL_CARD]
    welcome = [c for c in cards if c[0] == WELCOME and place(c[2]) == WELCOME_OLD]
    homes = [c for c in cards if c[0] in HOMES and place(c[2]) == HOME_CARD]
    if (len(rail), len(welcome), len(homes), len(cards)) != (RAIL_PAGES, 1, len(HOMES), RAIL_PAGES + 1 + len(HOMES)):
        sys.exit(f"refresh cards: {len(rail)} on the rail, {len(welcome)} on {WELCOME}, {len(homes)} on the home "
                 f"pages, {len(cards)} in all; {RAIL_PAGES}, 1, {len(HOMES)} expected (not the V59 report)")
    for _, _, doc, proj in rail:
        proj["field"]["Measure"]["Property"] = RAIL
        proj["queryRef"] = f"{T}.{RAIL}"
        set_size(doc, OLD_SIZE, NEW_SIZE)
    _, _, doc, _ = welcome[0]
    set_size(doc, OLD_SIZE, NEW_SIZE)
    doc["position"]["x"], doc["position"]["width"] = WELCOME_NEW[0], WELCOME_NEW[2]
    changed = {c[1].split("/")[3] for c in rail + welcome}
    used = [k for k, v in defs.items() if k.startswith("bookmarks/") and any(n in json.dumps(v) for n in changed)]
    if used:
        sys.exit(f"refresh cards in bookmarks {used}: their state would hide the change")
    by_page = {}
    for page, key, doc, _ in rail + welcome:
        by_page.setdefault(page, {})[key.split("/")[3]] = doc
    problems = restyle.check_capabilities(by_page)
    if problems:
        sys.exit(f"refresh cards, properties unknown to Microsoft's visual catalog: {problems}")
    print(f"refresh cards: {len(rail)} on the rail show [{RAIL}] at 8 pt; {WELCOME} at 8 pt and {WELCOME_NEW[2]} px "
          f"wide; the {len(homes)} home pages keep [{REFRESH}] (checked against Microsoft's visual catalog)")


# ----------------------------------------------------------------------------------------------- package
def main(src, dst):
    catalog = os.environ.get("PBI_VISUAL_SCHEMA_DIR", "")
    if not pathlib.Path(catalog, "capabilities.json").is_file():
        sys.exit("PBI_VISUAL_SCHEMA_DIR: the data folder of @microsoft/powerbi-core-visual-schema is needed")
    with zipfile.ZipFile(src) as zin, tempfile.TemporaryDirectory() as tmp:
        db = v59.read_model(zin, src)
        change_model(db)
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
