"""V56: new layout of Trial Overview (UAT feedback of lot 2, request 4: "Change Visual, see Req 2", the client's
mock-up).

- Pass & Fail takes the whole left column under the key figures (278 to 706 px instead of 484 to 706): its table
  shows about 13 rows instead of 5.
- Conformity rate per coquille moves into the right column, above Part traceability per coquille, with the same
  height as before.
- Part traceability per coquille keeps only its Measurements chart (values per coquille), over the width of the
  card, with the column spacing of the Conformity chart above it. The Mean and StDev charts per coquille are removed
  from the page; their measures stay in the model.

Report: positions of the Pass & Fail table and switch, of the Conformity chart and of the Measurements chart; the
Mean and StDev charts and their interactions are removed. Background: the part under the key figures is drawn again
with the CSS of design_r.py. The script first draws the V55 layout the same way and checks that it matches the image.

The model does not change: the input is the user's .pbix (pbix_model.py rebuilds its model, checked by TOM) or the
V55 template (.pbit, its model as is).

Usage (python of the venv that has pbixray and Pillow, the .NET 8 SDK for tools/tmdl2json with a .pbix, Chromium for
tools/render_backgrounds.js, and access to Google Fonts):
    python3 -I trial_overview_layout.py <V55 .pbix or .pbit> <output .pbit>
"""
import html
import io
import json
import pathlib
import sys
import tempfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cpk_goal_from_method as v52  # noqa: E402  (helpers: tom_schema, background_item)
import design_r as R  # noqa: E402
import pbit_package as pkg  # noqa: E402
import pbix_model  # noqa: E402
import trial_plant_date as v55  # noqa: E402  (helper: render)
from PIL import Image, ImageChops  # noqa: E402

T = "Quality Tracker"
PAGE = "Trial Overview"
GAP, HEAD = 16, 58  # gap between cards; title, subtitle and switch of Pass & Fail, drawn above its table
KPI_W0, KPI = 360, (142, 120)  # key figures: width of the first card (donut), top and height of the row
V55 = {"conf": (R.X0, 278, 1078, 190), "pf": (R.X0, 484, 420, 222), "h03": (622, 484, 642, 222)}
V56 = {"conf": (622, 278, 642, 190), "pf": (R.X0, 278, 420, 428), "h03": (622, 484, 642, 222)}
CELLS = {"v55": ["Mean", "StDev", "Measurements"], "v56": ["Measurements"]}  # the cells of Part traceability
REGION = (172, 270, R.W, R.H)  # what is drawn again: right of the rail, under the key figures (Power BI px)
VISUALS = {  # key: (visual type, a field it shows)
    "table": ("tableEx", "TS NOK %"),
    "switch": ("advancedSlicerVisual", "Trial Breakdown"),
    "conf": ("columnChart", "TS Coquille OK %"),
    "count": ("clusteredColumnChart", "TS Coquille Values"),
    "mean": ("clusteredColumnChart", "TS Coquille Mean"),
    "sigma": ("clusteredColumnChart", "TS Coquille StDev"),
    "subject": ("cardVisual", "TS Coquille Subject"),
}
REMOVED = ("mean", "sigma")
INNER_PADDING = "14L"  # columns of the Measurements chart: as the Conformity chart above it


# --------------------------------------------------------------------------- geometry
def switch_rect(pf):
    """The Test name / Characteristic switch: its track top right of the Pass & Fail card, the slicer 3 px in."""
    x, y, w, _ = pf
    return (x + w - 16 - 200 + 3, y + 14 + 3, 200 - 6, 30 - 6)


def cells(h03, labels):
    """The cells of Part traceability per coquille, under its title and subject line: (x, y, w, h, label)."""
    x, y, w, h = h03
    n = len(labels)
    cw = round((w - 24 - 10 * (n - 1)) / n, 1)
    return [(round(x + 12 + i * (cw + 10), 1), y + 48, cw, h - 48 - 8, label) for i, label in enumerate(labels)]


def layout(cards, labels):
    """Report positions (x, y, w, h) of the visuals for a layout."""
    pf, conf = cards["pf"], cards["conf"]
    cx, cy, cw, ch, _ = cells(cards["h03"], labels)[labels.index("Measurements")]
    return {"table": (pf[0], pf[1] + HEAD, pf[2], pf[3] - HEAD), "switch": switch_rect(pf), "conf": conf,
            "count": (cx + 4, cy + 16, round(cw - 8, 1), ch - 18)}


# --------------------------------------------------------------------------- report
def fields(doc):
    return json.dumps(doc.get("visual", {}).get("query", {}))


def find_visuals(defs):
    pages = [p for p in defs["pages/pages.json"]["pageOrder"] if defs[f"pages/{p}/page.json"]["displayName"] == PAGE]
    if len(pages) != 1:
        sys.exit(f"expected one page {PAGE}, found {len(pages)}")
    page = pages[0]
    found = {}
    for key, doc in defs.items():
        if not (key.startswith(f"pages/{page}/visuals/") and key.endswith("/visual.json")):
            continue
        for name, (kind, field) in VISUALS.items():
            if doc.get("visual", {}).get("visualType") == kind and f'"{field}"' in fields(doc):
                if name in found:
                    sys.exit(f"{PAGE}: two visuals for {name}")
                found[name] = (key, doc)
    missing = sorted(set(VISUALS) - set(found))
    if missing:
        sys.exit(f"{PAGE}: no visual for {missing}: V56 is already applied, or the page is not the one of V55")
    return page, found


def check_at(name, doc, rect):
    pos = doc["position"]
    if any(abs(pos[k] - v) > 0.6 for k, v in zip(("x", "y", "width", "height"), rect, strict=True)):
        sys.exit(f"{PAGE}: {name} at {pos}, not at its V55 place {rect}")


def change_report(defs):
    page, found = find_visuals(defs)
    before, after = layout(V55, CELLS["v55"]), layout(V56, CELLS["v56"])
    for name, rect in before.items():
        check_at(name, found[name][1], rect)
    check_at("subject", found["subject"][1], (638, 510, 610, 22))
    for name, rect in after.items():
        pos = found[name][1]["position"]
        pos["x"], pos["y"], pos["width"], pos["height"] = rect
    axis = found["count"][1]["visual"]["objects"]["categoryAxis"][0]["properties"]
    axis["innerPadding"] = {"expr": {"Literal": {"Value": INNER_PADDING}}}
    gone = {found[name][1]["name"] for name in REMOVED}
    for name in REMOVED:
        folder = found[name][0].rsplit("/", 1)[0] + "/"
        for key in [k for k in defs if k.startswith(folder)]:
            del defs[key]
    page_doc = defs[f"pages/{page}/page.json"]
    interactions = page_doc.get("visualInteractions", [])
    page_doc["visualInteractions"] = [i for i in interactions if not {i.get("source"), i.get("target")} & gone]
    left = [k for k, d in defs.items() if any(g in json.dumps(d) for g in gone)]
    if left:
        sys.exit(f"the removed charts are still referred to in {left}")
    print(f"{PAGE}: Pass & Fail {after['table'][3]} px high, Conformity per coquille on the right, Measurements "
          f"{after['count'][2]} px wide; Mean and StDev charts removed "
          f"({len(interactions) - len(page_doc['visualInteractions'])} interactions)")
    return page


# --------------------------------------------------------------------------- background
def card(rect):
    x, y, w, h = rect
    return f'<div class="card" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px"></div>'


def page_html(cards, labels):
    """What reaches REGION in the background of design_r.py: gradient, key figure cards and rail (their shadows),
    the three cards, the head of Pass & Fail (title, subtitle, track of the switch), the title and the cells of Part
    traceability per coquille."""
    kw = (R.X1 - R.X0 - KPI_W0 - 3 * GAP) / 3
    kpis = [(R.X0, *KPI[:1], KPI_W0, KPI[1])] + [(round(R.X0 + KPI_W0 + GAP + i * (kw + GAP), 2), KPI[0],
                                                   round(kw, 2), KPI[1]) for i in range(3)]
    px, py, _, _ = cards["pf"]
    sx, sy, sw, sh = switch_rect(cards["pf"])
    art = (f'<div class="h03" style="left:{px + 18}px;top:{py + 13}px">Pass &amp; Fail'
           f'<span>OK / NOK share · worst first</span></div>'
           f'<div class="well" style="left:{sx - 3}px;top:{sy - 3}px;width:{sw + 6}px;height:{sh + 6}px;'
           f'border-radius:11px;box-shadow:inset 0 1px 3px rgba(16,40,80,.14), inset 0 -1px 0 rgba(255,255,255,.95)">'
           f'</div>')
    hx, hy, _, _ = cards["h03"]
    art += f'<div class="h03" style="left:{hx + 16}px;top:{hy + 11}px">Part traceability per coquille</div>'
    for cx, cy, cw, ch, label in cells(cards["h03"], labels):
        art += (f'<div class="cell" style="left:{cx}px;top:{cy}px;width:{cw}px;height:{ch}px">'
                f'<b style="top:5px">{html.escape(label)}</b></div>')
    rx, ry, rw, rh = R.RAIL_BOX
    return (f'<!doctype html><html><head><meta charset="utf-8">{R.FONTS}<style>{R.CSS}</style></head><body>'
            f'<div class="bg"></div>{"".join(card(r) for r in kpis + list(cards.values()))}{art}'
            f'<div class="rail" style="left:{rx}px;top:{ry}px;width:{rw}px;height:{rh}px"></div></body></html>')


def change_background(zin, defs, page):
    item = v52.background_item(defs, page)
    users = [k for k in defs if k.endswith("/page.json") and f'"{item}"' in json.dumps(defs[k])]
    if len(users) != 1:
        sys.exit(f"background {item} is used by {len(users)} pages")
    image = Image.open(io.BytesIO(zin.read(f"Report/StaticResources/RegisteredResources/{item}")))
    if image.size != (2 * R.W, 2 * R.H) or image.mode != "RGB":
        sys.exit(f"{item}: {image.size} {image.mode}, a {2 * R.W} x {2 * R.H} RGB background expected")
    drawn = v55.render({"v55": page_html(V55, CELLS["v55"]), "v56": page_html(V56, CELLS["v56"])})
    box = tuple(2 * v for v in REGION)
    gap = max(max(px) for px in ImageChops.difference(image.crop(box), drawn["v55"].crop(box)).getdata())
    if gap > 3:
        sys.exit(f"{item}: the lower part of the image differs from its drawing by {gap} (3 at most)")
    before = image.copy()
    image.paste(drawn["v56"].crop(box), box[:2])
    changed = ImageChops.difference(before, image).getbbox()
    if not changed or not (box[0] <= changed[0] and box[1] <= changed[1] and changed[2] <= box[2]
                           and changed[3] <= box[3]):
        sys.exit(f"{item}: changed area {changed}, outside {box}")
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    print(f"{PAGE}: lower part drawn again in {item} (V55 drawing matched within {gap})")
    return {item: out.getvalue()}


# --------------------------------------------------------------------------- model and package
def model_schema(zin, src, tmp):
    """(DataModelSchema path, its JSON): the model of the .pbix rebuilt and checked by TOM, or that of the .pbit."""
    schema_path = pathlib.Path(tmp, "DataModelSchema")
    if "DataModel" in zin.namelist():
        model_path = pathlib.Path(tmp, "model.json")
        model_path.write_text(json.dumps(pbix_model.convert(src), ensure_ascii=False), encoding="utf-8")
        return schema_path, v52.tom_schema(model_path, schema_path)
    raw = zin.read("DataModelSchema")
    schema_path.write_bytes(raw)
    print("model: the DataModelSchema of the template, as is")
    return schema_path, json.loads(raw.decode("utf-16-le").lstrip("\ufeff"))


def main(src, dst):
    with zipfile.ZipFile(src) as zin, tempfile.TemporaryDirectory() as tmp:
        schema_path, schema = model_schema(zin, src, tmp)
        defs = pkg.definitions(zin)
        page = change_report(defs)
        images = change_background(zin, defs, page)
        pkg.check_fields(defs, schema)
        diagram = json.loads(zin.read("DiagramLayout").decode("utf-16-le").lstrip("\ufeff"))
        pkg.write_template(zin, defs, images, tuple(images), dst, schema_path, diagram)
    print(f"written: {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
