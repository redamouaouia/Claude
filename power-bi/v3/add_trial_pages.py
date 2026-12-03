"""Plant visual management dashboard V29: the Trial synthesis pages (functional specification, sheets TS P1 Home and
TS P2 Summary) in the same report, with the Relief design. The home page and the other pages are not changed.

Usage:  python add_trial_pages.py <.pbix saved by Power BI Desktop, V22 or later> [settings.json] [--range START END]

- Two pages: "Trial synthesis – Home" and "Trial synthesis – Summary", on the trial rows only (page filter on
  Trial Type: Trial or Development, from the inspection reason). Their rail has its own section (Home, Summary) and
  "‹ Home" back to the home page; they are not on the home page yet. A report that has them already (V23 to V28)
  gets them built again, with the same page ids.
- Filters of the specification, synced between the two pages only: Inspection plan, Test name, Characteristic and
  Run # in the filter bar; KPC label, Key field and Trial type in More filters, as on the other pages (V28, client
  feedback): its button (orange outline when one of them has a selection), its panel with the reminder of each
  selection and the recap of the other filters, Reset and Close, two bookmarks. Key field, target value and Method:
  from the data product (V26: Environment parameter, QUAL by default, the catalog that has them; empty in PRD). The
  header card of the run ("All runs") was removed (V28, client feedback).
- Home: H04 / H05 as one Pass & Fail chart (OK % / NOK %, worst first) with a Test name / Characteristic switch, a
  field parameter (V27); H01 general conformity rate (donut, OK / NOK of the measured values), H02 conformity rate
  per coquille (stacked to 100 %), H03 population per coquille: mean, StDev and measurements of one characteristic,
  the one selected, else the most measured of the selection, named under the title (V29: they were empty until one
  characteristic was selected; a click in Pass & Fail filters them), and distinct parts as a static preview image
  (in the page background) until part_traceability is in the data product (V28, client feedback).
- Summary: the capability / statistical matrix, Inspection plan > Test name > Characteristic, columns of the text of
  the specification (decisions in ts_model.py), exportable; the layout of the report's matrix (expanded levels,
  column widths, auto-size, as saved by Desktop) is kept (V29).
The model gets the trial columns (build_template.py), the measures of ts_model.py and those of the trial panel
(filters_model.py): the output is a template, out/Plant visual management dashboard V29.pbit (data reloaded on
opening). Page backgrounds: out/bg_r_ts_home.png and out/bg_r_ts_summary.png (render them first: README).
"""
import argparse
import copy
import json
import pathlib
import secrets
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import add_filter_recap as AF  # noqa: E402  (recap of the other filters)
import add_period_filter as PF  # noqa: E402  (page titles, background names)
import add_reaction_limits as A  # noqa: E402  (cloning, checks, backgrounds)
import add_selection_reminders as AS  # noqa: E402  (reminders under the panel filters, bookmarks)
import design as D  # noqa: E402
import design_r as DR  # noqa: E402
import filters_model as fm  # noqa: E402
import pbit_package as pkg  # noqa: E402
import period_model as pm  # noqa: E402
import restyle as R  # noqa: E402
import ts_model  # noqa: E402
from restyle import B, C, I, N, P, S, SEL  # noqa: E402
from update_filters import bookmarks_of, is_slicer, tiny_copy, visuals  # noqa: E402

bt = pm.bt
T = bt.T
OUT_NAME = "Plant visual management dashboard V29"
TS_KEYS = ("ts_home", "ts_summary")
SYNC = "Trial "  # sync groups of the trial filters: shared by the two trial pages only
TRIAL_TYPES = ("Trial", "Development")
BLUE, ORANGE, TEXT, NAVY, MUTED2 = "#2F6EBA", "#ED7D31", "#1B2A41", "#0B2A5B", "#7A889C"
HEADER_BLUE = "#1F4E79"  # header of the matrix (text of the specification)
PANEL_X, PANEL_W, PANEL_TOP = 996, 268, 92  # More filters panel: as on the other pages
ALL_POINTS = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}


# --------------------------------------------------------------------------- small builders
def col(name, display=None, active=False):
    return R.projection("Column", name, display, active)


def mea(name, display=None):
    return R.projection("Measure", name, display)


def field(kind, name):
    return {kind: {"Expression": {"SourceRef": {"Entity": T}}, "Property": name}}


def lit_filter(column, values, entity=T):
    """Categorical "In" filter on a column (PBIR filter definition)."""
    return {"Version": 2, "From": [{"Name": "q", "Entity": entity, "Type": 0}],
            "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "q"}}, "Property": column}}],
                "Values": [[{"Literal": {"Value": f"'{v}'"}}] for v in values]}}}]}


def titled(vco, title, subtitle=None):
    """Container formatting of the Relief charts (transparent: the card is drawn in the background), new title."""
    v = copy.deepcopy(vco)
    v["title"][0]["properties"]["text"] = S(title)
    st = v.setdefault("subTitle", [{"properties": {}}])[0]["properties"]
    st["show"] = B(bool(subtitle))
    st["text"] = S(subtitle or "")
    return v


def untitled(vco):
    v = copy.deepcopy(vco)
    v["title"] = [P(show=B(False))]
    v["subTitle"] = [P(show=B(False))]
    v["visualHeader"] = [P(show=B(False))]
    v["padding"] = [P(top=N(2), bottom=N(2), left=N(4), right=N(4))]
    return v


def series_colours(*pairs):
    return [SEL({"fill": C(colour)}, {"metadata": f"{T}.{name}"}) for name, colour in pairs]


def chart(like, vt, rect, query, objects, vco):
    v = A.clone(like, *rect, hidden=False)
    v["visual"]["visualType"] = vt
    v["visual"]["query"] = query
    v["visual"]["objects"] = objects
    v["visual"]["visualContainerObjects"] = vco
    v.pop("filterConfig", None)
    return v


# --------------------------------------------------------------------------- visuals of the trial pages
def trial_slicer(like, rect, fname, label):
    """A filter of the trial pages on a clone of a slicer of Characteristics: its field, no selection, synced
    between the two trial pages only."""
    s = A.clone(like, *rect)
    s["visual"]["query"] = {"queryState": {"Values": {"projections": [col(fname, label, active=True)]}},
                            "sortDefinition": {"sort": [{"field": field("Column", fname), "direction": "Ascending"}]}}
    s["visual"].pop("expansionStates", None)
    general = s["visual"]["objects"].setdefault("general", [{"properties": {}}])[0].setdefault("properties", {})
    for k in ("filter", "selfFilter"):
        general.pop(k, None)
    s["visual"]["syncGroup"] = {"groupName": SYNC + label, "fieldChanges": True, "filterChanges": True}
    s.pop("filterConfig", None)
    return s


def slicers(slicer_like):
    """The filter bar of the trial pages, in the wells of design_r (More filters after them)."""
    out = []
    for (fname, label, _), (x, w) in zip(D.TS_SLICERS, DR.ts_slots()[:-1]):
        s = trial_slicer(slicer_like, DR.slicer_rect(x, w), fname, label)
        s.pop("isHidden", None)
        s["visual"]["objects"]["general"][0]["properties"]["responsive"] = B(False)  # never folded into an icon
        out.append(s)
    return out


def bookmark_like(like, pid, title, state):
    """An empty bookmark of the More filters panel of a trial page (options of the other pages' bookmarks)."""
    b = copy.deepcopy(like)
    b["name"] = "Bookmark" + secrets.token_hex(10)
    b["displayName"] = f"{title} – More filters {state}"
    b["options"]["targetVisualNames"] = []
    b["explorationState"]["activeSection"] = pid
    b["explorationState"]["sections"] = {pid: {"visualContainers": {}}}
    return b


def more_filters(t, pid, title):
    """More filters of a trial page, as on the other pages (V28): the button of the filter bar (orange outline when a
    filter of the panel has a selection), the panel (clones of the Characteristics one) with KPC label, Key field and
    Trial type, the reminder of each selection, the recap of the other filters, Reset and Close, opened and closed by
    two bookmarks; a visible 4 px copy of each filter of the panel, so that Clear filters clears it (V20).
    Returns (copies, button, panel visuals in z order, bookmarks)."""
    p = t["panel"]
    opened, closed = (bookmark_like(p["bookmark"], pid, title, state) for state in ("open", "closed"))
    mx, mw = DR.ts_slots()[-1]
    button = A.clone(p["more"], mx, DR.FILTER_Y, mw, DR.FILTER_H, hidden=False)
    A.set_link(button, type="Bookmark", bookmark=opened["name"])
    button["visual"]["objects"]["outline"] = [SEL({"show": B(True), "weight": N(1.5), "transparency": N(0), "lineColor": {
        "solid": {"color": R.measure_expr(f"More Filters Outline {fm.TRIAL_SET}")}}}, R.DEFAULT)]
    looks = {role: A.clone(p[role]) for role in ("dim", "sheet", "x_look", "reset", "close_look")}
    hits = {role: A.clone(p[role]) for role in ("dim_hotspot", "x_hotspot", "close_hotspot")}
    for v in hits.values():
        A.set_link(v, type="Bookmark", bookmark=closed["name"])
    for para in looks["sheet"]["visual"]["objects"]["general"][0]["properties"]["paragraphs"]:
        for run in para["textRuns"]:
            if "Selections apply" in run["value"]:
                run["value"] = "Opened with the \u201cMore filters\u201d button. Selections apply to the two Trial synthesis pages."
    schema = p["slicer"]["$schema"]
    filters, reminders = [], []
    pitch = AS.SLICER_H + AS.GAP + AS.LINE_H + AS.AFTER
    items = [(f, label) for f, label in D.TS_PANEL if f != "Key Field" or ts_model.ready("key_field")]
    for i, (fname, label) in enumerate(items):
        y = PANEL_TOP + i * pitch
        filters.append(trial_slicer(p["slicer"], (PANEL_X, y, PANEL_W, AS.SLICER_H), fname, label))
        reminders.append(AS.reminder(schema, (PANEL_X, y + AS.SLICER_H + AS.GAP, PANEL_W, AS.LINE_H),
                                     fm.SELECTION[f"'{T}'[{fname}]"], 0))
    top = PANEL_TOP + (len(items) - 1) * pitch + AS.SLICER_H + AS.GAP + AS.LINE_H + AF.TABLE_GAP
    recap = AF.recap_table(schema, (PANEL_X, top, PANEL_W, AF.BUTTONS_Y - AF.TABLE_BOTTOM_GAP - top),
                           f"Other Filters {fm.TRIAL_SET}", 0)
    panel = [looks["dim"], hits["dim_hotspot"], looks["sheet"], *reminders, recap, looks["x_look"], hits["x_hotspot"],
             *filters, looks["reset"], looks["close_look"], hits["close_hotspot"]]
    for v in panel:  # reminders and recap under the slicers: their drop-downs open over them
        v["isHidden"] = True
        AS.show_with_panel(opened, pid, v, hidden=False)
        AS.show_with_panel(closed, pid, v, hidden=True)
    return [tiny_copy(s) for s in filters], button, panel, [opened, closed]


def rail(src, page_ids, key):
    """Home link, the two pages of the section, Clear filters, last refresh: clones of the Characteristics rail."""
    out = [A.clone(src["home_link"]), A.clone(src["clear"]), A.clone(src["refresh"])]
    for label, k in D.TS_NAV:
        b = A.clone(src["nav"], *DR.TS_NAV[k], hidden=False)
        A.set_link(b, type="PageNavigation", navigationSection=page_ids[k], tooltip=f"Trial synthesis – {label}")
        out.append(b)
    return out


def subject(schema):
    """V29, under the title of H03: the characteristic of its Mean, StDev and Measurements charts, characteristic ·
    test name · inspection plan (measure TS Coquille Subject: the one selected, else "Most measured of N: ..."). A new
    card visual as the key figures of the other pages (no tile, value on the left, no label, no padding), not a
    button: a card follows the clicks in the other charts, as the H03 charts do. One line, cut at its end if too long
    (the tooltip of the card shows it in full)."""
    x, y, w, h = DR.ts_subject_rect()
    clean = copy.deepcopy(R.CARD_CLEAN)
    clean["cardCalloutArea"][0]["properties"].update(paddingIndividual=B(False), paddingUniform=I(0))
    o = {"value": [SEL({"show": B(True), "fontColor": C(TEXT), "fontSize": N(7.5), "fontFamily": S("Segoe UI"),
                        "horizontalAlignment": S("left"), "textWrap": B(False), "showBlankAs": S("")}, R.DEFAULT)],
         "label": [SEL({"show": B(False)}, R.DEFAULT)],
         "padding": [SEL({"paddingSelection": S("Custom"), "paddingIndividual": B(False), "paddingUniform": I(0)},
                         R.DEFAULT)],
         "layout": [SEL({"paddingIndividual": B(False), "paddingUniform": I(0)}, R.DEFAULT)],
         **clean}
    return {"$schema": schema, "name": A.new_name(),
            "position": {"x": x, "y": y, "z": 0, "height": h, "width": w, "tabOrder": 0},
            "visual": {"visualType": "cardVisual",
                       "query": {"queryState": {"Data": {"projections": [
                           mea("TS Coquille Subject", "Characteristic shown")]}},
                           "sortDefinition": {"isDefaultSort": True}},
                       "objects": o,
                       "visualContainerObjects": R.vco_plain(),
                       "drillFilterOtherVisuals": True}}


BREAKDOWN = ts_model.BREAKDOWN  # field parameter: Test name / Characteristic
BREAKDOWN_COL = {"Column": {"Expression": {"SourceRef": {"Entity": BREAKDOWN}}, "Property": BREAKDOWN}}


def pass_fail_chart(bar_like, vco):
    """H04 + H05: OK % / NOK % (sums to 100 %), the worst first, on the field chosen with the switch (field parameter:
    the visual shows its first field, Test name, and Power BI replaces it with the field chosen)."""
    first = ts_model.BREAKDOWN_ITEMS[0][1].split("[")[1].rstrip("]")
    query = {"queryState": {"Category": {"projections": [col(first, ts_model.BREAKDOWN_ITEMS[0][0], active=True)],
                                         "fieldParameters": [{"parameterExpr": BREAKDOWN_COL, "index": 0, "length": 1}]},
                            "Y": {"projections": [mea("TS NOK %", "NOK %"), mea("TS OK %", "OK %")]},
                            "Tooltips": {"projections": [mea("TS Assessed", "Assessed")]}},
             "sortDefinition": {"sort": [{"field": field("Measure", "TS NOK %"), "direction": "Descending"}]}}
    objects = copy.deepcopy(bar_like["visual"]["objects"])
    objects["dataPoint"] = series_colours(("TS NOK %", ORANGE), ("TS OK %", BLUE))
    objects["valueAxis"] = [P(show=B(False), showAxisTitle=B(False), gridlineShow=B(False))]
    objects["categoryAxis"][0]["properties"]["showAxisTitle"] = B(False)
    v = untitled(vco)  # title, subtitle and switch are drawn above the chart, in the card
    v["padding"] = [P(top=N(0), bottom=N(10), left=N(16), right=N(16))]
    return chart(bar_like, "barChart", DR.ts_pf_chart_rect(), query, objects, v)


def breakdown_switch(period_like):
    """Test name / Characteristic: the button slicer of the period track, on the field parameter, one choice always
    (Test name at first)."""
    s = A.clone(period_like, *DR.ts_switch_slicer_rect(), hidden=False)
    s["visual"]["query"] = {"queryState": {"Values": {"projections": [
        {"field": BREAKDOWN_COL, "queryRef": f"{BREAKDOWN}.{BREAKDOWN}", "nativeQueryRef": BREAKDOWN, "active": True}]}}}
    s["visual"].pop("syncGroup", None)
    s.pop("filterConfig", None)
    o = s["visual"]["objects"]
    first = ts_model.BREAKDOWN_ITEMS[0][0]
    o["general"] = [P(filter={"filter": lit_filter(BREAKDOWN, [first], entity=BREAKDOWN)})]
    o["selection"] = [P(singleSelect=B(True), strictSingleSelect=B(True), selectAllCheckboxEnabled=B(False))]
    n = len(ts_model.BREAKDOWN_ITEMS)
    o["layout"] = [P(rowCount=I(1), columnCount=I(n), maxTiles=I(n), cellPadding=I(2), backgroundShow=B(False))]
    return s


def donut(bar_like, vco, rect):
    """H01: OK / NOK of the measured values (two measures, no category: the slices are named OK and NOK)."""
    query = {"queryState": {"Y": {"projections": [mea("Char Pass", "OK"), mea("Char Fail", "NOK")]}}}
    objects = {
        "legend": [P(show=B(True), position=S("Bottom"), showTitle=B(False), fontSize=N(9), labelColor=C(TEXT))],
        "labels": [P(show=B(True), labelStyle=S("Percent of total"), position=S("outside"), fontSize=N(9),
                     color=C(TEXT), percentageLabelPrecision=I(1), overflow=B(True))],
        "slices": [P(innerRadiusRatio=I(68), startAngle=I(0))],
        "dataPoint": series_colours(("Char Pass", BLUE), ("Char Fail", ORANGE))
        + [P(borderShow=B(True), borderColor=C("#FFFFFF"), borderSize=N(2))],
    }
    v = titled(vco, "General conformity rate", "Measured values OK / NOK")
    return chart(bar_like, "donutChart", rect, query, objects, v)


def columns(bar_like, vco, rect, measures, title=None, subtitle=None, legend=False, stacked=False):
    """Columns per coquille: H02 (OK % / NOK % stacked to 100 %, labels inside) and the small charts of H03 (one
    measure, no title, values in full: no K)."""
    query = {"queryState": {"Category": {"projections": [col("Coquille", "Coquille", active=True)]},
                            "Y": {"projections": [mea(name, display) for name, display, _ in measures]}},
             "sortDefinition": {"sort": [{"field": field("Column", "Coquille"), "direction": "Ascending"}]}}
    objects = {
        "dataPoint": series_colours(*[(name, colour) for name, _, colour in measures]),
        "labels": [P(show=B(True), color=C("#FFFFFF" if stacked else TEXT), fontSize=N(8), labelDisplayUnits=N(1),
                     labelPosition=S("InsideCenter" if stacked else "OutsideEnd"))],
        "legend": [P(show=B(legend), position=S("TopRight"), showTitle=B(False), fontSize=N(9), labelColor=C(TEXT))],
        "valueAxis": [P(show=B(False), showAxisTitle=B(False), gridlineShow=B(False))],
        "categoryAxis": [P(show=B(True), showAxisTitle=B(False), fontSize=N(8.5), labelColor=C(TEXT))],
    }
    v = titled(vco, title, subtitle) if title else untitled(vco)
    return chart(bar_like, "columnChart" if stacked else "clusteredColumnChart", rect, query, objects, v)


MATRIX_COLUMNS = [  # (measure, column title, width): the order of the text of the specification
    ("Summary KPC", "KPC", 62), ("Summary IT Min", "IT min", 46), ("Summary IT Max", "IT max", 46),
    ("Summary Min", "MinDist", 50), ("Summary Max", "MaxDist", 50), ("Summary Mean", "Mean", 48),
    ("Summary StDev", "StDev", 46), ("Summary Minus 3 Sigma", "X-3σ", 46), ("Summary Plus 3 Sigma", "X+3σ", 46),
    ("Summary Cp", "Cp", 38), ("Summary Cpk", "Cpk", 40), ("Summary OK Count", "OK count", 46), ("Summary M", "M", 40),
    ("Summary KPC Code", "Selected KPC", 50), ("Summary Target Value", "Target value", 48),
    ("Summary Distinct Parts", "Distinct parts", 52), ("Summary Key Field", "Key field", 40),
    ("Summary Method", "Method", 46),
]
MATRIX_ROWS = [("Part", "Inspection plan"), ("Process Name", "Test name"), ("Characteristic", "Characteristic")]
FONT_RULES = [("Summary Cpk", "Summary Cpk Color"), ("Summary Min", "Summary Min Color"),
              ("Summary Max", "Summary Max Color")]


def fields(query):
    return [(role, json.dumps(p["field"], sort_keys=True)) for role in ("Rows", "Values")
            for p in query["queryState"].get(role, {}).get("projections", [])]


def saved_matrix(defs, keys):
    """The matrix of the Summary page as the report has it (saved by Desktop), before the pages are built again: its
    expanded levels, column widths and auto-size are kept (V29: the client's V28 had them changed)."""
    pid = keys.get("ts_summary")
    found = [v for v in visuals(defs, pid) if v["visual"]["visualType"] == "pivotTable"] if pid else []
    return found[0]["visual"] if len(found) == 1 else None


def keep_layout(v, saved):
    """The layout of the saved matrix on the new one, when both have the same rows and columns."""
    if not saved or fields(saved["query"]) != fields(v["query"]):
        return False
    v["query"] = copy.deepcopy(saved["query"])  # "active" levels: the rows shown
    if "expansionStates" in saved:
        v["expansionStates"] = copy.deepcopy(saved["expansionStates"])
    o, s = v["objects"], saved.get("objects", {})
    if "columnWidth" in s:
        o["columnWidth"] = copy.deepcopy(s["columnWidth"])
    auto = s.get("columnHeaders", [{}])[0].get("properties", {}).get("autoSizeColumnWidth")
    if auto is not None:
        o["columnHeaders"][0]["properties"]["autoSizeColumnWidth"] = copy.deepcopy(auto)
    return True


def matrix(table_like, saved=None):
    """S01: expandable matrix Inspection plan > Test name > Characteristic, saved fully expanded (each level open by
    default), statistics on the characteristic rows only, no subtotals, export from the visual header. The layout of
    the report's matrix is kept (keep_layout)."""
    rows = [col(name, display, active=(i == 0)) for i, (name, display) in enumerate(MATRIX_ROWS)]
    values = [mea(name, title) for name, title, _ in MATRIX_COLUMNS]
    v = A.clone(table_like, *DR.TS_MATRIX, hidden=False)
    v.pop("filterConfig", None)
    v["visual"]["visualType"] = "pivotTable"
    v["visual"]["query"] = {"queryState": {"Rows": {"projections": rows}, "Values": {"projections": values}}}
    v["visual"]["expansionStates"] = [{
        "roles": ["Rows"],
        "levels": [dict({"queryRefs": [f"{T}.{name}"], "identityKeys": [field("Column", name)], "isPinned": True},
                        **({"isCollapsed": False} if i < len(MATRIX_ROWS) - 1 else {}))
                   for i, (name, _) in enumerate(MATRIX_ROWS)],
        "root": {}}]
    v["visual"]["objects"] = {
        "columnHeaders": [P(fontColor=C("#FFFFFF"), backColor=C(HEADER_BLUE), fontSize=N(8.5),
                            fontFamily=S("Segoe UI Semibold"), wordWrap=B(True), alignment=S("Center"),
                            autoSizeColumnWidth=B(False))],
        "rowHeaders": [P(fontColor=C(TEXT), fontSize=N(9), fontFamily=S("Segoe UI"), stepped=B(True),
                         steppedLayoutIndentation=N(12), showExpandCollapseButtons=B(True),
                         expandCollapseButtonsColor=C(MUTED2), wordWrap=B(False), backColor=C("#FFFFFF"))],
        "values": [P(fontSize=N(9), fontFamily=S("Segoe UI"), fontColorPrimary=C(TEXT), fontColorSecondary=C(TEXT),
                     backColorPrimary=C("#FFFFFF"), backColorSecondary=C("#F6F8FB"), wordWrap=B(False))]
        + [SEL({"fontColor": {"solid": {"color": R.measure_expr(rule)}}}, dict(ALL_POINTS, metadata=f"{T}.{name}"))
           for name, rule in FONT_RULES],
        "subTotals": [P(rowSubtotals=B(False), columnSubtotals=B(False))],
        "grid": [P(gridVertical=B(False), gridHorizontal=B(True), gridHorizontalColor=C("#EEF2F7"),
                   outlineColor=C("#FFFFFF"), rowPadding=N(3))],
        "columnWidth": [SEL({"value": N(w)}, {"metadata": f"{T}.{name}"}) for name, _, w in MATRIX_COLUMNS],
        "columnFormatting": [SEL({"styleHeader": B(False), "styleValues": B(True), "alignment": S("Center")},
                                 {"metadata": f"{T}.{name}"}) for name, _, _ in MATRIX_COLUMNS],
    }
    v["visual"]["visualContainerObjects"] = titled(
        table_like["visual"]["visualContainerObjects"], "Capability / statistical matrix",
        "One row per characteristic, trial values · Cpk: blue ≥ 1.67, amber 1.33–1.66, red < 1.33 · "
        "MinDist / MaxDist in red outside the tolerance · – : not in the data product yet")
    if keep_layout(v["visual"], saved):
        print("Summary matrix: expanded levels, column widths and auto-size of the report kept")
    return v


# --------------------------------------------------------------------------- pages
def templates(defs, keys):
    vis = visuals(defs, keys["chars"])
    pick = {
        "home_link": [v for v in vis if R.link_of(v).get("navigationSection") == keys["home"]],
        "nav": [v for v in vis if R.link_of(v).get("tooltip") == "Characteristics"],
        "clear": [v for v in vis if R.link_of(v).get("type") == "ClearAllSlicers" and v["position"]["x"] < 160],
        "refresh": [v for v in vis if v["visual"]["visualType"] == "card"],
        "slicer": [v for v in vis if is_slicer(v) and not v.get("isHidden") and v["position"]["width"] > 4
                   and json.dumps(v["visual"]["query"]).count('"Property"') == 2
                   and '"Characteristic"' in json.dumps(v["visual"]["query"])],
        "bar": [v for v in vis if v["visual"]["visualType"] == "barChart"
                and '"Part"' in json.dumps(v["visual"]["query"])],
        "period": [v for v in vis if v["visual"]["visualType"] == "advancedSlicerVisual"],
    }
    cpk = visuals(defs, keys["cpk"])
    pick["table"] = [v for v in cpk if v["visual"]["visualType"] == "tableEx" and v["position"]["width"] > 1000]
    bad = {k: len(v) for k, v in pick.items() if len(v) != 1}
    if bad:
        sys.exit(f"templates not found once on Characteristics / Cpk: {bad}")
    out = {k: v[0] for k, v in pick.items()}
    out["panel"] = panel_templates(defs, keys["chars"])
    return out


def panel_templates(defs, pid):
    """The More filters panel of Characteristics (V22), model of the trial pages' panel: its visuals by role, its
    "open" bookmark and the button that opens it."""
    opened, _ = AS.panel_bookmarks(defs, pid, "chars")
    by_name = {v["name"]: v for v in visuals(defs, pid)}
    panel = [by_name[n] for n in opened["options"]["targetVisualNames"] if n in by_name]

    def vt(v):
        return v["visual"]["visualType"]

    def pos(v):
        return v["position"]

    roles = {
        "dim": lambda v: vt(v) == "textbox" and pos(v)["width"] >= 900,
        "dim_hotspot": lambda v: vt(v) == "actionButton" and pos(v)["width"] >= 900,
        "sheet": lambda v: vt(v) == "textbox" and pos(v)["x"] == 980 and pos(v)["height"] >= 700,
        "x_look": lambda v: vt(v) == "textbox" and pos(v)["x"] >= 1200 and pos(v)["y"] < 60,
        "x_hotspot": lambda v: vt(v) == "actionButton" and pos(v)["x"] >= 1200 and pos(v)["y"] < 60,
        "reset": lambda v: R.link_of(v).get("type") == "ClearAllSlicers",
        "close_look": lambda v: vt(v) == "textbox" and pos(v)["y"] >= 600 and pos(v)["height"] < 100,
        "close_hotspot": lambda v: (R.link_of(v).get("type") == "Bookmark" and pos(v)["y"] >= 600
                                    and pos(v)["height"] < 100),
    }
    out = {}
    for role, test in roles.items():
        found = [v for v in panel if test(v)]
        if len(found) != 1:
            sys.exit(f"Characteristics, More filters panel: {len(found)} visuals for {role} (one expected)")
        out[role] = found[0]
    out["slicer"] = min((v for v in panel if is_slicer(v)), key=lambda v: v["position"]["y"])
    out["bookmark"] = opened
    more = [v for v in visuals(defs, pid) if R.link_of(v).get("bookmark") == opened["name"]
            and 70 <= v["position"]["y"] < 140]
    if len(more) != 1:
        sys.exit(f"Characteristics: {len(more)} More filters buttons (one expected)")
    out["more"] = more[0]
    return out


def home_visuals(t, page):
    """The visuals of Home, and its interactions: a click in the Pass & Fail chart filters the charts of H03 (the
    default, a highlight, would draw over each column the mean of another characteristic)."""
    vco = t["bar"]["visual"]["visualContainerObjects"]
    cards = DR.TS_HOME_CARDS
    pass_fail = pass_fail_chart(t["bar"], vco)
    out = [
        pass_fail,
        breakdown_switch(t["period"]),
        donut(t["bar"], vco, cards["h01"]),
        columns(t["bar"], vco, cards["h02"], [("Char Pass %", "OK %", BLUE), ("Char Fail %", "NOK %", ORANGE)],
                "Conformity rate per coquille", "Share of measured values OK and NOK", legend=True, stacked=True),
        subject(t["bar"]["$schema"]),
    ]
    cells = DR.ts_h03_cells()  # the fourth, Distinct parts, is a static preview drawn in the page background
    h03 = []
    for key, measure, display in (("mean", "TS Coquille Mean", "Mean"), ("sigma", "TS Coquille StDev", "StDev"),
                                  ("count", "TS Coquille Values", "Measurements")):
        x, y, w, h = cells[key]
        h03.append(columns(t["bar"], vco, (x, y + 16, w, h - 18), [(measure, display, BLUE)]))
    interactions = [{"source": pass_fail["name"], "target": v["name"], "type": "DataFilter"} for v in h03]
    return out + h03, interactions


def summary_visuals(t, page):
    return [matrix(t["table"], t.get("saved_matrix"))], []


def new_page(like, pid, title, item):
    page = {k: copy.deepcopy(v) for k, v in like.items() if k in ("$schema", "displayOption", "height", "width")}
    page.update(name=pid, displayName=title)
    A.set_background(page, title, item)
    page["objects"]["outspace"] = [P(color=C(DR.CANVAS), transparency=N(0))]
    page["filterConfig"] = {"filters": [{
        "name": "Filter" + secrets.token_hex(10), "field": field("Column", "Trial Type"), "type": "Categorical",
        "filter": lit_filter("Trial Type", TRIAL_TYPES), "howCreated": "User",
        "isHiddenInViewMode": True, "isLockedInViewMode": True}]}
    return page


def remove_trial_pages(defs, keys):
    """A report that has the trial pages already: their visuals, page definitions and bookmarks are removed (the
    pages are built again with the same ids); returns the names of their old page backgrounds."""
    old = []
    for key in TS_KEYS:
        pid = keys.get(key)
        if not pid:
            continue
        background = defs[f"pages/{pid}/page.json"].get("objects", {}).get("background", [{}])[0]
        url = background.get("properties", {}).get("image", {}).get("image", {}).get("url", {})
        item = url.get("expr", {}).get("ResourcePackageItem", {}).get("ItemName")
        if item:
            old.append(item)
        for b in bookmarks_of(defs, pid):
            del defs[f"bookmarks/{b['name']}.bookmark.json"]
            items = defs["bookmarks/bookmarks.json"]["items"]
            items[:] = [i for i in items if i.get("name") != b["name"]]
        for k in [k for k in defs if k.startswith(f"pages/{pid}/")]:
            del defs[k]
    if old:
        print(f"trial pages of the report removed, built again with the same ids (old backgrounds: {', '.join(old)})")
    return old


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pbix", help=".pbix saved by Power BI Desktop (PBIR format), V22 or later")
    ap.add_argument("settings", nargs="?", default=str(HERE.parent / "v2" / "databricks.local.json"))
    ap.add_argument("--range", nargs=2, metavar=("START", "END"), help="RangeStart RangeEnd, as YYYY-MM-DD")
    args = ap.parse_args()

    zin = zipfile.ZipFile(args.pbix)
    defs = pkg.definitions(zin)
    meta = defs["pages/pages.json"]
    keys = {}
    for pid in meta["pageOrder"]:
        title = defs[f"pages/{pid}/page.json"]["displayName"]
        if title not in PF.TITLES:
            sys.exit(f"unexpected page '{title}'")
        keys[PF.TITLES[title]] = pid
    kept = saved_matrix(defs, keys)
    old = remove_trial_pages(defs, keys)  # V23 to V28: built again, same page ids

    t = templates(defs, keys)
    t["saved_matrix"] = kept
    page_ids = dict(keys, **{k: keys.get(k) or secrets.token_hex(10) for k in TS_KEYS})
    marks = defs["bookmarks/bookmarks.json"]["items"]
    images = {}
    for key in TS_KEYS:
        pid, title = page_ids[key], D.PAGES[key]["title"]
        item = f"PlantVMRelief{PF.BG_NAMES[key]}{secrets.token_hex(6)}.png"
        images[item] = (HERE / "out" / f"bg_r_{key}.png").read_bytes()
        defs[f"pages/{pid}/page.json"] = new_page(defs[f"pages/{keys['chars']}/page.json"], pid, title, item)
        copies, button, panel, bookmarks = more_filters(t, pid, title)
        side = rail(t, page_ids, key)
        clear = [v for v in side if R.link_of(v).get("type") == "ClearAllSlicers"]
        content, interactions = home_visuals(t, key) if key == "ts_home" else summary_visuals(t, key)
        if interactions:
            defs[f"pages/{pid}/page.json"]["visualInteractions"] = interactions
        # z: the copies of the panel filters at the bottom; the panel over the page; Clear filters over the panel
        made = copies + content + slicers(t["slicer"]) + [v for v in side if v not in clear] + [button] + panel + clear
        for z, v in enumerate(made, 1):
            v["position"]["z"] = v["position"]["tabOrder"] = z * 1000
            defs[f"pages/{pid}/visuals/{v['name']}/visual.json"] = v
        for b in bookmarks:
            defs[f"bookmarks/{b['name']}.bookmark.json"] = b
            marks.append({"name": b["name"]})
        if pid not in meta["pageOrder"]:
            meta["pageOrder"].append(pid)
        print(f"{title}: {len(made)} visuals ("
              + ", ".join(sorted({v['visual']['visualType'] for v in made})) + "); More filters: "
              + ", ".join(fm.SELECTION[f"'{T}'[{f}]"] for f, _ in D.TS_PANEL) + f", Other Filters {fm.TRIAL_SET}")
    for package in defs["report.json"]["resourcePackages"]:
        if package["name"] == "RegisteredResources":
            package["items"] = [i for i in package["items"] if i["name"] not in old]
            package["items"] += [{"name": n, "path": n, "type": "Image"} for n in images]

    problems = A.checks(defs, meta["pageOrder"])
    if problems:
        print("\n".join(problems))
        sys.exit("report check failed")
    print(f"report checks: OK ({len(meta['pageOrder'])} pages, {sum(1 for k in defs if '/visuals/' in k)} visuals)")

    settings = json.loads(pathlib.Path(args.settings).read_text())
    if args.range:
        settings["range_start"], settings["range_end"] = args.range
    work = HERE / "out" / "v23"
    work.mkdir(parents=True, exist_ok=True)
    model_json = bt.model_schema(pm.write_model(work, settings), work / "DataModelSchema.json")
    pkg.check_fields(defs, model_json)
    dst = HERE / "out" / f"{OUT_NAME}.pbit"
    pkg.write_template(zin, defs, images, old, dst, work / "DataModelSchema.json", bt.diagram_layout(model_json))
    print(f"written {dst} ({dst.stat().st_size:,} bytes), range {settings['range_start']} .. {settings['range_end']}")


if __name__ == "__main__":
    main()
