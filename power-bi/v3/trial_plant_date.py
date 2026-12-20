"""V55: Plant and Date filters on the four Trial synthesis pages (UAT feedback of lot 2, requests 2 and 3: "Add Plant
Filter" and "Add date Filter", all tabs).

On Trial Overview, Summary Statistics, Trend Analyses and Histogram / Sigma Diagram, the filter row gets six wells, in
the order of the Series production pages: Plant, Inspection plan, Test name, Characteristic, Run #, Date, then More
filters. The Plant well starts and the Date well ends where they do on the Series production pages.
- Report: the four slicers of the row move into their new wells; a Plant slicer (dropdown) and a Date slicer (between
  two dates) are added, with the format of the Plant and Date slicers of the Series production pages. They are synced
  between the four Trial pages only (groups "Trial Plant" and "Trial Date"), as the other Trial filters.
- Model: the recap of the More filters panel ([Other Filters 5]) lists Plant and Date with the other filters of the
  row, instead of Period. These pages have no period buttons: the line "Selected dates · first – last" only gave the
  dates of the values found, and was read as a date filter that could not be changed (UAT request 1).
- Backgrounds: the filter row is drawn again with the CSS of design_r.py, in the band of the wells only. The script
  first draws the former row the same way and checks that it matches the image.

The More filters panel, its bookmarks (they only target the panel) and the Reset button (Clear all slicers) do not
change.

Built from the user's .pbix (pbix_model.py rebuilds its model).

Usage (python of the venv that has pbixray and Pillow, the .NET 8 SDK for tools/tmdl2json, Chromium for
tools/render_backgrounds.js, and access to Google Fonts):
    python3 -I trial_plant_date.py <user .pbix> <output .pbit>
"""
import copy
import io
import json
import pathlib
import secrets
import subprocess
import sys
import tempfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cpk_goal_from_method as v52  # noqa: E402  (helpers: unknown_references, tom_schema, panel_filters...)
import design as D  # noqa: E402
import design_r as R  # noqa: E402
import pbit_package as pkg  # noqa: E402
import pbix_model  # noqa: E402
from PIL import Image, ImageChops  # noqa: E402

T = "Quality Tracker"
ROW = [  # the filter row of the Trial pages (V55), left to right: (column, sync group, name of its well)
    ("Plant", "Trial Plant", "Plant"),
    ("Part", "Trial Inspection plan", "Inspection plan"),
    ("Process Name", "Trial Test name", "Test name"),
    ("Characteristic", "Trial Characteristic", "Characteristic"),
    ("Run Number", "Trial Run #", "Run #"),
    ("Date", "Trial Date", "Date"),
]
ADDED = {"Plant": "Plant", "Date": "Date"}  # new slicer: sync group of the Series production slicer it copies
PLANT_W = 100  # well of Plant (three-letter codes); Date: R.DATE_W, as on the Series production pages
ROW_END = R.X1 - R.MORE_W - R.TS_GAP  # the wells end 10 px before More filters
BAND = tuple(2 * v for v in (R.X0, R.FILTER_Y, ROW_END, R.FILTER_Y + R.FILTER_H))  # the wells, in 2x backgrounds
RECAP = "Other Filters 5"
OLD_RECAP = ("IF(\n\tSELECTEDVALUE('Filter List'[Filter]) IN { \"Inspection plan\", \"Test name\", \"Characteristic\", "
             "\"Run #\", \"Period\" },\n\t[Filter Selection]\n)")
NEW_RECAP = ("IF(\n\tSELECTEDVALUE('Filter List'[Filter]) IN { \"Plant\", \"Inspection plan\", \"Test name\", "
             "\"Characteristic\", \"Run #\", \"Date\" },\n\t[Filter Selection]\n)")
RECAP_DESCRIPTION = ("Recap of the More filters panel of the Trial synthesis pages: [Filter Selection] for the filters "
                     "of the filter row (Plant, Inspection plan, Test name, Characteristic, Run #, Date); the filters "
                     "of the panel have their reminder under their slicer.")


def text(e):
    return "\n".join(e) if isinstance(e, list) else e


def row_slots():
    """x / width of the six wells (V55): Plant and Date fixed, the four others share the rest with the weights of
    D.TS_SLICERS, gaps of R.TS_GAP."""
    weights = {field: w for field, _, w in D.TS_SLICERS}
    if set(weights) != {field for field, _, _ in ROW} - set(ADDED):
        sys.exit(f"D.TS_SLICERS is not the row of V54: {D.TS_SLICERS}")
    free = ROW_END - R.X0 - R.TS_GAP * (len(ROW) - 1) - PLANT_W - R.DATE_W
    total = sum(weights.values())
    out, x = [], R.X0
    for field, _, _ in ROW:
        width = {"Plant": PLANT_W, "Date": R.DATE_W}.get(field) or round(free * weights[field] / total, 1)
        out.append((round(x, 1), width))
        x += width + R.TS_GAP
    if abs(out[-1][0] + out[-1][1] - ROW_END) > 0.15:
        sys.exit(f"the wells end at {out[-1][0] + out[-1][1]}, not {ROW_END}")
    return out


# --------------------------------------------------------------------------- model
def change_model(db):
    model = db["model"]
    qt = next(t for t in model["tables"] if t["name"] == T)
    recap = next((m for m in qt["measures"] if m["name"] == RECAP), None)
    if recap is None:
        sys.exit(f"[{RECAP}] is missing")
    if text(recap["expression"]).strip() == NEW_RECAP:
        sys.exit(f"[{RECAP}] already lists Plant and Date: V55 is already applied")
    if text(recap["expression"]).strip() != OLD_RECAP:
        sys.exit(f"[{RECAP}] is not the one of V54: {text(recap['expression'])}")
    filters = next(t for t in model["tables"] if t["name"] == "Filter List")
    rows = text(filters["partitions"][0]["source"]["expression"])
    selection = text(next(m for m in qt["measures"] if m["name"] == "Filter Selection")["expression"])
    for name in ("Plant", "Date"):
        if f'{{"{name}", ' not in rows or f'\t"{name}",\n' not in selection:
            sys.exit(f"'Filter List' or [Filter Selection] has no row {name}")
    unknown = v52.unknown_references(model)
    recap["expression"] = NEW_RECAP
    recap["description"] = RECAP_DESCRIPTION
    broken = sorted(v52.unknown_references(model) - unknown)
    if broken:
        sys.exit(f"DAX referring to columns or measures that do not exist: {broken}")
    print(f"measure: [{RECAP}] lists Plant and Date instead of Period")


# --------------------------------------------------------------------------- report
def row_slicers(defs, page):
    """{sync group: (key, doc)} of the visible slicers of a page (not the 4 px copies that keep the panel synced)."""
    out = {}
    for key, doc in defs.items():
        if key.startswith(f"pages/{page}/visuals/") and key.endswith("/visual.json") \
                and doc.get("visual", {}).get("visualType") == "slicer" and doc["position"].get("height", 0) > 10 \
                and not doc.get("isHidden"):
            group = doc["visual"].get("syncGroup", {}).get("groupName")
            if group in out:
                sys.exit(f"page {page}: two visible slicers in the sync group {group}")
            out[group] = (key, doc)
    return out


def trial_pages(defs):
    pages = [p for p in defs["pages/pages.json"]["pageOrder"] if "Trial Inspection plan" in row_slicers(defs, p)]
    names = [defs[f"pages/{p}/page.json"]["displayName"] for p in pages]
    if len(pages) != 4:
        sys.exit(f"expected the four Trial synthesis pages, found {names}")
    for p in pages:
        taken = set(row_slicers(defs, p)) & {group for field, group, _ in ROW if field in ADDED}
        if taken:
            sys.exit(f"page {p} already has the slicers {sorted(taken)}: V55 is already applied")
    return pages


def templates(defs):
    """The Plant and Date slicers of the first Series production page that has both."""
    for p in defs["pages/pages.json"]["pageOrder"]:
        found = row_slicers(defs, p)
        if all(group in found for group in ADDED.values()):
            print(f"Plant and Date slicers copied from {defs[f'pages/{p}/page.json']['displayName']}")
            return {field: found[group][1] for field, group in ADDED.items()}
    sys.exit("no page has the Plant and Date slicers of the Series production pages")


def new_slicer(template, page, group, rect, z, tab):
    doc = copy.deepcopy(template)
    doc["name"] = secrets.token_hex(10)
    doc.pop("filterConfig", None)  # Series production: Plant lists the plants of the period ([In Period] = 1)
    doc.pop("parentGroupName", None)
    for o in doc["visual"]["objects"].get("general", []):
        o["properties"].pop("filter", None)  # no saved selection
    doc["visual"]["syncGroup"] = {"groupName": group, "fieldChanges": True, "filterChanges": True}
    x, y, w, h = rect
    doc["position"] = {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": tab}
    return f"pages/{page}/visuals/{doc['name']}/visual.json", doc


def change_page(defs, page, models):
    found = row_slicers(defs, page)
    old = R.ts_slots()[:4]
    new = row_slots()
    moved = [(field, group) for field, group, _ in ROW if field not in ADDED]
    for (field, group), (x, w) in zip(moved, old):
        if group not in found:
            sys.exit(f"page {page}: no slicer in the sync group {group}")
        pos = found[group][1]["position"]
        sx, sy, sw, sh = R.slicer_rect(x, w)
        if abs(pos["x"] - sx) > 0.6 or abs(pos["width"] - sw) > 0.6 or abs(pos["y"] - sy) > 0.6 \
                or abs(pos["height"] - sh) > 0.6:
            sys.exit(f"page {page}: slicer {group} at {pos}, not in its V54 well {(sx, sy, sw, sh)}")
    visuals = [doc["position"] for key, doc in defs.items() if key.startswith(f"pages/{page}/visuals/")]
    zs, tabs = {pos.get("z") for pos in visuals}, {pos.get("tabOrder") for pos in visuals}
    for (field, group, _), (x, w) in zip(ROW, new):
        rect = R.slicer_rect(x, w)
        if field in ADDED:
            near = found["Trial Inspection plan" if field == "Plant" else "Trial Run #"][1]["position"]
            step = -500 if field == "Plant" else 500
            z, tab = near["z"] + step, near["tabOrder"] + step
            if z in zs or tab in tabs:
                sys.exit(f"page {page}: z or tab order {z}, {tab} already used")
            key, doc = new_slicer(models[field], page, group, rect, z, tab)
            defs[key] = doc
        else:
            pos = found[group][1]["position"]
            pos["x"], pos["width"] = rect[0], rect[2]
    print(f"page {defs[f'pages/{page}/page.json']['displayName']}: "
          + ", ".join(f"{label} {round(w - 10, 1)} px" for (_, _, label), (_, w) in zip(ROW, new)))


def check_panel(defs, pages):
    """The bookmarks of the Trial pages (More filters open / closed) must only target the visuals of the panel, and
    the panel must stay above the filter row (it opens over the Date slicer)."""
    for p in pages:
        row = {doc["name"]: doc["position"]["z"] for _, doc in row_slicers(defs, p).values()}
        panel = set()
        for key, doc in defs.items():
            if key.endswith(".bookmark.json") and doc.get("explorationState", {}).get("activeSection") == p:
                options = doc.get("options", {})
                if not options.get("applyOnlyToTargetVisuals") or set(row) & set(options.get("targetVisualNames", [])):
                    sys.exit(f"bookmark {doc.get('displayName')} also changes the filter row")
                panel |= set(options["targetVisualNames"])
        z = [doc["position"]["z"] for key, doc in defs.items() if key.startswith(f"pages/{p}/visuals/")
             and doc.get("name") in panel]
        if not z or min(z) <= max(row.values()):
            sys.exit(f"page {p}: the More filters panel is not above the filter row")


def change_report(defs):
    pages = trial_pages(defs)
    models = templates(defs)
    for p in pages:
        change_page(defs, p, models)
    check_panel(defs, pages)
    return pages


# --------------------------------------------------------------------------- backgrounds
def row_html(wells, count):
    """The page background of design_r.py with only what reaches the band of the wells: gradient, arcs, rail
    (its shadow), wells and More filters."""
    deco = (f'<svg class="abs" style="left:0;top:0" width="{R.W}" height="{R.H}">'
            f'{R.arcs(1210, -30, [70, 96, 122, 148, 174], 190, 300, "#9AA8C0", .5, 1)}</svg>')
    boxes = "".join(f'<div class="well" style="left:{x}px;top:{R.FILTER_Y}px;width:{w}px;height:{R.FILTER_H}px">'
                    f'<b>{label}</b></div>' for x, w, label in wells)
    left, top, width, height = v52.PILL
    pill = (f'<div class="raised" style="left:{left}px;top:{top}px;width:{width}px;height:{height}px">'
            f'{D.icon("clear", 14, R.NAVY, 1.7)}<span>More filters</span><i>{count}</i></div>')
    rx, ry, rw, rh = R.RAIL_BOX
    rail = f'<div class="rail" style="left:{rx}px;top:{ry}px;width:{rw}px;height:{rh}px"></div>'
    return (f'<!doctype html><html><head><meta charset="utf-8">{R.FONTS}<style>{R.CSS}</style></head><body>'
            f'<div class="bg"></div>{deco}{boxes}{pill}{rail}</body></html>')


def render(pages):
    """{name: 2x image} of HTML pages, with Chromium and the fonts of Google Fonts."""
    with tempfile.TemporaryDirectory() as tmp:
        args = []
        for name, content in pages.items():
            path = pathlib.Path(tmp, f"{name}.html")
            path.write_text(content, encoding="utf-8")
            args += [str(path), str(path.with_suffix(".png"))]
        run = subprocess.run(["node", str(HERE / "tools" / "render_backgrounds.js"), *args], capture_output=True,
                             text=True)
        if run.returncode != 0 or run.stdout.count("Inter 600") != len(pages):
            sys.exit(f"drawing failed (Chromium, or the Inter font of Google Fonts):\n{run.stdout}{run.stderr[-2000:]}")
        return {name: Image.open(pathlib.Path(tmp, f"{name}.png")).convert("RGB") for name in pages}


def change_backgrounds(zin, defs, pages):
    """New background images ({name: PNG}): the band of the wells drawn again with the six wells of V55."""
    counts = v52.panel_filters(defs)
    old_wells = [(x, w, label) for (x, w), (_, label, _) in zip(R.ts_slots(), D.TS_SLICERS)]
    new_wells = [(x, w, label) for (x, w), (_, _, label) in zip(row_slots(), ROW)]
    drawn = render({f"{kind}{n}": row_html(wells, n) for n in {counts.get(p, 0) for p in pages}
                    for kind, wells in (("old", old_wells), ("new", new_wells))})
    images = {}
    for p in pages:
        item = v52.background_item(defs, p)
        users = [k for k in defs if k.endswith("/page.json") and f'"{item}"' in json.dumps(defs[k])]
        if len(users) != 1:
            sys.exit(f"background {item} of page {p} is used by {len(users)} pages")
        image = Image.open(io.BytesIO(zin.read(f"Report/StaticResources/RegisteredResources/{item}")))
        if image.size != (2560, 1440) or image.mode != "RGB":
            sys.exit(f"{item}: {image.size} {image.mode}, a 2560 x 1440 RGB background expected")
        before = image.copy()
        n = counts.get(p, 0)
        gap = max(max(px) for px in ImageChops.difference(image.crop(BAND), drawn[f"old{n}"].crop(BAND)).getdata())
        if gap > 2:
            sys.exit(f"{item}: the filter row of the image differs from its drawing by {gap} (2 at most)")
        image.paste(drawn[f"new{n}"].crop(BAND), BAND[:2])
        changed = ImageChops.difference(before, image).getbbox()
        if not changed or not (BAND[0] <= changed[0] and BAND[1] <= changed[1] and changed[2] <= BAND[2]
                               and changed[3] <= BAND[3]):
            sys.exit(f"{item}: changed area {changed}, outside the filter row {BAND}")
        out = io.BytesIO()
        image.save(out, "PNG", optimize=True)
        images[item] = out.getvalue()
        print(f"page {defs[f'pages/{p}/page.json']['displayName']}: filter row drawn again in {item} "
              f"(former row matched within {gap})")
    return images


def main(src, dst):
    db = pbix_model.convert(src)
    change_model(db)
    with zipfile.ZipFile(src) as zin, tempfile.TemporaryDirectory() as tmp:
        model_path, schema_path = pathlib.Path(tmp, "model.json"), pathlib.Path(tmp, "DataModelSchema")
        model_path.write_text(json.dumps(db, ensure_ascii=False), encoding="utf-8")
        schema = v52.tom_schema(model_path, schema_path)
        defs = pkg.definitions(zin)
        pages = change_report(defs)
        images = change_backgrounds(zin, defs, pages)
        pkg.check_fields(defs, schema)
        diagram = json.loads(zin.read("DiagramLayout").decode("utf-16-le").lstrip("\ufeff"))
        pkg.write_template(zin, defs, images, tuple(images), dst, schema_path, diagram)
    print(f"written: {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
