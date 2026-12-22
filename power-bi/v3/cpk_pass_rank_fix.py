"""V61: two display fixes on Capability, in the model only (the pages do not change).

- [Cpk Pass %] (card "Cpk pass %"): 0 % when no characteristic reaches its goal. COUNTROWS of an empty table is
  blank, so the share was blank and the card showed "--" when every characteristic failed. It stays blank when no
  characteristic has a Cpk, as [Cpk Pass] and [Cpk Fail] do. [Cpk Fail %] (1 - [Cpk Pass %]) gives 100 % instead of
  blank in that case.
- [Cpk Detail Order] (column # of the Cpk detail table, which is sorted on it): the Cpk is rounded to 6 decimals
  before the rows are compared. Each row is ranked by counting the rows of the table with a worse Cpk; the Cpk of
  the row and the Cpk of the same row in that count are computed twice, with sums of decimal numbers that the engine
  can add in a different order (several partitions in the service), and may differ in the last digit. The row then
  counted itself as worse and the only row of a table was numbered 2.

Input: the user's .pbix (pbix_model.py rebuilds its model) or the V60 template (.pbit); the changed model is
checked by TOM.

Usage (python of the venv that has pbixray, the .NET 8 SDK for tools/tmdl2json, and Microsoft's visual catalog):
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data \
        python3 -I cpk_pass_rank_fix.py <V60 .pbix or .pbit> "out/QDA Visual Management V61.pbit"
"""
import json
import os
import pathlib
import sys
import tempfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cpk_goal_from_method as v52  # noqa: E402  (helpers: tom_schema, unknown_references)
import pbit_package as pkg  # noqa: E402
import two_decimals_labels_name as v59  # noqa: E402  (helper: read_model)

T = "Quality Tracker"
GROUPS = ("VAR g = FILTER(ADDCOLUMNS(VALUES('Quality Tracker'[Cpk Group]), \"@cpk\", [Cpk Value], \"@goal\", "
          "[Cpk Threshold]), NOT ISBLANK([@cpk]))\n")
ROWS = ("ALLSELECTED('Quality Tracker'[Plant], 'Quality Tracker'[Characteristic], 'Quality Tracker'[Part], "
        "'Quality Tracker'[Process Name])")

MEASURES = {  # name: (V60 expression, V61 expression, V61 description)
    "Cpk Pass %": (
        GROUPS + "RETURN\n\tDIVIDE(COUNTROWS(FILTER(g, [@cpk] >= [@goal])), COUNTROWS(g))",
        GROUPS + "RETURN\n\tIF(NOT ISEMPTY(g), DIVIDE(COUNTROWS(FILTER(g, [@cpk] >= [@goal])) + 0, COUNTROWS(g)))",
        ("Share of characteristics with Cpk at or above their goal (Method in QDA, 1.33 if none): 0 % when none "
         "reaches it, blank when no characteristic has a Cpk (V61)."),
    ),
    "Cpk Detail Order": (
        ("VAR r = [Cpk Detail Rank]\n"
         "VAR _rows =\n\tFILTER(\n\t\tADDCOLUMNS(\n\t\t\t" + ROWS + ",\n\t\t\t\"@r\", [Cpk Detail Rank]\n\t\t),\n"
         "\t\tNOT ISBLANK([@r])\n\t)\n"
         "RETURN\n\tIF(NOT ISBLANK(r), COUNTROWS(FILTER(_rows, [@r] > r)) + 1)"),
        ("VAR _cpk = [Cpk Detail Rank]\n"
         "VAR r = IF(NOT ISBLANK(_cpk), ROUND(_cpk, 6))\n"
         "VAR _rows =\n\tFILTER(\n\t\tADDCOLUMNS(\n\t\t\t" + ROWS + ",\n"
         "\t\t\t\"@r\", VAR _c = [Cpk Detail Rank] RETURN IF(NOT ISBLANK(_c), ROUND(_c, 6))\n\t\t),\n"
         "\t\tNOT ISBLANK([@r])\n\t)\n"
         "RETURN\n\tIF(NOT ISBLANK(r), COUNTROWS(FILTER(_rows, [@r] > r)) + 1)"),
        ("Column # of the detail table, which is sorted on it: rank of the row among the rows of the table (plant, "
         "characteristic, part, test), 1 for the lowest Cpk, or for the highest when Pass alone is chosen. The Cpk is "
         "rounded to 6 decimals before the comparison, so that a row never counts itself (V61)."),
    ),
}


def text(e):
    return "\n".join(e) if isinstance(e, list) else (e or "")


def same(a, b):
    return " ".join(text(a).split()) == " ".join(text(b).split())


def change_model(db):
    model = db["model"]
    qt = next(t for t in model["tables"] if t["name"] == T)
    measures = {m["name"]: m for m in qt["measures"]}
    unknown = v52.unknown_references(model)
    for name, (old, new, description) in MEASURES.items():
        expr = measures[name]["expression"]
        if same(expr, new):
            sys.exit(f"[{name}] already has its V61 expression: V61 is already applied")
        if not same(expr, old):
            sys.exit(f"[{name}]: not the V60 measure:\n{text(expr)}")
        measures[name]["expression"] = new
        measures[name]["description"] = description
    if v52.unknown_references(model) != unknown:
        sys.exit("the DAX references changed")
    print(f"measures: {', '.join(f'[{n}]' for n in MEASURES)} (expression and description); the pages do not change")


def main(src, dst):
    catalog = os.environ.get("PBI_VISUAL_SCHEMA_DIR", "")
    if not pathlib.Path(catalog, "capabilities.json").is_file():
        sys.exit("PBI_VISUAL_SCHEMA_DIR: the data folder of @microsoft/powerbi-core-visual-schema is needed")
    with zipfile.ZipFile(src) as zin, tempfile.TemporaryDirectory() as tmp:
        db = v59.read_model(zin, src)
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
