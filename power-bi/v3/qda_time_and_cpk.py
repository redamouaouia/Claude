"""V53: the trend charts are back on the time of Databricks, and the Cpk leaves out the moving range that joins the
first value of the selected dates to the value before them, as QDA does.

Checks of the user's file against the client's QDA export:
- posting_date + posting_time of Databricks are the date and time that QDA shows on the recent data; date_time read
  at Paris time (Measured At QDA and TS Measured At QDA, V50 and V51) is one hour later. Trend Chart and Trend
  Analyses therefore go back to Measured At and TS Measured At, and the two QDA columns leave the query and the model;
- QDA computes sigma from the moving ranges between consecutive values of the selection: the first value has none.
  The report counted one more range per characteristic: the one between the first value of the dates of the filters
  and the value before them (Desktop: the last value before RangeStart; service: the value before each loaded period).

Built from the user's .pbix (pbix_model.py rebuilds its model):
- query: the value before each loaded period also gives its date (cpk_prev_date), each value gets the date of its
  previous value (prev_date), and the rows of the Cpk sums get Cpk Start Range (the range of the value of that day
  whose previous value is on an earlier day) and Cpk Start Prev Date (the date of that previous value);
- measures: [Cpk Value] and [Cpk Sigma] leave out Cpk Start Range when Cpk Start Prev Date is before the first date
  of the filters (the first date of the data within the Date and Month filters, whatever the other filters). The
  first value of each characteristic then has no range, the next days keep theirs. The trend and trial measures
  forget the two removed columns; TS Sigma orders the values by TS Measured At;
- report: the axis (and its sort) of the Trend Chart line and of the Trend Analyses line;
- the Q&A metadata forgets the two removed columns.

Usage (python of the venv that has pbixray and Pillow, the .NET 8 SDK for tools/tmdl2json):
    python3 -I qda_time_and_cpk.py <user .pbix> <output .pbit>
"""
import json
import pathlib
import re
import sys
import tempfile
import uuid
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cpk_goal_from_method as v52  # noqa: E402  (helpers: insert_after, dax_texts, unknown_references, strings...)
import pbit_package as pkg  # noqa: E402
import pbix_model  # noqa: E402

T = "Quality Tracker"
AXES = {"Measured At QDA": "Measured At", "TS Measured At QDA": "TS Measured At"}  # removed column: replacement
WINDOW = ("OVER (PARTITION BY plant, part_name, process, characteristic, in_cpk ORDER BY date_time, "
          "key_order_inspection_plan_index_plant)")
QUERY_EDITS = [  # (kind, anchor: text of exactly one line of the M, new SQL or M lines)
    ("replace", "struct(date_time, key_order_inspection_plan_index_plant)) AS cpk_prev\"", [
        "    max_by(characteristic_value_num, struct(date_time, key_order_inspection_plan_index_plant)) AS cpk_prev,",
        "    max_by(posting_date, struct(date_time, key_order_inspection_plan_index_plant)) AS cpk_prev_date"]),
    ("replace", "\"      date_time, key_order_inspection_plan_index_plant\",", [
        "      date_time, key_order_inspection_plan_index_plant, posting_date"]),
    ("after", "cpk_prev)) END AS moving_range,", [
        "    CASE WHEN in_cpk THEN coalesce(lag(posting_date)",
        "    " + WINDOW + ", cpk_prev_date) END AS prev_date,"]),
    ("after", "AS cpk_range_sum,", [
        "    sum(CASE WHEN prev_date < posting_date THEN moving_range END) OVER grp AS cpk_start_range,",
        "    max(CASE WHEN prev_date < posting_date THEN prev_date END) OVER grp AS cpk_start_prev,"]),
    ("after", "AS `Cpk Goal`,", [
        "  CASE WHEN in_cpk AND cpk_row = 1 THEN cpk_start_range END AS `Cpk Start Range`,",
        "  CASE WHEN in_cpk AND cpk_row = 1 THEN cpk_start_prev END AS `Cpk Start Prev Date`,"]),
    ("drop", "AS `Measured At QDA`,", []),
    ("drop", "AS `TS Measured At QDA`,", []),
]
TYPE_EDITS = [  # the same on the column types of the M (lines that are M, not SQL)
    ("after", '{"Cpk Goal", type number},', ['{"Cpk Start Range", type number},',
                                             '{"Cpk Start Prev Date", type date},']),
    ("drop", '{"Measured At QDA", type datetime},', []),
    ("drop", '{"TS Measured At QDA", type datetime},', []),
]
START = ("VAR _start = CALCULATE(MIN('Quality Tracker'[Date]), ALLEXCEPT('Quality Tracker', 'Quality Tracker'[Date], "
         "'Quality Tracker'[Month]))\n"
         "VAR _outSum = CALCULATE(SUM('Quality Tracker'[Cpk Start Range]), "
         "'Quality Tracker'[Cpk Start Prev Date] < _start)\n"
         "VAR _outCount = CALCULATE(COUNT('Quality Tracker'[Cpk Start Range]), "
         "'Quality Tracker'[Cpk Start Prev Date] < _start)\n")
RANGES = ("SUM('Quality Tracker'[Cpk Range Sum]) - _outSum, SUM('Quality Tracker'[Cpk Range Count]) - _outCount")
MEASURES = {  # name: (expression, description); None keeps the current one
    "Cpk Value": (
        START
        + "VAR xbar = DIVIDE(SUM('Quality Tracker'[Cpk Value Sum]), SUM('Quality Tracker'[Cpk Value Count]))\n"
        + "VAR sigma = DIVIDE(" + RANGES + ") / 1.128\n"
        + "VAR usl = MAX('Quality Tracker'[Cpk USL])\nVAR lsl = MAX('Quality Tracker'[Cpk LSL])\n"
        + "VAR up = DIVIDE(usl - xbar, 3 * sigma)\nVAR down = DIVIDE(xbar - lsl, 3 * sigma)\nRETURN\n"
        + "\tSWITCH(\n\t\tTRUE(),\n\t\tISBLANK(usl) && ISBLANK(lsl), BLANK(),\n\t\tISBLANK(usl), down,\n"
        + "\t\tISBLANK(lsl), up,\n\t\tMIN(up, down)\n\t)",
        "Cpk of one plant, part, test and characteristic (one Cpk group), on the days selected, as QDA: sigma = "
        "average moving range / 1.128 between consecutive values of these days. The range between the first value "
        "and the value before the first date of the filters is left out (Cpk Start Range, V53)."),
    "Cpk Sigma": (
        START + "RETURN\n\tDIVIDE(DIVIDE(" + RANGES + "), 1.128)",
        "Short-term standard deviation: mean moving range / 1.128, between consecutive values of the days "
        "selected, without the range to the value before them, as QDA (V53)."),
    "TS Sigma": (None, "Sigma = average moving range / 1.128 (d2 for n = 2): moving ranges between consecutive values "
                       "of each characteristic among the values of the filters, in the time order of the "
                       "measurements (TS Measured At, then TS Seq; V51: computed at display)."),
}
COLUMNS = {  # name: description of the kept columns whose text spoke of the removed ones
    "Measured At": "Date and time of that measured value as QDA shows them (posting_date and posting_time, local "
                   "time of the plant): the axis of the trend chart (V53). On part of the older data, Databricks "
                   "can be one hour behind QDA. Empty on the other rows.",
    "TS Measured At": "Date and time of the trial value as QDA shows them (posting_date and posting_time, local time "
                      "of the plant): the axis of Trend Analysis and, with TS Seq, the time order of the moving "
                      "ranges of TS Sigma (V53). Empty outside the trial rows.",
    "TS Seq": "1, 2... among the trial values of the same characteristic at the same time (date_time), in the order "
              "of the inspections: with TS Measured At, the order of the moving ranges of TS Sigma; identical values "
              "stay apart (V51). Empty outside the trial rows.",
}
NEW_COLUMNS = [  # inserted after Cpk Goal, in this order
    {"name": "Cpk Start Range", "dataType": "double",
     "description": "On the rows of the Cpk sums: moving range of the value of that day whose previous value is on "
                    "an earlier day (posting_date), usually the first value of the day. The Cpk measures leave it "
                    "out when that previous value is before the first date of the filters, as QDA (V53). Empty "
                    "elsewhere.",
     "isHidden": True, "summarizeBy": "none", "sourceColumn": "Cpk Start Range", "formatString": "0.######",
     "displayFolder": "Cpk sums", "annotations": [{"name": "SummarizationSetBy", "value": "Automatic"}]},
    {"name": "Cpk Start Prev Date", "dataType": "dateTime",
     "description": "Date (posting_date) of the previous value of Cpk Start Range: before the first date of the "
                    "filters, that value is outside the selection (V53). Empty elsewhere.",
     "isHidden": True, "summarizeBy": "none", "sourceColumn": "Cpk Start Prev Date", "formatString": "dd/MM/yyyy",
     "displayFolder": "Cpk sums", "annotations": [{"name": "SummarizationSetBy", "value": "Automatic"},
                                                  {"name": "UnderlyingDateTimeDataType", "value": "Date"}]},
]


def edit_lines(text, edits, quote):
    """Applies (kind, anchor, lines) to the M text: each anchor is in exactly one line. With `quote`, the new lines
    are SQL, written as M strings of the list that Text.Combine joins."""
    for kind, anchor, new in edits:
        lines = text.split("\n")
        found = [i for i, x in enumerate(lines) if anchor in x]
        if len(found) != 1:
            sys.exit(f"{len(found)} lines of the query contain {anchor!r}")
        i = found[0]
        indent = re.match(r"\s*", lines[i]).group(0)
        made = [indent + ('"' + s.replace('"', '""') + '",' if quote else s) for s in new]
        if kind == "after":
            lines[i + 1:i + 1] = made
        elif kind == "replace":
            lines[i:i + 1] = made
        else:
            del lines[i]
        text = "\n".join(lines)
    return text


def change_query(m):
    return edit_lines(edit_lines(m, QUERY_EDITS, quote=True), TYPE_EDITS, quote=False)


def without_columns(expr):
    """DAX of the measures: REMOVEFILTERS of a time column and of its QDA twin keeps the time column; the other
    references to a removed column (TS Sigma) use its replacement."""
    for gone, kept in AXES.items():
        expr = expr.replace(f"REMOVEFILTERS('{T}'[{kept}], '{T}'[{gone}])", f"REMOVEFILTERS('{T}'[{kept}])")
        expr = expr.replace(f"'{T}'[{gone}]", f"'{T}'[{kept}]")
    return expr


def prune_linguistic(content):
    """Q&A metadata (generated by Desktop): forgets the entities of the removed columns and the relationships that
    use them."""
    if not isinstance(content, dict):
        return

    def binds_gone(b):
        return b.get("ConceptualEntity") == T and b.get("ConceptualProperty") in AXES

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
        sys.exit(f"the Q&A metadata still uses a removed column: {str(left[0])[:200]}")
    return len(gone)


def change_model(db):
    model = db["model"]
    tables = {t["name"]: t for t in model["tables"]}
    qt = tables[T]
    names = [c["name"] for c in qt["columns"]]
    if "Cpk Start Range" in names:
        sys.exit("this file already has Cpk Start Range: V53 is already applied")
    missing = [c for c in AXES if c not in names]
    if missing:
        sys.exit(f"columns not found: {missing}")
    unknown = v52.unknown_references(model)
    qt["refreshPolicy"]["sourceExpression"] = change_query(qt["refreshPolicy"]["sourceExpression"])
    for p in qt["partitions"]:
        p["source"]["expression"] = change_query(p["source"]["expression"])
    print(f"query: {len(QUERY_EDITS) + len(TYPE_EDITS)} edits, in the refresh policy and {len(qt['partitions'])} "
          "partition(s)")
    qt["columns"] = [c for c in qt["columns"] if c["name"] not in AXES]
    after = next(i for i, c in enumerate(qt["columns"]) if c["name"] == "Cpk Goal")
    qt["columns"][after + 1:after + 1] = [dict(c, lineageTag=str(uuid.uuid4())) for c in NEW_COLUMNS]
    for c in qt["columns"]:
        if c["name"] in COLUMNS:
            c["description"] = COLUMNS[c["name"]]
    changed = []
    for t in model["tables"]:
        for m in t.get("measures", []):
            expr = m["expression"]
            expr = "\n".join(expr) if isinstance(expr, list) else expr
            new = without_columns(expr)
            if new != expr:
                m["expression"] = new
                changed.append(m["name"])
    print(f"measures that used the removed columns: {len(changed)} ({', '.join(changed)})")
    measures = {m["name"]: m for m in qt["measures"]}
    for name, (expr, desc) in MEASURES.items():
        if expr:
            measures[name]["expression"] = expr
        measures[name]["description"] = desc
    for culture in model.get("cultures", []):
        n = prune_linguistic(culture.get("linguisticMetadata", {}).get("content"))
        print(f"Q&A metadata ({culture.get('name')}): {n} entities removed")
    gone = re.compile("|".join(re.escape(c) for c in AXES) + "|measured_at_qda", re.I)
    left = [path for path, text in v52.strings(model) if gone.search(text)]  # DAX, M, descriptions, Q&A
    if left:
        sys.exit(f"still referring to a removed column: {left[:5]}")
    broken = sorted(v52.unknown_references(model) - unknown)
    if broken:
        sys.exit(f"DAX referring to columns or measures that do not exist: {broken}")
    print(f"DAX references: all known ({len(unknown)} local names of table constructors, as in the source)")


def change_report(defs):
    """The category axis and its sort: the removed column becomes its replacement."""
    done = []
    for key, doc in defs.items():
        hits = 0
        for o in pkg.walk(doc):
            if isinstance(o, dict) and o.get("Property") in AXES:
                o["Property"] = AXES[o["Property"]]
                hits += 1
            for k in ("queryRef", "nativeQueryRef"):
                v = o.get(k) if isinstance(o, dict) else None
                if isinstance(v, str):
                    for gone, kept in AXES.items():
                        if v in (gone, f"{T}.{gone}"):
                            o[k] = v.replace(gone, kept)
                            hits += 1
        if hits:
            done.append((key, hits))
    for key, hits in done:
        print(f"report: {hits} references changed in {key}")
    if len(done) != 2:
        sys.exit(f"expected the two trend charts, found {len(done)} visuals")
    left = [k for k, d in defs.items() if re.search("|".join(AXES), json.dumps(d, ensure_ascii=False))]
    if left:
        sys.exit(f"the report still refers to a removed column: {left}")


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
