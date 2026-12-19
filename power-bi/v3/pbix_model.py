"""Model of a Power BI file (.pbix) as TMSL, the format of the DataModelSchema entry of a template (.pbit).

Since V52 the report is changed from the user's .pbix instead of being regenerated: the scripts of V30 to V51 were
never committed. A .pbix keeps its model in the DataModel entry, whose definitions are a SQLite database
(metadata.sqlitedb). This module reads it with pbixray and rebuilds the TMSL of the objects the report uses: tables,
columns, measures, partitions, the incremental refresh policy, calculation groups, field parameters, relationships,
M parameters, cultures and annotations. Any other kind of object stops the conversion instead of being dropped.

The result must go through tools/tmdl2json (Tabular Object Model, Power BI mode), which checks it and writes the
DataModelSchema. Usage: python3 -I pbix_model.py <file.pbix> <model.json>
"""
import json
import re
import sqlite3
import sys
import tempfile

# Tabular Object Model enum values, as stored in metadata.sqlitedb (checked against the TOM assembly).
DATA_TYPES = {2: "string", 6: "int64", 8: "double", 9: "dateTime", 10: "decimal", 11: "boolean", 17: "binary",
              20: "variant"}
SUMMARIZE = {1: "default", 2: "none", 3: "sum", 4: "min", 5: "max", 6: "count", 7: "average", 8: "distinctCount"}
COLUMN_TYPES = {1: "data", 2: "calculated", 3: "rowNumber", 4: "calculatedTableColumn"}
ALIGNMENT = {1: "default", 2: "left", 3: "right", 4: "center"}
ENCODING = {0: "default", 1: "hash", 2: "value"}
SOURCES = {2: "calculated", 4: "m", 7: "calculationGroup"}
MODES = {0: "import", 1: "directQuery", 2: "default", 3: "push", 4: "dual", 5: "directLake"}
CARDINALITY = {1: "one", 2: "many"}
CROSS_FILTER = {1: "oneDirection", 2: "bothDirections", 3: "automatic"}
SECURITY_FILTER = {1: "oneDirection", 2: "bothDirections", 3: "none"}
DATE_JOIN = {1: "dateAndTime", 2: "datePartOnly"}
GRANULARITY = {0: "day", 1: "month", 2: "quarter", 3: "year"}
SOURCE_VERSIONS = {0: "powerBI_V1", 1: "powerBI_V2", 2: "powerBI_V3"}
# ObjectType of annotations, extended properties and format string definitions
MODEL, TABLE, COLUMN, MEASURE, EXPRESSION, CALC_ITEM = 1, 3, 4, 8, 41, 47

# Tables of metadata.sqlitedb that this module converts, or that hold storage and engine state only.
HANDLED = {"Model", "Table", "Column", "Measure", "Partition", "Expression", "RefreshPolicy", "Relationship",
           "CalculationGroup", "CalculationItem", "FormatStringDefinition", "ExtendedProperty", "RelatedColumnDetails",
           "GroupByColumn", "Culture", "LinguisticMetadata", "Annotation", "AttributeHierarchy", "DBPROPERTIES"}
STORAGE = re.compile(r"Storage|StorageFile|StorageFolder$")


def metadata_db(pbix, folder):
    """(path of metadata.sqlitedb saved in `folder`, compatibility level) of a .pbix."""
    from pbixray.core import PBIXRay
    from pbixray.utils import get_data_slice
    model = PBIXRay(pbix)
    data_model = model._data_model
    path = f"{folder}/metadata.sqlitedb"
    with open(path, "wb") as f:
        f.write(bytes(get_data_slice(data_model, "metadata.sqlitedb")))
    level = None
    for entry in data_model.file_log:
        if entry["FileName"].endswith(".db.xml"):
            raw = bytes(get_data_slice(data_model, entry["FileName"]))
            text = raw.decode("utf-16-le" if raw[1:2] == b"\x00" else "utf-8", "ignore")
            found = re.search(r"CompatibilityLevel>(\d+)<", text)
            level = int(found.group(1)) if found else None
    if not level:
        sys.exit("compatibility level not found in the model backup")
    return path, level


def rows(con, sql, *args):
    return [dict(r) for r in con.execute(sql, args)]


def put(obj, key, value, default=None):
    """obj[key] = value unless value is empty or the TOM default."""
    if value is not None and value != "" and value != default:
        obj[key] = value


def model_json(con, level, name="Quality Dashboard"):
    """TMSL database (dict) from an open metadata.sqlitedb."""
    for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'"):
        if table not in HANDLED and not STORAGE.search(table):
            if con.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]:
                sys.exit(f"metadata table {table} is not converted by pbix_model.py: extend it before going on")

    def extras(kind, oid):
        out = {}
        ann = [{"name": a["Name"], "value": a["Value"]} for a in
               rows(con, "SELECT Name, Value FROM Annotation WHERE ObjectType = ? AND ObjectID = ? ORDER BY ID", kind, oid)]
        put(out, "annotations", ann or None)
        ext = [{"type": "json" if e["Type"] == 1 else "string", "name": e["Name"],
                "value": json.loads(e["Value"]) if e["Type"] == 1 else e["Value"]} for e in
               rows(con, "SELECT Name, Type, Value FROM ExtendedProperty WHERE ObjectType = ? AND ObjectID = ? ORDER BY ID",
                    kind, oid)]
        put(out, "extendedProperties", ext or None)
        return out

    def format_definition(kind, oid):
        found = rows(con, "SELECT Expression FROM FormatStringDefinition WHERE ObjectType = ? AND ObjectID = ?", kind, oid)
        return {"expression": found[0]["Expression"]} if found else None

    tables = rows(con, 'SELECT * FROM "Table" WHERE SystemFlags & 1 = 0 ORDER BY ID')
    table_names = {t["ID"]: t["Name"] for t in tables}
    columns = rows(con, 'SELECT * FROM "Column" ORDER BY ID')
    column_names = {c["ID"]: c["ExplicitName"] or c["InferredName"] for c in columns}
    out_tables = []
    for t in tables:
        tj = {"name": t["Name"]}
        put(tj, "description", t["Description"])
        put(tj, "dataCategory", t["DataCategory"])
        put(tj, "isHidden", bool(t["IsHidden"]), False)
        put(tj, "isPrivate", bool(t["IsPrivate"]), False)
        put(tj, "showAsVariationsOnly", bool(t["ShowAsVariationsOnly"]), False)
        put(tj, "excludeFromModelRefresh", bool(t["ExcludeFromModelRefresh"]), False)
        put(tj, "lineageTag", t["LineageTag"])
        put(tj, "sourceLineageTag", t["SourceLineageTag"])
        if t["CalculationGroupID"]:
            group = rows(con, "SELECT * FROM CalculationGroup WHERE ID = ?", t["CalculationGroupID"])[0]
            items = []
            for i in rows(con, "SELECT * FROM CalculationItem WHERE CalculationGroupID = ? ORDER BY Ordinal, ID",
                          group["ID"]):
                ij = {"name": i["Name"]}
                put(ij, "description", i["Description"])
                ij["expression"] = i["Expression"]
                put(ij, "ordinal", i["Ordinal"], -1)
                put(ij, "formatStringDefinition", format_definition(CALC_ITEM, i["ID"]))
                items.append(ij)
            cg = {}
            put(cg, "description", group["Description"])
            put(cg, "precedence", group["Precedence"], 0)
            cg["calculationItems"] = items
            tj["calculationGroup"] = cg
        if t["RefreshPolicyID"]:
            p = rows(con, "SELECT * FROM RefreshPolicy WHERE ID = ?", t["RefreshPolicyID"])[0]
            if p["PolicyType"] != 0:
                sys.exit(f"refresh policy type {p['PolicyType']} of {t['Name']} is not converted")
            pj = {"policyType": "basic", "rollingWindowGranularity": GRANULARITY[p["RollingWindowGranularity"]],
                  "rollingWindowPeriods": p["RollingWindowPeriods"],
                  "incrementalGranularity": GRANULARITY[p["IncrementalGranularity"]],
                  "incrementalPeriods": p["IncrementalPeriods"]}
            put(pj, "incrementalPeriodsOffset", p["IncrementalPeriodsOffset"], 0)
            put(pj, "mode", {0: None, 1: "hybrid"}[p["Mode"]])
            put(pj, "pollingExpression", p["PollingExpression"])
            pj["sourceExpression"] = p["SourceExpression"]
            tj["refreshPolicy"] = pj
        cols = []
        for c in (c for c in columns if c["TableID"] == t["ID"] and c["Type"] != 3):
            cj = {"name": c["ExplicitName"] or c["InferredName"]}
            kind = COLUMN_TYPES[c["Type"]]
            put(cj, "type", kind, "data")
            data_type = c["ExplicitDataType"] if c["ExplicitDataType"] != 1 else c["InferredDataType"]
            cj["dataType"] = DATA_TYPES[data_type]
            if kind == "calculatedTableColumn":
                cj["isNameInferred"] = c["ExplicitName"] is None
                cj["isDataTypeInferred"] = c["ExplicitDataType"] == 1
            put(cj, "description", c["Description"])
            put(cj, "dataCategory", c["DataCategory"])
            put(cj, "isHidden", bool(c["IsHidden"]), False)
            put(cj, "isUnique", bool(c["IsUnique"]), False)
            put(cj, "isKey", bool(c["IsKey"]), False)
            put(cj, "isNullable", bool(c["IsNullable"]), True)
            put(cj, "alignment", ALIGNMENT[c["Alignment"]], "default")
            put(cj, "tableDetailPosition", c["TableDetailPosition"], -1)
            put(cj, "isDefaultLabel", bool(c["IsDefaultLabel"]), False)
            put(cj, "isDefaultImage", bool(c["IsDefaultImage"]), False)
            put(cj, "summarizeBy", SUMMARIZE[c["SummarizeBy"]], "default")
            if kind == "calculated":
                cj["expression"] = c["Expression"]
            else:
                put(cj, "sourceColumn", c["SourceColumn"])
            put(cj, "formatString", c["FormatString"])
            put(cj, "isAvailableInMdx", bool(c["IsAvailableInMDX"]), True)
            put(cj, "keepUniqueRows", bool(c["KeepUniqueRows"]), False)
            put(cj, "displayOrdinal", c["DisplayOrdinal"], 0)
            put(cj, "sourceProviderType", c["SourceProviderType"])
            put(cj, "displayFolder", c["DisplayFolder"])
            put(cj, "encodingHint", ENCODING[c["EncodingHint"]], "default")
            put(cj, "lineageTag", c["LineageTag"])
            put(cj, "sourceLineageTag", c["SourceLineageTag"])
            if c["SortByColumnID"]:
                cj["sortByColumn"] = column_names[c["SortByColumnID"]]
            if c["AlternateOfID"]:
                sys.exit(f"column {cj['name']} has an aggregation (AlternateOf): not converted")
            if c["RelatedColumnDetailsID"]:
                groups = rows(con, "SELECT GroupingColumnID FROM GroupByColumn WHERE RelatedColumnDetailsID = ? "
                                   "ORDER BY ID", c["RelatedColumnDetailsID"])
                cj["relatedColumnDetails"] = {"groupByColumns": [{"groupingColumn": column_names[g["GroupingColumnID"]]}
                                                                 for g in groups]}
            cj.update(extras(COLUMN, c["ID"]))
            cols.append(cj)
        tj["columns"] = cols
        parts = []
        for p in rows(con, "SELECT * FROM Partition WHERE TableID = ? ORDER BY ID", t["ID"]):
            if p["Type"] not in SOURCES or p["QueryGroupID"] or p["DataSourceID"] or p["ExpressionSourceID"]:
                sys.exit(f"partition {p['Name']} of {t['Name']} (type {p['Type']}) is not converted")
            source = {"type": SOURCES[p["Type"]]}
            if p["Type"] != 7:
                source["expression"] = p["QueryDefinition"]
            pj = {"name": p["Name"]}
            put(pj, "description", p["Description"])
            pj["mode"] = MODES[p["Mode"]]
            put(pj, "dataView", {0: "full", 1: "sample", 3: None}[p["DataView"]])
            pj["source"] = source
            parts.append(pj)
        tj["partitions"] = parts
        measures = []
        for m in rows(con, "SELECT * FROM Measure WHERE TableID = ? ORDER BY ID", t["ID"]):
            if m["KPIID"] or m["DetailRowsDefinitionID"]:
                sys.exit(f"measure {m['Name']} has a KPI or detail rows: not converted")
            mj = {"name": m["Name"]}
            put(mj, "description", m["Description"])
            mj["expression"] = m["Expression"]
            put(mj, "formatString", m["FormatString"])
            put(mj, "isHidden", bool(m["IsHidden"]), False)
            put(mj, "displayFolder", m["DisplayFolder"])
            put(mj, "dataCategory", m["DataCategory"])
            put(mj, "lineageTag", m["LineageTag"])
            put(mj, "sourceLineageTag", m["SourceLineageTag"])
            put(mj, "formatStringDefinition", format_definition(MEASURE, m["ID"]))
            mj.update(extras(MEASURE, m["ID"]))
            measures.append(mj)
        put(tj, "measures", measures or None)
        tj.update(extras(TABLE, t["ID"]))
        out_tables.append(tj)

    relationships = []
    for r in rows(con, "SELECT * FROM Relationship ORDER BY ID"):
        if r["Type"] != 1:
            sys.exit(f"relationship {r['Name']} of type {r['Type']} is not converted")
        rj = {"name": r["Name"]}
        put(rj, "isActive", bool(r["IsActive"]), True)
        put(rj, "crossFilteringBehavior", CROSS_FILTER[r["CrossFilteringBehavior"]], "oneDirection")
        put(rj, "joinOnDateBehavior", DATE_JOIN[r["JoinOnDateBehavior"]], "dateAndTime")
        put(rj, "relyOnReferentialIntegrity", bool(r["RelyOnReferentialIntegrity"]), False)
        put(rj, "securityFilteringBehavior", SECURITY_FILTER[r["SecurityFilteringBehavior"]], "oneDirection")
        rj.update({"fromTable": table_names[r["FromTableID"]], "fromColumn": column_names[r["FromColumnID"]],
                   "toTable": table_names[r["ToTableID"]], "toColumn": column_names[r["ToColumnID"]]})
        put(rj, "fromCardinality", CARDINALITY[r["FromCardinality"]], "many")
        put(rj, "toCardinality", CARDINALITY[r["ToCardinality"]], "one")
        relationships.append(rj)

    expressions = []
    for e in rows(con, "SELECT * FROM Expression ORDER BY ID"):
        if e["Kind"] != 0 or e["QueryGroupID"] or e["ParameterValuesColumnID"] or e["ExpressionSourceID"]:
            sys.exit(f"expression {e['Name']} is not converted")
        ej = {"name": e["Name"]}
        put(ej, "description", e["Description"])
        ej.update({"kind": "m", "expression": e["Expression"]})
        put(ej, "lineageTag", e["LineageTag"])
        put(ej, "sourceLineageTag", e["SourceLineageTag"])
        put(ej, "remoteParameterName", e["RemoteParameterName"])
        ej.update(extras(EXPRESSION, e["ID"]))
        expressions.append(ej)

    m = rows(con, "SELECT * FROM Model")[0]
    model = {"culture": m["Culture"]}
    put(model, "collation", m["Collation"])
    put(model, "description", m["Description"])
    put(model, "defaultMode", MODES[m["DefaultMode"]], "import")
    if m["DataAccessOptions"]:
        model["dataAccessOptions"] = json.loads(m["DataAccessOptions"])
    model["defaultPowerBIDataSourceVersion"] = SOURCE_VERSIONS[m["DefaultPowerBIDataSourceVersion"]]
    put(model, "discourageImplicitMeasures", bool(m["DiscourageImplicitMeasures"]), False)
    put(model, "forceUniqueNames", bool(m["ForceUniqueNames"]), False)
    put(model, "sourceQueryCulture", m["SourceQueryCulture"])
    put(model, "valueFilterBehavior", {0: None, 1: "independent", 2: "coalesced"}[m["ValueFilterBehavior"]])
    model["tables"] = out_tables
    put(model, "relationships", relationships or None)
    cultures = []
    for c in rows(con, "SELECT * FROM Culture ORDER BY ID"):
        cj = {"name": c["Name"]}
        for lm in rows(con, "SELECT * FROM LinguisticMetadata WHERE ID = ?", c["LinguisticMetadataID"]):
            content = json.loads(lm["Content"]) if lm["ContentType"] == 1 else lm["Content"]
            cj["linguisticMetadata"] = {"content": content, "contentType": "json" if lm["ContentType"] == 1 else "xml"}
        cultures.append(cj)
    put(model, "cultures", cultures or None)
    put(model, "expressions", expressions or None)
    model.update(extras(MODEL, m["ID"]))

    # every annotation and extended property must belong to an object written above
    written = {(TABLE, t["ID"]) for t in tables} | {(EXPRESSION, e["ID"]) for e in rows(con, "SELECT ID FROM Expression")}
    written |= {(COLUMN, c["ID"]) for c in columns if c["TableID"] in table_names and c["Type"] != 3}
    written |= {(MEASURE, x["ID"]) for x in rows(con, "SELECT ID FROM Measure")} | {(MODEL, m["ID"])}
    written |= {(CALC_ITEM, x["ID"]) for x in rows(con, "SELECT ID FROM CalculationItem")}
    for source in ("Annotation", "ExtendedProperty", "FormatStringDefinition"):
        for a in rows(con, f"SELECT ObjectType, ObjectID FROM {source}"):
            if (a["ObjectType"], a["ObjectID"]) not in written:
                sys.exit(f"{source} on object type {a['ObjectType']} id {a['ObjectID']} is not converted")
    return {"name": name, "compatibilityLevel": level, "model": model}


def convert(pbix):
    with tempfile.TemporaryDirectory() as folder:
        path, level = metadata_db(pbix, folder)
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        try:
            return model_json(con, level)
        finally:
            con.close()


if __name__ == "__main__":
    db = convert(sys.argv[1])
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=1)
    model = db["model"]
    print(f"compatibilityLevel {db['compatibilityLevel']}: {len(model['tables'])} tables, "
          f"{sum(len(t['columns']) for t in model['tables'])} columns, "
          f"{sum(len(t.get('measures', [])) for t in model['tables'])} measures, "
          f"{len(model.get('relationships', []))} relationships, {len(model.get('expressions', []))} expressions")
