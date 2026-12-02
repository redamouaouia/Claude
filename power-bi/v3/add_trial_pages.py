"""Plant visual management dashboard V27: the Trial synthesis pages (functional specification, sheets TS P1 Home and
TS P2 Summary) in the same report, with the Relief design. The home page and the other pages are not changed.

Usage:  python add_trial_pages.py <V22 .pbix saved by Power BI Desktop> [settings.json] [--range START END]

- Two pages: "Trial synthesis – Home" and "Trial synthesis – Summary", on the trial rows only (page filter on
  Trial Type: Trial or Development, from the inspection reason). Their rail has its own section (Home, Summary) and
  "‹ Home" back to the home page; they are not on the home page yet.
- Filters of the specification, synced between the two pages only: Inspection plan, Test name, Characteristic,
  Run #, KPC label, Key field, and Trial type. Header card: Run, the run chosen (Project and Version are out of
  scope, V24). Key field, target value and Method: from the data product (V26: Environment parameter, QUAL by
  default, the catalog that has them; empty in PRD).
- Home: H04 / H05 as one Pass & Fail chart (OK % / NOK %, worst first) with a Test name / Characteristic switch, a
  field parameter (V27, client feedback); H01 general conformity rate (donut, OK / NOK of the measured values), H02
  conformity rate per coquille (stacked to 100 %), H03 population per coquille (mean, StDev, measurements; distinct
  parts wait for part_traceability).
- Summary: the capability / statistical matrix, Inspection plan > Test name > Characteristic, columns of the text of
  the specification (decisions in ts_model.py), exportable.
The model gets the trial columns (build_template.py) and the measures of ts_model.py: the output is a template,
out/Plant visual management dashboard V27.pbit (data reloaded on opening). Page backgrounds: out/bg_r_ts_home.png and
out/bg_r_ts_summary.png (render them first: README).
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
import add_period_filter as PF  # noqa: E402  (page titles, background names)
import add_reaction_limits as A  # noqa: E402  (cloning, checks, backgrounds)
import design as D  # noqa: E402
import design_r as DR  # noqa: E402
import pbit_package as pkg  # noqa: E402
import period_model as pm  # noqa: E402
import restyle as R  # noqa: E402
import ts_model  # noqa: E402
from restyle import B, C, I, N, P, S, SEL  # noqa: E402
from update_filters import is_slicer, visuals  # noqa: E402

bt = pm.bt
T = bt.T
OUT_NAME = "Plant visual management dashboard V27"
TS_KEYS = ("ts_home", "ts_summary")
SYNC = "Trial "  # sync groups of the trial filters: shared by the two trial pages only
TRIAL_TYPES = ("Trial", "Development")
BLUE, ORANGE, TEXT, NAVY, MUTED2 = "#2F6EBA", "#ED7D31", "#1B2A41", "#0B2A5B", "#7A889C"
HEADER_BLUE = "#1F4E79"  # header of the matrix (text of the specification)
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
def slicers(slicer_like):
    """The filters of the trial pages, in the wells of design_r (Key field once the data product has it)."""
    out = []
    for (fname, label, _), (x, w) in zip(D.TS_SLICERS, DR.ts_slots()):
        if fname == "Key Field" and not ts_model.ready("key_field"):
            continue
        s = A.clone(slicer_like, *DR.slicer_rect(x, w), hidden=False)
        s["visual"]["query"] = {"queryState": {"Values": {"projections": [col(fname, label, active=True)]}},
                                "sortDefinition": {"sort": [{"field": field("Column", fname),
                                                             "direction": "Ascending"}]}}
        s["visual"].pop("expansionStates", None)
        general = s["visual"]["objects"].setdefault("general", [{"properties": {}}])[0].setdefault("properties", {})
        for k in ("filter", "selfFilter"):
            general.pop(k, None)
        general["responsive"] = B(False)  # never folded into an icon
        s["visual"]["syncGroup"] = {"groupName": SYNC + label, "fieldChanges": True, "filterChanges": True}
        s.pop("filterConfig", None)
        out.append(s)
    return out


def rail(src, page_ids, key):
    """Home link, the two pages of the section, Clear filters, last refresh: clones of the Characteristics rail."""
    out = [A.clone(src["home_link"]), A.clone(src["clear"]), A.clone(src["refresh"])]
    for label, k in D.TS_NAV:
        b = A.clone(src["nav"], *DR.TS_NAV[k], hidden=False)
        A.set_link(b, type="PageNavigation", navigationSection=page_ids[k], tooltip=f"Trial synthesis – {label}")
        out.append(b)
    return out


def run_card(card_like, page):
    c = A.clone(card_like, *DR.ts_chip_value_rect(page, "run"), hidden=False)
    c["visual"]["query"] = {"queryState": {"Values": {"projections": [mea("TS Run Label", "Run")]}}}
    o = c["visual"]["objects"]
    o["labels"] = [P(color=C(NAVY), fontSize=N(10.5), fontFamily=S("Segoe UI Semibold"))]
    o["categoryLabels"] = [P(show=B(False))]
    return c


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


def matrix(table_like):
    """S01: expandable matrix Inspection plan > Test name > Characteristic, saved fully expanded (each level open by
    default), statistics on the characteristic rows only, no subtotals, export from the visual header."""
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
    return {k: v[0] for k, v in pick.items()}


def home_visuals(t, page):
    vco = t["bar"]["visual"]["visualContainerObjects"]
    cards = DR.TS_HOME_CARDS
    out = [
        pass_fail_chart(t["bar"], vco),
        breakdown_switch(t["period"]),
        donut(t["bar"], vco, cards["h01"]),
        columns(t["bar"], vco, cards["h02"], [("Char Pass %", "OK %", BLUE), ("Char Fail %", "NOK %", ORANGE)],
                "Conformity rate per coquille", "Share of measured values OK and NOK", legend=True, stacked=True),
    ]
    cells = DR.ts_h03_cells()
    for key, measure, display in (("mean", "TS Coquille Mean", "Mean"), ("sigma", "TS Coquille Sigma", "StDev"),
                                  ("count", "TS Values", "Measurements")):
        x, y, w, h = cells[key]
        out.append(columns(t["bar"], vco, (x, y + 16, w, h - 18), [(measure, display, BLUE)]))
    return out + [run_card(t["refresh"], page)]


def summary_visuals(t, page):
    return [matrix(t["table"]), run_card(t["refresh"], page)]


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


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pbix", help="V22 .pbix saved by Power BI Desktop (PBIR format)")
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
    if any(k in keys for k in TS_KEYS):
        sys.exit("this report already has the trial synthesis pages")

    t = templates(defs, keys)
    page_ids = dict(keys, **{k: secrets.token_hex(10) for k in TS_KEYS})
    images = {}
    for key in TS_KEYS:
        pid = page_ids[key]
        item = f"PlantVMRelief{PF.BG_NAMES[key]}{secrets.token_hex(6)}.png"
        images[item] = (HERE / "out" / f"bg_r_{key}.png").read_bytes()
        defs[f"pages/{pid}/page.json"] = new_page(defs[f"pages/{keys['chars']}/page.json"], pid,
                                                  D.PAGES[key]["title"], item)
        made = (home_visuals(t, key) if key == "ts_home" else summary_visuals(t, key)) + slicers(t["slicer"]) \
            + rail(t, page_ids, key)
        for z, v in enumerate(made, 1):
            v["position"]["z"] = v["position"]["tabOrder"] = z * 1000
            defs[f"pages/{pid}/visuals/{v['name']}/visual.json"] = v
        meta["pageOrder"].append(pid)
        print(f"{D.PAGES[key]['title']}: {len(made)} visuals ("
              + ", ".join(sorted({v['visual']['visualType'] for v in made})) + ")")
    for package in defs["report.json"]["resourcePackages"]:
        if package["name"] == "RegisteredResources":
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
    pkg.write_template(zin, defs, images, [], dst, work / "DataModelSchema.json", bt.diagram_layout(model_json))
    print(f"written {dst} ({dst.stat().st_size:,} bytes), range {settings['range_start']} .. {settings['range_end']}")


if __name__ == "__main__":
    main()
