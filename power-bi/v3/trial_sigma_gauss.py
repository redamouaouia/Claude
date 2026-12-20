"""V58: sigma of the Trial pages over the whole characteristic, and no Gaussian curve without a specification limit
(check of the Gaussian curve against the specification, Capability Gaussian page, visual CA01).

- [TS Sigma] (StDev, X-3σ, X+3σ, Cp and Cpk of the three Trial analysis pages): the moving ranges follow the values
  of the characteristic as the filters name it (TS Key: plant, inspection plan, test name, characteristic) in the time
  order of the measurements. Until V57 the series started again at each test number ('Quality Tracker'[Test]); the
  specification takes the previous value by date, then inspection number, with no cut.
- Gaussian curve: drawn only when the characteristic has at least one specification limit (LSL or USL). Without any
  limit the capability cannot be calculated, and the specification asks for a warning instead of the chart ("Chart
  displayed only when selection is valid for capability calculation"). New measure [TS Gauss Shown]; the measures of
  the chart use it instead of [TS Gauss Valid]; the message in the middle of the empty chart and its subtitle say why.
  With one limit only, the chart stays (one-sided Cpk in the specification). The sigma ranges chart is still drawn
  without limits; its ranges follow the new sigma, like the X-3σ and X+3σ lines of the Trend Analyses chart.

The report does not change. Input: the user's .pbix (pbix_model.py rebuilds its model) or the V57 template (.pbit);
the changed model is checked by TOM.

Usage (python of the venv that has pbixray and Pillow, the .NET 8 SDK for tools/tmdl2json):
    python3 -I trial_sigma_gauss.py <V57 .pbix or .pbit> <output .pbit>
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
import cpk_goal_from_method as v52  # noqa: E402  (helpers: tom_schema, unknown_references)
import pbit_package as pkg  # noqa: E402
import pbix_model  # noqa: E402

T = "Quality Tracker"
SIGMA = "TS Sigma"
VALID, SHOWN = "TS Gauss Valid", "TS Gauss Shown"
CHART = ["TS Gauss Count", "TS Gauss Curve", "TS Gauss Class", "TS Gauss IT Min", "TS Gauss IT Max", "TS Gauss Mean",
         "TS Gauss Minus 3 Sigma", "TS Gauss Plus 3 Sigma", "TS Gauss Axis Min", "TS Gauss Axis Max"]
HINT, SUBTITLE = "TS Gauss Hint", "TS Gauss Subtitle"
NO_LIMIT = "No specification limit (LSL or USL) for this characteristic: the capability cannot be calculated"
# (measure, pattern of the V57 text, replacement): each pattern must match once; \s+ stands for any spacing
EDITS = [
    (SIGMA, r"('Quality Tracker'\[Characteristic\],)(\s+)('Quality Tracker'\[TS Measured At\],)",
     r"\1\2'Quality Tracker'[TS Key],\2\3"),
    (SIGMA, r"PARTITIONBY\(\s*'Quality Tracker'\[Plant\],\s*'Quality Tracker'\[Part\],\s*'Quality Tracker'\[Test\],"
            r"\s*'Quality Tracker'\[Characteristic\]\s*\)",
     "PARTITIONBY('Quality Tracker'[TS Key])"),
    (HINT, r'(\[TS Gauss Valid\] <> 1, "Not enough spread for a distribution: at least two different values are '
           r'needed",)(\s+)("")',
     r'\1\2[TS Gauss Shown] <> 1, "' + NO_LIMIT + r'",\2\3'),
    (SUBTITLE, r'(\[TS Gauss Valid\] <> 1, _line & " · not enough spread for a distribution \(at least two different '
               r'values\)",)(\s+)(_line\s*\))',
     r'\1\2[TS Gauss Shown] <> 1, _line & " · no specification limit (LSL or USL): no capability",\2\3'),
] + [(name, r"\[TS Gauss Valid\] = 1", "[TS Gauss Shown] = 1") for name in CHART]
DESCRIPTIONS = {
    SIGMA: "Sigma = average moving range / 1.128 (d2 for n = 2): moving ranges between consecutive values of the "
           "characteristic (TS Key: plant, inspection plan, test name, characteristic) among the values of the "
           "filters, in the time order of the measurements (TS Measured At, then TS Seq, then the inspection). V51: "
           "computed at display; V58: one series per characteristic, no longer cut at each test number, as in the "
           "specification (previous value by date, then inspection number).",
    HINT: "Message in the middle of the empty Gaussian curve: what to select, or why the chart is empty (not enough "
          "spread, no specification limit); an empty text when the chart has its characteristic.",
    SUBTITLE: "Subtitle of the Gaussian curve: the characteristic shown and its number of values, or what to select, "
              "or why the chart is empty.",
}
SHOWN_MEASURE = {
    "name": SHOWN,
    "expression": f"IF([{VALID}] = 1 && (NOT ISBLANK([TS IT Min]) || NOT ISBLANK([TS IT Max])), 1)",
    "formatString": "0",
    "description": "1 when the Gaussian curve is drawn: TS Gauss Valid and at least one specification limit (LSL or "
                   "USL). Without any limit the capability cannot be calculated, and the specification asks for a "
                   "warning instead of the chart (V58). One limit is enough: one-sided Cpk.",
}


def text(e):
    return "\n".join(e) if isinstance(e, list) else e


def change_model(db):
    model = db["model"]
    qt = next(t for t in model["tables"] if t["name"] == T)
    measures = {m["name"]: m for m in qt["measures"]}
    if SHOWN in measures:
        sys.exit(f"this model already has [{SHOWN}]: V58 is already applied")
    missing = [n for n in [SIGMA, VALID, HINT, SUBTITLE, "TS IT Min", "TS IT Max", *CHART] if n not in measures]
    if missing:
        sys.exit(f"measures not found: {missing}")
    unknown = v52.unknown_references(model)
    for name, pattern, new in EDITS:
        expr, n = re.subn(pattern, new, text(measures[name]["expression"]))
        if n != 1:
            sys.exit(f"[{name}]: {n} matches of {pattern!r}, 1 expected (not the V57 measure)")
        measures[name]["expression"] = expr
    left = [n for n in CHART if f"[{VALID}]" in text(measures[n]["expression"])]
    if left or "PARTITIONBY('Quality Tracker'[TS Key])" not in text(measures[SIGMA]["expression"]):
        sys.exit(f"unexpected measures after the changes: {left or SIGMA}")
    for name, description in DESCRIPTIONS.items():
        measures[name]["description"] = description
    valid = measures[VALID]
    at = qt["measures"].index(valid) + 1
    folder = valid.get("displayFolder")
    qt["measures"].insert(at, dict(SHOWN_MEASURE, lineageTag=str(uuid.uuid4()), displayFolder=folder))
    broken = sorted(v52.unknown_references(model) - unknown)
    if broken:
        sys.exit(f"DAX referring to columns or measures that do not exist: {broken}")
    print(f"measures: [{SIGMA}] over the characteristic (TS Key), [{SHOWN}] added (folder {folder}), {len(CHART)}"
          f" measures of the Gaussian curve on [{SHOWN}], [{HINT}] and [{SUBTITLE}] with the no-limit case")
    print(f"DAX references: all known ({len(unknown)} local names of table constructors, as in the source)")


def read_model(zin, src):
    """The model as TMSL: rebuilt from the .pbix, or the DataModelSchema of the .pbit."""
    if "DataModel" in zin.namelist():
        return pbix_model.convert(src)
    return json.loads(zin.read("DataModelSchema").decode("utf-16-le").lstrip("\ufeff"))


def main(src, dst):
    with zipfile.ZipFile(src) as zin, tempfile.TemporaryDirectory() as tmp:
        db = read_model(zin, src)
        change_model(db)
        model_path, schema_path = pathlib.Path(tmp, "model.json"), pathlib.Path(tmp, "DataModelSchema")
        model_path.write_text(json.dumps(db, ensure_ascii=False), encoding="utf-8")
        schema = v52.tom_schema(model_path, schema_path)
        defs = pkg.definitions(zin)
        pkg.check_fields(defs, schema)
        diagram = json.loads(zin.read("DiagramLayout").decode("utf-16-le").lstrip("\ufeff"))
        pkg.write_template(zin, defs, {}, (), dst, schema_path, diagram)
    print(f"written: {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
