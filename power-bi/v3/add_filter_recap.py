"""Plant visual management dashboard V22: the More filters panel recaps the selection of the other filters (client
request of 30/11/2026: "I choose a plant, I open More filters: I must see the selection of Plant, and so on").

Usage:  python add_filter_recap.py <V21 .pbix or .pbit> [settings.json] [--range START END]

At the bottom of the More filters panel, a table "Other filters | Selection" lists the filters with a selection that
are not in the panel: those of the page bar (Plant, Part, Test, Process, Characteristic, Inspection reason, Date) and
those of the other pages (synced), with their first values (or the dates chosen), and the period, always listed. The
filters of the panel keep their reminder under their slicer (V21). The table opens and closes with the panel (its
"More filters open / closed" bookmarks); Reset and Close move to the bottom of the panel. The model gets the list of
the filters ('Filter List', no relationship) and the measures of the recap (filters_model.py), so the output is a
template: out/Plant visual management dashboard V22.pbit (data reloaded on opening).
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
import filters_model as fm  # noqa: E402
import pbit_package as pkg  # noqa: E402
import period_model as pm  # noqa: E402
import restyle as R  # noqa: E402
from add_selection_reminders import PANEL_PAGES, panel_bookmarks, show_with_panel  # noqa: E402
from restyle import B, C, N, P, S, SEL  # noqa: E402
from update_filters import is_slicer, visuals  # noqa: E402

bt = pm.bt
T = bt.T
OUT_NAME = "Plant visual management dashboard V22"
PANEL_H = 720
BUTTONS_H = 32
BUTTONS_Y = PANEL_H - 16 - BUTTONS_H  # Reset and Close at the bottom of the panel
TABLE_GAP = 22  # between the last reminder and the recap
TABLE_BOTTOM_GAP = 18  # between the recap and Reset / Close
FILTER_W = 96  # columns of the recap; the rest of the panel width goes to the selection
LINE = "#EEF2F7"


def recap_table(schema, rect, measure, z):
    """Table "Other filters | Selection": the rows whose filter has no selection are empty, so hidden."""
    x, y, w, h = rect
    name = {"Column": {"Expression": {"SourceRef": {"Entity": fm.LIST_TABLE}}, "Property": "Filter"}}
    value = {"Measure": {"Expression": {"SourceRef": {"Entity": T}}, "Property": measure}}
    name_ref, value_ref = f"{fm.LIST_TABLE}.Filter", f"{T}.{measure}"
    objects = {
        "columnHeaders": [P(fontColor=C(R.MUTED2), fontSize=N(8.5), fontFamily=S("Segoe UI Semibold"),
                            backColor=C(R.WHITE), wordWrap=B(True), autoSizeColumnWidth=B(False))],
        "values": [P(fontSize=N(9), fontFamily=S("Segoe UI"), fontColorPrimary=C(R.NAVY),
                     fontColorSecondary=C(R.NAVY), backColorPrimary=C(R.WHITE), backColorSecondary=C(R.WHITE),
                     wordWrap=B(True))],
        "grid": [P(gridVertical=B(False), gridHorizontal=B(True), gridHorizontalColor=C(LINE),
                   outlineColor=C(R.WHITE), rowPadding=N(3))],
        "total": [P(totals=B(False))],
        "columnWidth": [SEL({"value": N(FILTER_W)}, {"metadata": name_ref}),
                        SEL({"value": N(w - FILTER_W - 12)}, {"metadata": value_ref})],
        "columnFormatting": [SEL({"styleHeader": B(False), "styleValues": B(True), "fontColor": C(R.MUTED)},
                                 {"metadata": name_ref})],
    }
    return {"$schema": schema, "name": A.new_name(),
            "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
            "visual": {"visualType": "tableEx",
                       "query": {"queryState": {"Values": {"projections": [
                           {"field": name, "queryRef": name_ref, "nativeQueryRef": "Filter",
                            "displayName": "Other filters"},
                           {"field": value, "queryRef": value_ref, "nativeQueryRef": measure,
                            "displayName": "Selection"}]}},
                           "sortDefinition": {"sort": [{"field": name, "direction": "Ascending"}]}},
                       "objects": objects,
                       "visualContainerObjects": R.vco_plain(),
                       "drillFilterOtherVisuals": True},
            "isHidden": True}


def add_recap(defs, pid, key):
    opened, closed = panel_bookmarks(defs, pid, key)
    by_name = {v["name"]: v for v in visuals(defs, pid)}
    panel = [by_name[n] for n in opened["options"]["targetVisualNames"] if n in by_name]
    reminders = [v for v in panel if any(f'"Property": "{m}"' in json.dumps(v["visual"].get("objects", {}))
                                         for m in fm.SELECTION.values())]
    if not reminders:
        sys.exit(f"page {key}: no selection reminders in the panel (run add_selection_reminders.py first)")
    backgrounds = [v for v in panel if v["position"]["x"] == 980 and v["position"]["height"] >= PANEL_H - 20]
    if len(backgrounds) != 1:
        sys.exit(f"page {key}: {len(backgrounds)} backgrounds of the More filters panel (one expected)")
    bottom = max(v["position"]["y"] + v["position"]["height"] for v in reminders)
    buttons = [v for v in panel if not is_slicer(v) and v not in reminders and v["position"]["y"] > bottom
               and v["position"]["height"] < PANEL_H - 20]
    links = sorted(R.link_of(v).get("type", "look") for v in buttons)
    if links != ["Bookmark", "ClearAllSlicers", "look"]:  # Reset, look and hotspot of Close
        sys.exit(f"page {key}: buttons under the reminders {links} (Reset and Close expected)")
    for v in buttons:
        v["position"]["y"] = BUTTONS_Y

    used = {v["position"]["z"] for v in by_name.values()}
    z = backgrounds[0]["position"]["z"]
    while z in used:  # just above the panel background, under the slicers' drop-downs
        z += 1
    top = bottom + TABLE_GAP
    measure = f"Other Filters {fm.set_of(key)}"
    t = recap_table(reminders[0]["$schema"], (996, top, 268, BUTTONS_Y - TABLE_BOTTOM_GAP - top), measure, z)
    defs[f"pages/{pid}/visuals/{t['name']}/visual.json"] = t
    show_with_panel(opened, pid, t, hidden=False)
    show_with_panel(closed, pid, t, hidden=True)
    return measure, t["position"]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("report", help="V21 .pbix saved by Power BI Desktop, or the V21 .pbit (PBIR format)")
    ap.add_argument("settings", nargs="?", default=str(HERE.parent / "v2" / "databricks.local.json"))
    ap.add_argument("--range", nargs=2, metavar=("START", "END"), help="RangeStart RangeEnd, as YYYY-MM-DD")
    args = ap.parse_args()

    zin = zipfile.ZipFile(args.report)
    defs = pkg.definitions(zin)
    meta = defs["pages/pages.json"]
    keys = {PF.TITLES[defs[f"pages/{p}/page.json"]["displayName"]]: p for p in meta["pageOrder"]}
    if any(f'"Entity": "{fm.LIST_TABLE}"' in json.dumps(v) for k, v in defs.items() if "/visuals/" in k):
        sys.exit("this report already has the recap of the other filters")

    for key in PANEL_PAGES:
        measure, p = add_recap(defs, keys[key], key)
        print(f"{key:9s} recap [{measure}] at y {p['y']} (height {p['height']}); Reset / Close at y {BUTTONS_Y}")

    problems = A.checks(defs, meta["pageOrder"])
    if problems:
        print("\n".join(problems))
        sys.exit("report check failed")
    print(f"report checks: OK ({sum(1 for k in defs if '/visuals/' in k)} visuals)")

    settings = json.loads(pathlib.Path(args.settings).read_text())
    if args.range:
        settings["range_start"], settings["range_end"] = args.range
    work = HERE / "out" / "v22"
    work.mkdir(parents=True, exist_ok=True)
    model_json = bt.model_schema(pm.write_model(work, settings), work / "DataModelSchema.json")
    pkg.check_fields(defs, model_json)
    dst = HERE / "out" / f"{OUT_NAME}.pbit"
    pkg.write_template(zin, defs, {}, [], dst, work / "DataModelSchema.json", bt.diagram_layout(model_json))
    print(f"written {dst} ({dst.stat().st_size:,} bytes), range {settings['range_start']} .. {settings['range_end']}")


if __name__ == "__main__":
    main()
