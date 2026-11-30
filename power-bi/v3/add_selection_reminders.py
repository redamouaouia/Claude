"""Plant visual management dashboard V21: the More filters panel reminds the selection of each of its filters
(client request of 30/11/2026).

Usage:  python add_selection_reminders.py <V20 .pbix saved by Power BI Desktop> [settings.json] [--range START END]

Under each slicer of the More filters panel, a line "Selected: A, B, C +2": the values chosen in that filter (the first
three, cut at 20 characters, then the number of the others), empty when the filter has no selection (measures
"Selection ..." of filters_model.py). The lines open and close with the panel (its "More filters open / closed"
bookmarks); the slicers are spread out to make room for them, and Reset / Close move down under the last line. The rest
of the report is kept. The model gets the measures of the reminders, so the output is a template:
out/Plant visual management dashboard V21.pbit (data reloaded on opening).
"""
import argparse
import json
import pathlib
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import add_period_filter as PF  # noqa: E402  (page titles)
import add_reaction_limits as A  # noqa: E402  (new names, checks)
import apply_design_a as AD  # noqa: E402  (panel visuals)
import filters_model as fm  # noqa: E402
import pbit_package as pkg  # noqa: E402
import period_model as pm  # noqa: E402
import restyle as R  # noqa: E402
from restyle import B, C, I, N, P, S, SEL  # noqa: E402
from update_filters import bookmarks_of, is_slicer, slicer_field, visuals  # noqa: E402

bt = pm.bt
OUT_NAME = "Plant visual management dashboard V21"
PANEL_PAGES = ("overview", "chars", "rl", "cpk", "trend", "fails")  # pages with a More filters panel
SLICER_H = 54  # panel slicers: header and drop-down
GAP = 2  # between a slicer and its reminder
LINE_H = 30  # reminder: two lines of 8.5 pt
AFTER = 8  # between a reminder and the next slicer
BUTTONS_GAP = 12  # between the last reminder and Reset / Close
REMINDER_COLOUR = "#B85410"  # Fail orange darkened for small text on white (contrast 4.9:1)


def reminder(schema, rect, measure, z):
    """Line of text given by a measure: an action button without action (buttons show a measure), white on the white
    panel. Its 1 px border stays drawn, in white: Desktop does not draw the text of a button whose border is off
    (restyle.button_objects)."""
    x, y, w, h = rect
    o = R.button_objects(fill=R.WHITE)
    o["text"] = [SEL({"show": B(True), "text": R.measure_expr(measure), "fontColor": C(REMINDER_COLOUR),
                      "fontSize": N(8.5), "fontFamily": S("Segoe UI"), "horizontalAlignment": S("left"),
                      "verticalAlignment": S("top"), "topMargin": I(0), "bottomMargin": I(0), "leftMargin": I(2),
                      "rightMargin": I(2)}, R.DEFAULT)]
    return {"$schema": schema, "name": A.new_name(),
            "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
            "visual": {"visualType": "actionButton", "objects": o,
                       "visualContainerObjects": R.vco_plain({"visualLink": [P(show=B(False))]}),
                       "drillFilterOtherVisuals": True},
            "isHidden": True}


def panel_bookmarks(defs, pid, key):
    found = {}
    for b in bookmarks_of(defs, pid):
        for state in ("open", "closed"):
            if b["displayName"].endswith(f"More filters {state}"):
                found.setdefault(state, []).append(b)
    if sorted(found) != ["closed", "open"] or any(len(found[s]) != 1 for s in found):
        sys.exit(f"page {key}: More filters bookmarks {({s: len(b) for s, b in found.items()})} (one open, one closed)")
    return found["open"][0], found["closed"][0]


def show_with_panel(bookmark, pid, v, hidden):
    """The visual follows the panel: shown by "open", hidden by "closed"."""
    entry = {"visualType": v["visual"]["visualType"], "objects": {}}
    if hidden:
        entry["display"] = {"mode": "hidden"}
    bookmark["explorationState"]["sections"][pid]["visualContainers"][v["name"]] = {"singleVisual": entry}
    bookmark.setdefault("options", {}).setdefault("targetVisualNames", []).append(v["name"])


def add_reminders(defs, pid, key):
    vis = visuals(defs, pid)
    slicers = sorted((v for v in vis if AD.is_panel(v) and is_slicer(v)), key=lambda v: v["position"]["y"])
    if not slicers:
        sys.exit(f"page {key}: no More filters panel")
    top = slicers[0]["position"]["y"]
    old_buttons_y = slicers[-1]["position"]["y"] + slicers[-1]["position"]["height"]
    buttons = [v for v in vis if AD.is_panel(v) and not is_slicer(v) and old_buttons_y < v["position"]["y"] < 400]
    if len(buttons) != 3:  # Reset, look and hotspot of Close
        sys.exit(f"page {key}: {len(buttons)} panel buttons under the slicers (Reset and Close expected)")
    opened, closed = panel_bookmarks(defs, pid, key)
    targets = set(opened["options"]["targetVisualNames"]) & set(closed["options"]["targetVisualNames"])
    background = [v for v in vis if AD.is_panel(v) and v["position"]["x"] == 980 and v["position"]["height"] >= 700]
    if len(background) != 1:
        sys.exit(f"page {key}: {len(background)} backgrounds of the More filters panel (one expected)")
    used = {v["position"]["z"] for v in vis}
    z = background[0]["position"]["z"]  # reminders just above the panel background, under the slicers' drop-downs
    pitch = SLICER_H + GAP + LINE_H + AFTER
    lines = []
    for i, s in enumerate(slicers):
        if s["name"] not in targets:
            sys.exit(f"page {key}: slicer {s['name']} is not in the More filters bookmarks")
        entity, column = slicer_field(s)
        ref = f"'{entity}'[{column}]"
        if ref not in fm.SELECTION:
            sys.exit(f"page {key}: no reminder measure for {ref}")
        p = s["position"]
        p["y"] = top + i * pitch
        while z in used:
            z += 1
        used.add(z)
        r = reminder(s["$schema"], (p["x"], p["y"] + SLICER_H + GAP, p["width"], LINE_H), fm.SELECTION[ref], z)
        defs[f"pages/{pid}/visuals/{r['name']}/visual.json"] = r
        show_with_panel(opened, pid, r, hidden=False)
        show_with_panel(closed, pid, r, hidden=True)
        lines.append(f"{column} -> [{fm.SELECTION[ref]}]")
    buttons_y = top + (len(slicers) - 1) * pitch + SLICER_H + GAP + LINE_H + BUTTONS_GAP
    for v in buttons:
        v["position"]["y"] = buttons_y
    return lines, buttons_y


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pbix", help="V20 .pbix saved by Power BI Desktop (PBIR format)")
    ap.add_argument("settings", nargs="?", default=str(HERE.parent / "v2" / "databricks.local.json"))
    ap.add_argument("--range", nargs=2, metavar=("START", "END"), help="RangeStart RangeEnd, as YYYY-MM-DD")
    args = ap.parse_args()

    zin = zipfile.ZipFile(args.pbix)
    defs = pkg.definitions(zin)
    meta = defs["pages/pages.json"]
    keys = {PF.TITLES[defs[f"pages/{p}/page.json"]["displayName"]]: p for p in meta["pageOrder"]}
    if any(f'"Property": "{m}"' in json.dumps(v) for k, v in defs.items() if "/visuals/" in k
           for m in fm.SELECTION.values()):
        sys.exit("this report already has the selection reminders")

    for key in PANEL_PAGES:
        lines, buttons_y = add_reminders(defs, keys[key], key)
        print(f"{key:9s} {'; '.join(lines)}; Reset / Close at y {buttons_y}")

    problems = A.checks(defs, meta["pageOrder"])
    if problems:
        print("\n".join(problems))
        sys.exit("report check failed")
    print(f"report checks: OK ({sum(1 for k in defs if '/visuals/' in k)} visuals)")

    settings = json.loads(pathlib.Path(args.settings).read_text())
    if args.range:
        settings["range_start"], settings["range_end"] = args.range
    work = HERE / "out" / "v21"
    work.mkdir(parents=True, exist_ok=True)
    model_json = bt.model_schema(pm.write_model(work, settings), work / "DataModelSchema.json")
    pkg.check_fields(defs, model_json)
    dst = HERE / "out" / f"{OUT_NAME}.pbit"
    pkg.write_template(zin, defs, {}, [], dst, work / "DataModelSchema.json", bt.diagram_layout(model_json))
    print(f"written {dst} ({dst.stat().st_size:,} bytes), range {settings['range_start']} .. {settings['range_end']}")


if __name__ == "__main__":
    main()
