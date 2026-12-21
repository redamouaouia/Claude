"""V59: two decimals for every value, labels of the Measurements chart, and the new name of the report
(QDA Visual Management).

- Numbers: every value with decimals is shown with exactly two.
  - In the model, each measure and column whose format shows decimals gets 0.00 (0.00 % for percentages, +0.00 pp
    for the gap to the target, σ 0.00). Counts, codes and dates keep their format.
  - Also: the dynamic formats of the four Pass / Fail bars (their % label), the two DAX texts that write decimals
    ([TS Gauss Class], [Home Measured Values]), and the Value1 column of the SQL query (the value as QDA writes it,
    with a decimal comma), formatted with two decimals instead of two to six.
  - Only the display changes: calculations (Cp, Cpk, Pass / Fail, colours) use the exact values. Data labels, axes
    and tooltips follow the formats; the only precision set on a visual (labels of the Reaction Limits treemap, a
    count) has no decimals and does not change.
- Measurements chart (Trial Overview, values per coquille): X-axis title "Coquille number"; the series is called
  "Count" and its legend is shown at the top right, as in the Conformity chart above it. The properties written are
  checked against Microsoft's visual catalog.
- Name: the title of the Welcome page, drawn in its background, becomes "QDA Visual Management" (.h style of
  design_r.py). The script first draws the old title the same way and checks it matches the image. The name of the
  file is the output path.

Input: the user's .pbix (pbix_model.py rebuilds its model) or the V58 template (.pbit); the changed model is
checked by TOM.

Usage (python of the venv that has pbixray and Pillow, the .NET 8 SDK for tools/tmdl2json, Chromium for
tools/render_backgrounds.js with access to Google Fonts, and Microsoft's visual catalog):
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data \
        python3 -I two_decimals_labels_name.py <V58 .pbix or .pbit> "out/QDA Visual Management V59.pbit"
"""
import html
import io
import json
import os
import pathlib
import re
import sys
import tempfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cpk_goal_from_method as v52  # noqa: E402  (helpers: tom_schema, unknown_references, background_item)
import design_r as R  # noqa: E402
import pbit_package as pkg  # noqa: E402
import pbix_model  # noqa: E402
import restyle  # noqa: E402  (helper: check_capabilities)
import trial_plant_date as v55  # noqa: E402  (helper: render)
from PIL import Image, ImageChops  # noqa: E402

T = "Quality Tracker"
# format of the V58 model -> two decimals
FORMATS = {
    "0.####": "0.00", "0.###": "0.00", "0.##": "0.00", "0.00####": "0.00", "0.######": "0.00",
    "0.0%": "0.00%", "0.#%": "0.00%", "0%": "0.00%",
    "\\σ 0.###": "\\σ 0.00",
    '+0.0" pp";"\u2212"0.0" pp";0.0" pp"': '+0.00" pp";"\u2212"0.00" pp";0.00" pp"',
}
# formats that stay: none, counts and codes, two decimals already, dates
KEPT = {None, "", "#,0", "0", "0.00", "0.00%", "dd/MM/yyyy", "MMM yy", "dd/MM/yyyy HH:mm", "dd/MM/yy HH:mm",
        "General Date"}
DYNAMIC = ('"0.0%"', '"0.00%"', 4)  # the dynamic formats of the Pass / Fail bars: (old, new, measures)
TEXTS = {"TS Gauss Class": ('"0.####"', '"0.00"', 2), "Home Measured Values": ('"0.0"', '"0.00"', 1)}
NUMBER = re.compile(r'FORMAT\s*\((?:[^()]|\([^()]*\))*?,\s*"([#0,]*\.[0#]+%?)"')  # FORMAT(x, "<decimals>")
SQL_OLD = "format_number(characteristic_value_num, '0.00####')"
SQL_NEW = "format_number(characteristic_value_num, '0.00')"

PAGE, MEASURE = "Trial Overview", "TS Coquille Values"
SERIES, AXIS_TITLE = "Count", "Coquille number"
WELCOME = "Welcome"
OLD_TITLE, NEW_TITLE = "Plant visual management dashboard", "QDA Visual Management"
TITLE_AT = (62, 116)  # left and top of the title (CSS px), as on the home pages of design_r.py
REGION = (56, 112, 690, 163)  # CSS px: the title line, between the "Quality" kicker and the lead line


def text(e):
    return "\n".join(e) if isinstance(e, list) else (e or "")


def lit(value):
    return {"expr": {"Literal": {"Value": value}}}


# --------------------------------------------------------------------------- model
def two_decimals(kind, name, fmt):
    if fmt in FORMATS:
        return FORMATS[fmt]
    if fmt not in KEPT:
        sys.exit(f"{kind} {name}: format {fmt!r} unknown to this script (neither changed nor kept)")
    return fmt


def change_query(m, where):
    m = text(m)
    if m.count(SQL_OLD) != 1:
        if SQL_NEW in m:
            sys.exit("the query already formats Value1 with two decimals: V59 is already applied")
        sys.exit(f"{where}: {m.count(SQL_OLD)} occurrences of {SQL_OLD!r}, 1 expected (not the V58 query)")
    return m.replace(SQL_OLD, SQL_NEW)


def change_model(db):
    model = db["model"]
    tables = {t["name"]: t for t in model["tables"]}
    qt = tables[T]
    unknown = v52.unknown_references(model)
    qt["refreshPolicy"]["sourceExpression"] = change_query(qt["refreshPolicy"]["sourceExpression"], "refresh policy")
    for p in qt["partitions"]:
        p["source"]["expression"] = change_query(p["source"]["expression"], f"partition {p['name']}")
    changed = {"measures": 0, "columns": 0}
    for t in model["tables"]:
        for kind, items in (("measures", t.get("measures", [])), ("columns", t.get("columns", []))):
            for x in items:
                new = two_decimals(kind[:-1], f"{t['name']}[{x['name']}]", x.get("formatString"))
                if new != x.get("formatString"):
                    x["formatString"] = new
                    changed[kind] += 1
    measures = {m["name"]: m for m in qt["measures"]}
    dynamic = [m for m in qt["measures"] if m.get("formatStringDefinition")]
    old, new, count = DYNAMIC
    if len(dynamic) != count or any(text(m["formatStringDefinition"]["expression"]).count(old) != 1 for m in dynamic):
        sys.exit(f"dynamic formats: {[m['name'] for m in dynamic]}, {count} with {old} once each expected")
    for m in dynamic:
        m["formatStringDefinition"]["expression"] = text(m["formatStringDefinition"]["expression"]).replace(old, new)
    for name, (old, new, count) in TEXTS.items():
        expr = text(measures[name]["expression"])
        if expr.count(old) != count:
            sys.exit(f"[{name}]: {expr.count(old)} occurrences of {old}, {count} expected (not the V58 measure)")
        measures[name]["expression"] = expr.replace(old, new)
    left = sorted({(t["name"], x["name"], f) for t in model["tables"] for x in t.get("measures", [])
                   for e in (x["expression"], (x.get("formatStringDefinition") or {}).get("expression"))
                   for f in NUMBER.findall(text(e)) if f not in ("0.00", "0.00%")})
    if left:
        sys.exit(f"DAX texts still writing other decimals: {left}")
    if v52.unknown_references(model) != unknown:
        sys.exit("the DAX references changed")
    print(f"formats: two decimals for {changed['measures']} measures and {changed['columns']} columns; "
          f"{len(dynamic)} dynamic formats of bars, {len(TEXTS)} DAX texts; Value1 of the query with two decimals "
          f"(refresh policy and {len(qt['partitions'])} partition(s))")


def read_model(zin, src):
    """The model as TMSL: rebuilt from the .pbix, or the DataModelSchema of the .pbit."""
    if "DataModel" in zin.namelist():
        return pbix_model.convert(src)
    return json.loads(zin.read("DataModelSchema").decode("utf-16-le").lstrip("\ufeff"))


# --------------------------------------------------------------------------- report
def find_page(defs, name):
    found = [k.split("/")[1] for k, v in defs.items() if k.endswith("/page.json") and k.count("/") == 2
             and v.get("displayName") == name]
    if len(found) != 1:
        sys.exit(f"{len(found)} pages named {name}")
    return found[0]


def set_props(objects, name, props):
    """Sets properties of the first entry of an object without selector (added when missing)."""
    entries = objects.setdefault(name, [])
    entry = next((e for e in entries if "selector" not in e), None)
    if entry is None:
        entry = {"properties": {}}
        entries.insert(0, entry)
    entry.setdefault("properties", {}).update(props)


def change_report(defs):
    """The Measurements chart: X-axis title, series called Count, legend at the top right."""
    page = find_page(defs, PAGE)
    found = []
    for k, v in defs.items():
        if k.startswith(f"pages/{page}/visuals/") and v.get("visual", {}).get("visualType") == "clusteredColumnChart":
            ys = v["visual"].get("query", {}).get("queryState", {}).get("Y", {}).get("projections", [])
            if [p["field"].get("Measure", {}).get("Property") for p in ys] == [MEASURE]:
                found.append((k, v, ys[0]))
    if len(found) != 1:
        sys.exit(f"{PAGE}: {len(found)} column charts of [{MEASURE}] alone, 1 expected")
    key, doc, proj = found[0]
    if proj.get("displayName") == SERIES:
        sys.exit(f"the Measurements chart already shows {SERIES}: V59 is already applied")
    if proj.get("displayName") != "Measurements":
        sys.exit(f"Measurements chart: series {proj.get('displayName')!r}, 'Measurements' expected (not the V58 chart)")
    proj["displayName"] = proj["nativeQueryRef"] = SERIES
    objects = doc["visual"].setdefault("objects", {})
    set_props(objects, "legend", {"show": lit("true"), "position": lit("'TopRight'"), "showTitle": lit("false")})
    set_props(objects, "categoryAxis", {
        "showAxisTitle": lit("true"), "titleText": lit(f"'{AXIS_TITLE}'"), "titleFontSize": lit("8.5D"),
        "titleColor": {"solid": {"color": lit(f"'{R.MUTED}'")}}})
    name = key.split("/")[3]
    used = [k for k, v in defs.items() if k.startswith("bookmarks/") and name in json.dumps(v)]
    if used:
        sys.exit(f"the Measurements chart is in bookmarks {used}: their state would hide the change")
    problems = restyle.check_capabilities({PAGE: {name: doc}})
    if problems:
        sys.exit(f"Measurements chart, properties unknown to Microsoft's visual catalog: {problems}")
    print(f"{PAGE}: Measurements chart with the X-axis title '{AXIS_TITLE}', series '{SERIES}' and its legend at the "
          "top right (checked against Microsoft's visual catalog)")


# --------------------------------------------------------------------------- background
def welcome_html(title):
    """What reaches REGION in the Welcome background: the gradient and the title (the kicker above it, outside the
    region, makes Chromium load the Inter font that the renderer checks)."""
    x, y = TITLE_AT
    return (f'<!doctype html><html><head><meta charset="utf-8">{R.FONTS}<style>{R.CSS}{R.HOME_CSS}</style></head>'
            f'<body><div class="bg"></div><div class="kick" style="left:64px;top:98px">Quality</div>'
            f'<div class="h" style="left:{x}px;top:{y}px">{html.escape(title)}</div></body></html>')


def change_background(zin, defs):
    page = find_page(defs, WELCOME)
    item = v52.background_item(defs, page)
    users = [k for k in defs if k.endswith("/page.json") and f'"{item}"' in json.dumps(defs[k])]
    if len(users) != 1:
        sys.exit(f"background {item} is used by {len(users)} pages")
    image = Image.open(io.BytesIO(zin.read(f"Report/StaticResources/RegisteredResources/{item}")))
    if image.size != (2 * R.W, 2 * R.H) or image.mode != "RGB":
        sys.exit(f"{item}: {image.size} {image.mode}, a {2 * R.W} x {2 * R.H} RGB background expected")
    drawn = v55.render({"old": welcome_html(OLD_TITLE), "new": welcome_html(NEW_TITLE)})
    box = tuple(2 * v for v in REGION)
    gap = max(max(px) for px in ImageChops.difference(image.crop(box), drawn["old"].crop(box)).getdata())
    if gap > 3:
        new_gap = max(max(px) for px in ImageChops.difference(image.crop(box), drawn["new"].crop(box)).getdata())
        if new_gap <= 3:
            sys.exit(f"{item}: the Welcome title is already '{NEW_TITLE}': V59 is already applied")
        sys.exit(f"{item}: the title line differs from the drawing of '{OLD_TITLE}' by {gap} (3 at most)")
    ink = drawn["new"].crop(box).convert("L").point(lambda v: 255 if v < 128 else 0).getbbox()
    if not ink or ink[2] > box[2] - box[0] - 8:
        sys.exit(f"the new title does not fit the title line: {ink}")
    before = image.copy()
    image.paste(drawn["new"].crop(box), box[:2])
    changed = ImageChops.difference(before, image).getbbox()
    if not changed or not (box[0] <= changed[0] and box[1] <= changed[1] and changed[2] <= box[2]
                           and changed[3] <= box[3]):
        sys.exit(f"{item}: changed area {changed}, outside {box}")
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    print(f"{WELCOME}: title '{NEW_TITLE}' drawn in {item} (drawing of the old title matched within {gap})")
    return {item: out.getvalue()}


# --------------------------------------------------------------------------- package
def main(src, dst):
    catalog = os.environ.get("PBI_VISUAL_SCHEMA_DIR", "")
    if not pathlib.Path(catalog, "capabilities.json").is_file():
        sys.exit("PBI_VISUAL_SCHEMA_DIR: the data folder of @microsoft/powerbi-core-visual-schema is needed")
    with zipfile.ZipFile(src) as zin, tempfile.TemporaryDirectory() as tmp:
        db = read_model(zin, src)
        change_model(db)
        model_path, schema_path = pathlib.Path(tmp, "model.json"), pathlib.Path(tmp, "DataModelSchema")
        model_path.write_text(json.dumps(db, ensure_ascii=False), encoding="utf-8")
        schema = v52.tom_schema(model_path, schema_path)
        defs = pkg.definitions(zin)
        change_report(defs)
        images = change_background(zin, defs)
        pkg.check_fields(defs, schema)
        diagram = json.loads(zin.read("DiagramLayout").decode("utf-16-le").lstrip("\ufeff"))
        pkg.write_template(zin, defs, images, tuple(images), dst, schema_path, diagram)
    print(f"written: {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
