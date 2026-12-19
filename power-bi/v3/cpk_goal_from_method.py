"""V52: the Cpk goal of each characteristic comes from its Method in QDA, instead of the Cpk Threshold filter.

Client feedback: "Threshold is not correct, it is being set according to filter selection, it should be coming from
Method in QDA. There should always be one." Default goal agreed with the user: 1.33.

Built from the user's .pbix (pbix_model.py rebuilds its model: the scripts of V30 to V51 were never committed):
- query: column Cpk Goal on the rows of the Cpk sums: the number after "Cpk" in statistical_method
  (1.5 for a Method such as "Cpk=1.5 min."), 1.33 when the Method gives none ("Standard", empty, and PRD, where the
  field is not available yet);
- measures: [Cpk Threshold] is the goal of the characteristic in context (the highest one if there are several);
  Pass, Fail and Pass % compare each Cpk with its own goal; the Trend Chart goal text and the More filters
  counters no longer use the filter;
- the Cpk Threshold table and filter are removed: its slicers (in the More filters panel of Capability, Trend Chart
  and Measurement details, 4 x 4 synced copies on the other pages), their reminder buttons and the
  [Selection Cpk Threshold] measure, also listed in the Period calculation items (measures that the period leaves
  alone). The panel closes the gap; bookmarks, the diagram and the Q&A metadata forget them;
- texts: the Capability table column becomes "Goal", the card subtitles speak of the goal;
- backgrounds: the count badge of "More filters" is part of the page images; on the pages whose panel lost the
  filter, its digit is redrawn (Chromium, with the CSS and fonts of design_r.py) and checked against the image.

Usage (python of the venv that has pbixray and Pillow, the .NET 8 SDK for tools/tmdl2json, Node with Playwright's
Chromium for tools/render_backgrounds.js, and access to Google Fonts):
    python3 -I cpk_goal_from_method.py <user .pbix> <output .pbit>
"""
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import uuid
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design as D  # noqa: E402
import design_r as R  # noqa: E402
import pbit_package as pkg  # noqa: E402
import pbix_model  # noqa: E402
from PIL import Image, ImageChops  # noqa: E402

T = "Quality Tracker"
GONE_TABLE = "Cpk Threshold"
GONE_MEASURE = "Selection Cpk Threshold"
DEFAULT_GOAL = "1.33"
GOAL_SQL = ("  CASE WHEN in_cpk AND cpk_row = 1 THEN coalesce(try_cast(replace(regexp_extract(stat_method, "
            "'(?i)cpk[ =:>]*([0-9]+([.,][0-9]+)?)', 1), ',', '.') AS DOUBLE), " + DEFAULT_GOAL + ") END AS `Cpk Goal`,")
GOAL_COLUMN = {
    "name": "Cpk Goal", "dataType": "double",
    "description": "Cpk goal of the characteristic: the number after Cpk in its Method (statistical_method, METHODE "
                   "in QDA), " + DEFAULT_GOAL + " when the Method gives none (Standard, empty, PRD). Filled on the "
                   "rows of the Cpk sums (one per characteristic, inspection reason and day), empty elsewhere.",
    "isHidden": True, "summarizeBy": "none", "sourceColumn": "Cpk Goal", "formatString": "0.00",
    "displayFolder": "Cpk sums", "annotations": [{"name": "SummarizationSetBy", "value": "Automatic"}]}
GROUPS = ("VAR g = FILTER(ADDCOLUMNS(VALUES('Quality Tracker'[Cpk Group]), \"@cpk\", [Cpk Value], "
          "\"@goal\", [Cpk Threshold]), NOT ISBLANK([@cpk]))\n")
MEASURES = {  # name: (expression, description); None keeps the current one
    "Cpk Threshold": (
        "VAR _goal = MAX('Quality Tracker'[Cpk Goal])\nRETURN\n\tIF(ISBLANK(_goal), " + DEFAULT_GOAL + ", _goal)",
        "Cpk goal of the characteristic, from its Method in QDA (column Cpk Goal), " + DEFAULT_GOAL +
        " when the Method gives none. With several characteristics, the highest goal."),
    "Cpk Pass": (
        GROUPS + "RETURN\n\tIF(NOT ISEMPTY(g), COUNTROWS(FILTER(g, [@cpk] >= [@goal])) + 0)",
        "Characteristics with Cpk at or above their goal (Method in QDA, " + DEFAULT_GOAL + " if none)."),
    "Cpk Fail": (
        GROUPS + "RETURN\n\tIF(NOT ISEMPTY(g), COUNTROWS(FILTER(g, [@cpk] < [@goal])) + 0)",
        "Characteristics with Cpk below their goal (Method in QDA, " + DEFAULT_GOAL + " if none)."),
    "Cpk Pass %": (
        GROUPS + "RETURN\n\tDIVIDE(COUNTROWS(FILTER(g, [@cpk] >= [@goal])), COUNTROWS(g))",
        "Share of characteristics with Cpk at or above their goal (Method in QDA, " + DEFAULT_GOAL + " if none)."),
    "Cpk Status": (None, "Pass when the Cpk is at or above the goal of the characteristic (Cpk Threshold), "
                         "Fail below."),
    "Cpk Pass Of Total": (None, "Under Cpk pass %: characteristics at or above their goal, out of those that have "
                                "a Cpk."),
    "Trend Cpk Goal": (
        "IF(\n\t[Trend Groups] = 1,\n\t\"Goal \" & FORMAT([Cpk Threshold], \"0.00\") & \" · \" & [Cpk Status Label],"
        "\n\t\"Goal · select one characteristic\"\n)",
        "Subtitle of the Cpk card: goal of the characteristic (Method in QDA, " + DEFAULT_GOAL + " if none) and "
        "Pass / Fail."),
    "More Filters On 3": (
        "INT(ISFILTERED('Quality Tracker'[Inspection Reason])) +\nINT(ISFILTERED('Cpk Status'[Status])) +\n"
        "INT(ISFILTERED('Quality Tracker'[KPC]))",
        "Filters of the More filters panel (Inspection Reason, Status, KPC) with a selection; pages: cpk."),
    "More Filters On 4": (
        "INT(ISFILTERED('Quality Tracker'[Inspection Reason]))",
        "Filters of the More filters panel (Inspection Reason) with a selection; pages: trend, values."),
}
TEXTS = [  # (old, new) literal texts of the report, each found exactly once
    ("'Characteristics with Cpk ≥ threshold'", "'Characteristics with Cpk ≥ their goal'"),
    ("'Goal = Cpk threshold of More filters (1.33 if none)'", "'Goal = Cpk goal of the Method in QDA (1.33 if none)'"),
]
PANEL_X = 990  # the More filters panel: visuals at x >= 990, between its header and its Reset / close buttons
PANEL_BOTTOM = 654
PILL = (1136, 84, 128, 44)  # "More filters" in the page backgrounds: left, top, width, height (Power BI px)
BADGE_BOX = (2466, 192, 2508, 234)  # its count badge in the backgrounds, drawn at 2x (2560 x 1440)
BADGE_DIGIT = (12, 11, 30, 31)  # the digit, inside BADGE_BOX (the rest of the box is the navy circle and the pill)


def insert_after(text, anchor, line):
    """Adds `line` (same indent) after the only line of `text` that contains `anchor`."""
    lines = text.split("\n")
    found = [i for i, x in enumerate(lines) if anchor in x]
    if len(found) != 1:
        sys.exit(f"{len(found)} lines contain {anchor!r}")
    i = found[0]
    lines.insert(i + 1, re.match(r"\s*", lines[i]).group(0) + line)
    return "\n".join(lines)


def change_query(m):
    m = insert_after(m, "AS `Cpk LCL`,", '"' + GOAL_SQL + '",')
    return insert_after(m, '{"Cpk LCL", type number},', '{"Cpk Goal", type number},')


def change_model(db):
    model = db["model"]
    tables = {t["name"]: t for t in model["tables"]}
    if GONE_TABLE not in tables:
        sys.exit("this file has no Cpk Threshold table: V52 is already applied")
    unknown = unknown_references(model)
    qt = tables[T]
    qt["refreshPolicy"]["sourceExpression"] = change_query(qt["refreshPolicy"]["sourceExpression"])
    for p in qt["partitions"]:
        p["source"]["expression"] = change_query(p["source"]["expression"])
    after = next(i for i, c in enumerate(qt["columns"]) if c["name"] == "Cpk LCL")
    qt["columns"].insert(after + 1, dict(GOAL_COLUMN, lineageTag=str(uuid.uuid4())))
    measures = {m["name"]: m for m in qt["measures"]}
    for name, (expr, desc) in MEASURES.items():
        if expr:
            measures[name]["expression"] = expr
        measures[name]["description"] = desc
    qt["measures"] = [m for m in qt["measures"] if m["name"] != GONE_MEASURE]
    model["tables"] = [t for t in model["tables"] if t["name"] != GONE_TABLE]
    fixed = 0
    for t in model["tables"]:
        for item in t.get("calculationGroup", {}).get("calculationItems", []):
            expr = selected_measures_without(item["expression"], GONE_MEASURE)
            fixed += expr != item["expression"]
            item["expression"] = expr
    print(f"calculation items: [{GONE_MEASURE}] removed from the measures they leave alone, in {fixed} items")
    for culture in model.get("cultures", []):
        prune_linguistic(culture.get("linguisticMetadata", {}).get("content"))
    gone = re.compile("'" + re.escape(GONE_TABLE) + r"'|\[" + re.escape(GONE_MEASURE) + r"\]")
    left = [path for path, text in strings(model) if gone.search(text)]  # DAX of every kind, M, descriptions
    left += [r["name"] for r in model.get("relationships", []) if GONE_TABLE in (r["fromTable"], r["toTable"])]
    if left:
        sys.exit(f"still referring to the removed table or measure: {left}")
    broken = sorted(unknown_references(model) - unknown)
    if broken:
        sys.exit(f"DAX referring to columns or measures that do not exist: {broken}")
    print(f"DAX references: all known ({len(unknown)} local names of table constructors, as in the source)")


def dax_texts(model):
    """(object, DAX) of every measure, format string, calculated column or table and calculation item."""
    def text(e):
        return "\n".join(e) if isinstance(e, list) else (e or "")
    for t in model["tables"]:
        for m in t.get("measures", []):
            yield f"{t['name']}[{m['name']}]", text(m.get("expression"))
            for k in ("formatStringDefinition", "detailRowsDefinition"):
                if m.get(k):
                    yield f"{t['name']}[{m['name']}] {k}", text(m[k].get("expression"))
        for c in t.get("columns", []):
            if c.get("type") == "calculated":
                yield f"{t['name']}[{c['name']}]", text(c.get("expression"))
        for part in t.get("partitions", []):
            if part.get("source", {}).get("type") == "calculated":
                yield f"{t['name']} (calculated table)", text(part["source"].get("expression"))
        for i in t.get("calculationGroup", {}).get("calculationItems", []):
            yield f"{t['name']} item {i['name']}", text(i.get("expression"))
            if i.get("formatStringDefinition"):
                yield f"{t['name']} item {i['name']} format", text(i["formatStringDefinition"].get("expression"))


def unknown_references(model):
    """{(object, reference)}: DAX references to no column or measure of the model. Names given in the expression
    itself ("@cpk" of ADDCOLUMNS) are known; [Value] of a table constructor is not, so the result is compared with
    the one of the source model."""
    columns = {(t["name"], c["name"]) for t in model["tables"] for c in t.get("columns", [])}
    fields = columns | {(t["name"], m["name"]) for t in model["tables"] for m in t.get("measures", [])}
    names = {n for _, n in fields}
    out = set()
    for label, expr in dax_texts(model):
        local = set()

        def token(m):
            if m.group(0).startswith('"'):
                local.add(m.group(0)[1:-1].replace('""', '"'))
                return '""'
            return " "
        code = re.sub(r'"(?:[^"]|"")*"|//[^\n]*|--[^\n]*|/\*.*?\*/', token, expr, flags=re.S)
        for table, name in re.findall(r"'((?:[^']|'')+)'\[([^\]]+)\]", code):
            if (table.replace("''", "'"), name) not in fields:
                out.add((label, f"'{table}'[{name}]"))
        for name in re.findall(r"\[([^\]]+)\]", re.sub(r"'(?:[^']|'')+'\[[^\]]+\]", " ", code)):
            if name not in names and name not in local:
                out.add((label, f"[{name}]"))
    return out


def selected_measures_without(expr, name):
    """Removes [name] from the ISSELECTEDMEASURE(...) lists of a DAX expression: the Period calculation items list
    the measures that the period does not filter."""
    ref = f"[{name}]"

    def without(m):
        items = [i.strip() for i in m.group(1).split(",")]
        if ref not in items:
            return m.group(0)
        if len(items) == 1:
            sys.exit(f"ISSELECTEDMEASURE would keep no measure without {ref}")
        return "ISSELECTEDMEASURE(" + ", ".join(i for i in items if i != ref) + ")"

    return re.sub(r"ISSELECTEDMEASURE\(([^()]*)\)", without, expr)


def strings(node, path=""):
    """Every text of a model (expressions, descriptions, annotations...), with its path."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from strings(v, f"{path}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from strings(v, f"{path}/{i}")
    elif isinstance(node, str):
        yield path, node


def prune_linguistic(content):
    """Q&A metadata (generated by Desktop): forgets the entities of the removed table and measure, and the
    relationships that use them."""
    if not isinstance(content, dict):
        return

    def binds_gone(b):
        return b.get("ConceptualEntity") == GONE_TABLE or (b.get("ConceptualEntity") == T
                                                            and b.get("ConceptualProperty") == GONE_MEASURE)

    entities = content.get("Entities", {})
    gone = {k for k, e in entities.items() if binds_gone(e.get("Definition", {}).get("Binding", {}))}
    for k in gone:
        del entities[k]
    rels = content.get("Relationships", {})
    for k in [k for k, r in rels.items() if binds_gone(r.get("Binding", {}))
              or any(role.get("Target", {}).get("Entity") in gone for role in r.get("Roles", {}).values())]:
        del rels[k]
    left = [o for o in pkg.walk(content) if binds_gone(o) or o.get("Entity") in gone]
    if left:
        sys.exit(f"the Q&A metadata still uses the removed table or measure: {str(left[0])[:200]}")


def uses_threshold(doc):
    return any(o.get("Entity") == GONE_TABLE or o.get("Property") == GONE_MEASURE for o in pkg.walk(doc))


def change_report(defs):
    gone = {}  # visual name: (page, visual JSON)
    for key, doc in defs.items():
        m = re.match(r"pages/([^/]+)/visuals/([^/]+)/visual\.json$", key)
        if m and uses_threshold(doc):
            kind = doc.get("visual", {}).get("visualType")
            if kind not in ("slicer", "actionButton"):
                sys.exit(f"{key}: a {kind} uses the threshold, not only slicers and their reminders")
            gone[m.group(2)] = (m.group(1), doc)
    kinds = [d.get("visual", {}).get("visualType") for _, d in gone.values()]
    print(f"threshold visuals removed: {kinds.count('slicer')} slicers, {kinds.count('actionButton')} reminder buttons "
          f"on {len({p for p, _ in gone.values()})} pages")
    for page in sorted({p for p, _ in gone.values()}):
        close_panel_gap(defs, page, [d for p, d in gone.values() if p == page])
    for name, (page, _) in gone.items():
        for key in [k for k in defs if k.startswith(f"pages/{page}/visuals/{name}/")]:
            del defs[key]
    for key, doc in defs.items():
        if key.startswith("bookmarks/") and key.endswith(".bookmark.json"):
            for section in doc.get("explorationState", {}).get("sections", {}).values():
                containers = section.get("visualContainers", {})
                for name in [n for n in containers if n in gone]:
                    del containers[name]
            opts = doc.get("options", {})
            if "targetVisualNames" in opts:
                opts["targetVisualNames"] = [n for n in opts["targetVisualNames"] if n not in gone]
    for old, new in TEXTS:
        hits = [k for k, d in defs.items() if old in json.dumps(d, ensure_ascii=False)]
        if len(hits) != 1:
            sys.exit(f"{len(hits)} files contain {old}")
        defs[hits[0]] = json.loads(json.dumps(defs[hits[0]], ensure_ascii=False).replace(old, new))
    renamed = 0
    for doc in defs.values():
        for proj in (o for o in pkg.walk(doc)
                     if isinstance(o.get("field"), dict) and o.get("displayName") == "Threshold"):
            if proj["field"].get("Measure", {}).get("Property") == "Cpk Threshold":
                proj["displayName"] = proj["nativeQueryRef"] = "Goal"
                renamed += 1
    if renamed != 1:
        sys.exit(f"{renamed} table columns named Threshold show [Cpk Threshold]")
    left = [k for k, d in defs.items() if uses_threshold(d) or any(n in json.dumps(d) for n in gone)]
    if left:
        sys.exit(f"still referring to the removed visuals or table: {left}")


def close_panel_gap(defs, page, removed):
    """The More filters panel stacks a slicer and its reminder button per filter: the filters below the removed one
    move up by one step, and the Other filters table keeps its bottom."""
    in_panel = [d for d in removed if d["position"]["x"] >= PANEL_X and d["position"]["height"] > 10]
    if not in_panel:
        return
    if len(in_panel) != 2:
        sys.exit(f"page {page}: {len(in_panel)} threshold visuals in the More filters panel, 2 expected")
    slicer = next(d for d in in_panel if d["visual"]["visualType"] == "slicer")["position"]
    button = next(d for d in in_panel if d["visual"]["visualType"] == "actionButton")["position"]
    step = button["y"] + button["height"] + 8 - slicer["y"]
    moved = 0
    for key, doc in defs.items():
        m = re.match(rf"pages/{page}/visuals/([^/]+)/visual\.json$", key)
        pos = doc.get("position") if m else None
        if not pos or doc in removed or pos["x"] < PANEL_X or not slicer["y"] < pos["y"] < PANEL_BOTTOM:
            continue
        pos["y"] = round(pos["y"] - step, 2)
        if doc.get("visual", {}).get("visualType") == "tableEx":
            pos["height"] = round(PANEL_BOTTOM - pos["y"], 2)
        moved += 1
    print(f"page {page}: More filters panel, {moved} visuals moved up by {step:g}")


def panel_filters(defs):
    """Visible filters of the More filters panel, per page: the count that its badge shows in the background."""
    counts = {}
    for key, doc in defs.items():
        m = re.match(r"pages/([^/]+)/visuals/[^/]+/visual\.json$", key)
        pos = doc.get("position", {}) if m else {}
        if m and doc.get("visual", {}).get("visualType") == "slicer" and pos.get("x", 0) >= PANEL_X \
                and pos.get("height", 0) > 10:
            counts[m.group(1)] = counts.get(m.group(1), 0) + 1
    return counts


def background_item(defs, page):
    image = defs[f"pages/{page}/page.json"]["objects"]["background"][0]["properties"]["image"]["image"]
    return image["url"]["expr"]["ResourcePackageItem"]["ItemName"]


def render_badges(counts):
    """{count: its badge box}, from 2x renders of the More filters pill with the CSS and fonts of design_r.py."""
    left, top, width, height = PILL
    with tempfile.TemporaryDirectory() as tmp:
        args = []
        for n in counts:
            html = pathlib.Path(tmp, f"badge{n}.html")
            html.write_text(f'<!doctype html><html><head><meta charset="utf-8">{R.FONTS}<style>{R.CSS}</style></head>'
                            f'<body><div class="raised" style="left:{left}px;top:{top}px;width:{width}px;'
                            f'height:{height}px">{D.icon("clear", 14, R.NAVY, 1.7)}<span>More filters</span>'
                            f'<i>{n}</i></div></body></html>', encoding="utf-8")
            args += [str(html), str(html.with_suffix(".png"))]
        run = subprocess.run(["node", str(HERE / "tools" / "render_backgrounds.js"), *args], capture_output=True,
                             text=True)
        if run.returncode != 0 or run.stdout.count("Inter 600") != len(counts):
            sys.exit(f"badge drawing failed (Chromium, or the Inter font of Google Fonts):\n{run.stdout}"
                     f"{run.stderr[-2000:]}")
        return {n: Image.open(pathlib.Path(tmp, f"badge{n}.png")).convert("RGB").crop(BADGE_BOX) for n in counts}


def outside_digit(box):
    """The badge box with its digit blanked, to compare the circle and the pill only."""
    out = box.copy()
    out.paste((0, 0, 0), BADGE_DIGIT)
    return out


def change_badges(zin, defs, before):
    """New background images ({name: PNG}) for the pages whose More filters panel lost filters: only the digit of
    the badge changes. The image must show the former count, and the drawing must match it outside the digit."""
    after = panel_filters(defs)
    pages = {p: (n, after.get(p, 0)) for p, n in before.items() if after.get(p, 0) != n}
    if not pages:
        return {}
    if min(new for _, new in pages.values()) < 1 or max(old for old, _ in pages.values()) > 9:
        sys.exit(f"badge counts out of 1..9: {pages}")
    items = {p: background_item(defs, p) for p in pages}
    for p, item in items.items():
        users = [k for k in defs if k.endswith("/page.json") and f'"{item}"' in json.dumps(defs[k])]
        if len(users) != 1:
            sys.exit(f"background {item} of page {p} is used by {len(users)} pages")
    digits = render_badges(range(1, 10))
    images = {}
    for p, (old, new) in sorted(pages.items()):
        raw = zin.read(f"Report/StaticResources/RegisteredResources/{items[p]}")
        image = Image.open(io.BytesIO(raw))
        if image.size != (2560, 1440):
            sys.exit(f"{items[p]}: {image.size}, a 2560 x 1440 background expected")
        rgb = image.convert("RGB")
        box = rgb.crop(BADGE_BOX)
        errors = {n: sum(map(sum, ImageChops.difference(box.crop(BADGE_DIGIT), d.crop(BADGE_DIGIT)).getdata()))
                  for n, d in digits.items()}
        shown = min(errors, key=errors.get)
        edge = max(max(px) for px in ImageChops.difference(outside_digit(box), outside_digit(digits[new])).getdata())
        if shown != old or edge > 2:
            sys.exit(f"{items[p]}: the badge shows {shown}, {old} expected (circle and pill differ by {edge})")
        digit = digits[new].crop(BADGE_DIGIT).convert(image.mode)
        image.paste(digit, (BADGE_BOX[0] + BADGE_DIGIT[0], BADGE_BOX[1] + BADGE_DIGIT[1]))
        changed = ImageChops.difference(rgb, image.convert("RGB")).getbbox()
        inside = (BADGE_BOX[0] + BADGE_DIGIT[0], BADGE_BOX[1] + BADGE_DIGIT[1],
                  BADGE_BOX[0] + BADGE_DIGIT[2], BADGE_BOX[1] + BADGE_DIGIT[3])
        if not changed or not (inside[0] <= changed[0] and inside[1] <= changed[1] and changed[2] <= inside[2]
                               and changed[3] <= inside[3]):
            sys.exit(f"{items[p]}: changed area {changed}, outside the badge digit {inside}")
        out = io.BytesIO()
        image.save(out, "PNG", optimize=True)
        images[items[p]] = out.getvalue()
        print(f"page {p}: More filters badge {old} -> {new} in {items[p]}")
    return images


def diagram_without(raw):
    diagram = json.loads(raw.decode("utf-16-le").lstrip("\ufeff"))
    for d in diagram.get("diagrams", []):
        d["nodes"] = [n for n in d.get("nodes", []) if n.get("nodeIndex") != GONE_TABLE]
    return diagram


def tom_schema(model_json_path, schema_path):
    """Checks the model with Microsoft's Tabular Object Model (Power BI mode) and writes the DataModelSchema."""
    tool = HERE.parent / "v2" / "tools" / "tmdl2json"
    run = subprocess.run(["dotnet", "run", "-c", "Release", "--project", str(tool), "--", str(model_json_path),
                          str(schema_path)], capture_output=True, text=True,
                         env={**os.environ, "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1"})
    print(run.stdout.strip())
    if run.returncode != 0:
        print(run.stderr[-3000:])
        sys.exit("model check failed")
    return json.loads(pathlib.Path(schema_path).read_bytes().decode("utf-16-le").lstrip("\ufeff"))


def main(src, dst):
    db = pbix_model.convert(src)
    change_model(db)
    with zipfile.ZipFile(src) as zin, tempfile.TemporaryDirectory() as tmp:
        model_path, schema_path = pathlib.Path(tmp, "model.json"), pathlib.Path(tmp, "DataModelSchema")
        model_path.write_text(json.dumps(db, ensure_ascii=False), encoding="utf-8")
        schema = tom_schema(model_path, schema_path)
        defs = pkg.definitions(zin)
        before = panel_filters(defs)
        change_report(defs)
        images = change_badges(zin, defs, before)
        pkg.check_fields(defs, schema)
        pkg.write_template(zin, defs, images, tuple(images), dst, schema_path,
                           diagram_without(zin.read("DiagramLayout")))
    print(f"written: {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
