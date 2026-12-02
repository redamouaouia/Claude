"""Quality Dashboard V2: one Databricks table, pages Overview and Characteristics, packaged as a .pbit.

Usage:  python build_template.py <original .pbix> [settings.json]

- <original .pbix> is only used to copy the Power BI version files and the base theme.
- settings.json (default: databricks.local.json, git-ignored) holds the SQL warehouse host / HTTP path
  and the date range loaded in Power BI Desktop (RangeStart / RangeEnd).
Outputs go to ./out (git-ignored): model/ (TMDL), DataModelSchema.json, Quality_Dashboard_V2.pbit.
"""
import json
import re
import pathlib
import shutil
import subprocess
import sys
import uuid
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "build"))
import build_report as br  # noqa: E402  (shared visual helpers)
from build_report import (  # noqa: E402
    ASC, BLUE, CARD_BORDER, DESC, MUTED, NAV_ACTIVE, NAV_SUB, NAVY, ORANGE, ROW_SLICER_H, ROW_SLICER_Y, TEXT, WHITE,
    Page, b, bookmark, button, col, color, d, distribute, donut, hexid, in_filter, kpi_card, l, link_bookmark,
    link_clear, link_page, mea, meta, para, pass_fail_table, props, run, s, set_link, slicer, stacked_pass_fail,
    textbox, vc_card, vc_plain, visual,
)

T = "Quality Tracker"
TABLE = "gold.dp_cpower_qda_quality_tracker"
# Environments of the data product: the Environment parameter of the report (QUAL by default) picks the catalog, and the
# trial fields that this catalog has (checked on 02/12/2026 in system.information_schema.columns from the qua workspace,
# which sees both catalogs). A field that a catalog does not have is read there as NULL.
ENVIRONMENTS = {
    "QUAL": dict(catalog="domain_qual_qua", fields={"nominal": "nominal_value", "key_field": "kpc_code_raw",
                                                     "method": "statistical_method"}),
    "PRD": dict(catalog="domain_qual_prd", fields={"nominal": None, "key_field": None, "method": None}),
}
DEFAULT_ENV = "QUAL"
SOURCE_MARK = "@SOURCE@"  # in SQL_LINES: the table of the environment
FIELD_MARKS = {"nominal": "@NOMINAL@", "key_field": "@KEYFIELD@", "method": "@METHOD@"}
FIELD_KINDS = {"nominal": "DOUBLE", "key_field": "STRING", "method": "STRING"}


def source_table(env=DEFAULT_ENV):
    return f"{ENVIRONMENTS[env]['catalog']}.{TABLE}"


SOURCE_TABLE = source_table()

# --------------------------------------------------------------------------- source query (Databricks SQL)
# One row per measured value. Pass / Fail labels, the inspection key and the reaction-limit flag are computed
# in Databricks so that Power BI only stores small, well-compressed columns.
PART_SQL = ("CASE WHEN endswith(key_inspection_plan_plant, concat('_', plant)) "
            "THEN left(key_inspection_plan_plant, length(key_inspection_plan_plant) - length(plant) - 1) "
            "ELSE key_inspection_plan_plant END")
# Values that enter the Cpk (method of the QDA report): variable characteristics with a Pass or Fail result,
# a numeric value below 100 000 and at least one specification limit.
IN_CPK = ("characteristic_type = 'variable' AND characteristic_status IN ('OK', 'KO') "
          "AND characteristic_value_num IS NOT NULL AND characteristic_value_num < 100000 "
          "AND (usl_inspection_plan IS NOT NULL OR lsl_inspection_plan IS NOT NULL)")
CPK_KEY = "plant, part_name, process, characteristic"  # one Cpk per plant, part, test and characteristic
# Trial synthesis pages: the trial rows are those whose inspection reason is a trial or a development (free text, in
# several languages and spellings: Trial, TRIAL PRODUCTION RUN, 1st Trial, Ensayo, Essai, Development 1mm,
# Desarrollo...), except the periodic tests (Ensayo Periódico). "trial" alone or after a non-letter: not Industrial.
TRIAL = ("lower(reason_for_inspection) RLIKE '(^|[^a-z])trial|ensayo|essai|develop|desarrollo' "
         "AND NOT lower(reason_for_inspection) RLIKE 'peri'")
# Values of the trial statistics: the measured values of the variable characteristics of the trial rows (with or
# without limits: Cp and Cpk need them, mean, sigma, min and max do not).
IN_TS = (f"({TRIAL}) AND characteristic_type = 'variable' AND characteristic_value_num IS NOT NULL "
         "AND characteristic_value_num < 100000")
# Fields of the data product for the trial pages (nominal / target value, Key Field = DOKUPFLICHT, statistical method =
# METHODE): in the model and on the pages when one of the environments has them; "awaiting data" otherwise.
TS_FIELDS = {key: next((e["fields"][key] for e in ENVIRONMENTS.values() if e["fields"][key]), None)
             for key in FIELD_MARKS}


def ts_field_sql(env, key):
    """SQL of a trial field in an environment: the column, or NULL when the catalog does not have it."""
    name, kind = ENVIRONMENTS[env]["fields"][key], FIELD_KINDS[key]
    if name is None:
        return f"CAST(NULL AS {kind})"
    if kind == "DOUBLE":
        return f"try_cast({name} AS DOUBLE)"  # a text that is not a number gives NULL, never an error
    return f"NULLIF(trim(CAST({name} AS STRING)), '')"


RUN_SQL = ("CASE WHEN run_number IS NULL OR upper(trim(run_number)) IN ('', '0', '00', 'N/A', 'NA', '-') "
           "THEN '(none)' ELSE trim(run_number) END")  # free text in QDA: the empty and dummy values together
COQUILLE_SQL = ("CASE WHEN cooling_coquille IS NULL OR trim(cooling_coquille) = '' THEN '(none)' "
                "WHEN trim(cooling_coquille) RLIKE '^[0-9]{1,9}$' THEN CAST(CAST(trim(cooling_coquille) AS BIGINT) AS STRING) "
                "ELSE trim(cooling_coquille) END")  # 01 and 1 are the same coquille
CPK_ORDER = "date_time, key_order_inspection_plan_index_plant"  # time order of the values (moving ranges)
WHERE_MARK = "  {where}"
# Period "Day" (last 24 hours): measurement times are the local time of each plant, so the 24 hours are counted back
# from the latest measurement of each plant (last 2 days; a time more than 14 hours ahead of UTC is a typo).
LATEST_SQL = [
    "WITH latest AS (",
    "  SELECT plant AS latest_plant,",
    "    max(date_time) FILTER (WHERE date_time <= current_timestamp() + INTERVAL 14 HOURS) AS latest_time",
    f"  FROM {SOURCE_MARK}",
    "  WHERE posting_date >= date_sub(current_date(), 2)",
    "  GROUP BY plant",
    "), src AS (",
]
SQL_LINES = [
    *LATEST_SQL,
    "  SELECT",  # the 24 columns read from the table (27 in QUAL), and the values derived from them
    "    plant, posting_date, process, characteristic, characteristic_status, process_status,",
    "    key_order_inspection_plan_index_plant, process_id, date_time, bmm_machine, kpc, key_kpc,",
    "    run_number, cooling_coquille,",
    # Trial synthesis: nominal (target value), Key Field symbol (DOKUPFLICHT) and statistical method (METHODE) of the
    # characteristic, NULL in an environment that does not have them (ENVIRONMENTS)
    f"    {FIELD_MARKS['nominal']} AS nominal_num,",
    f"    {FIELD_MARKS['key_field']} AS key_field,",
    f"    {FIELD_MARKS['method']} AS stat_method,",
    "    characteristic_result, characteristic_value_num, lsl_inspection_plan, usl_inspection_plan,",
    # The table stores the alert (reaction) limits in thousandths of the unit of the values (3 decimals): back to
    # the unit of the values, as the tolerance (client feedback: UCL at the wrong order of magnitude).
    "    limit_min_alert * 1000 AS limit_min_alert, limit_max_alert * 1000 AS limit_max_alert,",
    "    NULLIF(trim(procedure_reference), '') AS process_name,",
    f"    {PART_SQL} AS part_name,",
    "    NULLIF(trim(reason_for_inspection), '') AS reason,",
    "    CAST(date_trunc('MONTH', posting_date) AS DATE) AS month_start,",
    f"    coalesce({IN_CPK}, false) AS in_cpk,",
    f"    coalesce({TRIAL}, false) AS is_trial,",
    f"    coalesce({IN_TS}, false) AS in_ts",
    f"  FROM {SOURCE_MARK}",
    WHERE_MARK,
    "), ranges AS (",
    "  SELECT *, CASE WHEN in_cpk THEN abs(characteristic_value_num - lag(characteristic_value_num)",
    f"    OVER (PARTITION BY {CPK_KEY}, in_cpk ORDER BY {CPK_ORDER})) END AS moving_range,",
    "    CASE WHEN in_ts THEN abs(characteristic_value_num - lag(characteristic_value_num)",
    f"    OVER (PARTITION BY {CPK_KEY}, in_ts ORDER BY {CPK_ORDER})) END AS ts_range",
    "  FROM src",
    "), sums AS (",
    "  SELECT *,",
    "    count(*) OVER grp AS cpk_count, sum(characteristic_value_num) OVER grp AS cpk_sum,",
    "    count(moving_range) OVER grp AS cpk_range_count, sum(moving_range) OVER grp AS cpk_range_sum,",
    "    last_value(usl_inspection_plan) OVER lim AS cpk_usl, last_value(lsl_inspection_plan) OVER lim AS cpk_lsl,",
    "    last_value(limit_max_alert) OVER lim AS cpk_ucl, last_value(limit_min_alert) OVER lim AS cpk_lcl,",
    "    last_value(usl_inspection_plan) OVER ts_lim AS ts_usl, last_value(lsl_inspection_plan) OVER ts_lim AS ts_lsl,",
    "    last_value(nominal_num) OVER ts_lim AS ts_nominal,",
    f"    row_number() OVER (PARTITION BY {CPK_KEY}, reason, posting_date, in_cpk",
    "      ORDER BY date_time DESC, key_order_inspection_plan_index_plant DESC) AS cpk_row",
    "  FROM ranges",
    f"  WINDOW grp AS (PARTITION BY {CPK_KEY}, reason, posting_date, in_cpk),",
    f"    lim AS (PARTITION BY {CPK_KEY}, in_cpk ORDER BY {CPK_ORDER}",
    "      ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING),",
    f"    ts_lim AS (PARTITION BY {CPK_KEY}, in_ts ORDER BY {CPK_ORDER}",
    "      ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)",
    ")",
    "SELECT",
    "  plant AS `Plant`,",
    "  posting_date AS `Date`,",
    "  month_start AS `Month`,",
    "  part_name AS `Part`,",
    "  process AS `Test`,",
    "  characteristic AS `Characteristic`,",
    "  CASE characteristic_status WHEN 'OK' THEN 'Pass' WHEN 'KO' THEN 'Fail' ELSE 'Not evaluated' END"
    " AS `Characteristic Result`,",
    "  CASE process_status WHEN 'OK' THEN 'Pass' WHEN 'KO' THEN 'Fail' ELSE 'Not assessed' END AS `Inspection Result`,",
    "  xxhash64(key_order_inspection_plan_index_plant, process_id, date_time) AS `Inspection ID`,",
    "  reason AS `Inspection Reason`,",
    "  NULLIF(trim(bmm_machine), '') AS `Press`,",
    "  kpc AS `KPC`,",
    "  key_kpc AS `Key KPC Code`,",
    "  process_name AS `Process Name`,",
    "  CASE WHEN characteristic_result = 'control limit violated' THEN 1 ELSE 0 END AS `RL Violation`,",
    # Detail of a reaction-limit violation, for the details page. Empty on the other ~99 % of the rows,
    # so these columns cost almost nothing in the model.
    *[f"  CASE WHEN characteristic_result = 'control limit violated' THEN {src} END AS `{name}`,"
      for src, name in [("date_time", "RL Time"), ("characteristic_value_num", "RL Value"),
                        ("limit_min_alert", "RL Low Limit"), ("limit_max_alert", "RL High Limit"),
                        ("lsl_inspection_plan", "RL LSL"), ("usl_inspection_plan", "RL USL")]],
    # Cpk sums: one row per characteristic, inspection reason and day (its last measurement) carries the sums of
    # that day, the other rows are empty. Power BI adds them up for the days selected and recomputes Cpk.
    *[f"  CASE WHEN in_cpk AND cpk_row = 1 THEN {src} END AS `{name}`{sep}"
      for (src, name), sep in zip([("xxhash64(plant, part_name, process, characteristic)", "Cpk Group"),
                                   ("cpk_count", "Cpk Value Count"), ("cpk_sum", "Cpk Value Sum"),
                                   ("cpk_range_count", "Cpk Range Count"), ("cpk_range_sum", "Cpk Range Sum"),
                                   ("cpk_usl", "Cpk USL"), ("cpk_lsl", "Cpk LSL"), ("cpk_ucl", "Cpk UCL"),
                                   ("cpk_lcl", "Cpk LCL")], [","] * 9)],
    # Each value that enters the Cpk, with its time (local time of the plant): the trend chart (page 5).
    "  CASE WHEN in_cpk THEN characteristic_value_num END AS `Measured Value`,",
    "  CASE WHEN in_cpk THEN date_time END AS `Measured At`,",
    # Trial synthesis pages: filled on the trial rows only (empty elsewhere, so almost free in the model).
    "  CASE WHEN is_trial THEN CASE WHEN lower(reason) RLIKE 'develop|desarrollo' THEN 'Development' ELSE 'Trial' END"
    " END AS `Trial Type`,",
    f"  CASE WHEN is_trial THEN {RUN_SQL} END AS `Run Number`,",
    f"  CASE WHEN is_trial THEN {COQUILLE_SQL} END AS `Coquille`,",
    "  CASE WHEN in_ts THEN characteristic_value_num END AS `TS Value`,",
    "  CASE WHEN in_ts THEN ts_range END AS `TS Range`,",
    "  CASE WHEN in_ts THEN ts_usl END AS `TS USL`,",
    "  CASE WHEN in_ts THEN ts_lsl END AS `TS LSL`,",
    "  CASE WHEN in_ts THEN ts_nominal END AS `TS Nominal`,",
    "  CASE WHEN is_trial THEN key_field END AS `Key Field`,",
    "  CASE WHEN is_trial THEN stat_method END AS `Method`,",
    # Key of the period filter (table Period): the date as yyyymmdd x 10, + 1 for the last 24 hours of the plant.
    "  (year(posting_date) * 10000 + month(posting_date) * 100 + day(posting_date)) * 10",
    "    + CASE WHEN date_time > latest_time - INTERVAL 24 HOURS AND date_time <= latest_time THEN 1 ELSE 0 END"
    " AS `Period Key`",
    "FROM sums LEFT JOIN latest ON plant = latest_plant",
]
SQL_WHERE = "WHERE posting_date >= DATE'{start}' AND posting_date < DATE'{end}'"
SQL_ORDER = "ORDER BY `Plant`, `Date`, `Inspection ID`"


def resolve(line, env):
    """A line of SQL_LINES with the table and the trial fields of an environment."""
    line = line.replace(SOURCE_MARK, source_table(env))
    for key, mark in FIELD_MARKS.items():
        line = line.replace(mark, ts_field_sql(env, key))
    return line


def sql(start, end, env=DEFAULT_ENV):
    """The query as Databricks runs it for one period and one environment (tests and checks)."""
    where = "  " + SQL_WHERE.format(start=start, end=end)
    return "\n".join(where if x == WHERE_MARK else resolve(x, env) for x in SQL_LINES) + "\n" + SQL_ORDER


COLUMNS = [  # (name, TMDL dataType, M type, hidden, format)
    ("Plant", "string", "type text", False, None),
    ("Date", "dateTime", "type date", False, "dd/MM/yyyy"),
    ("Month", "dateTime", "type date", False, "MMM yy"),
    ("Part", "string", "type text", False, None),
    ("Test", "string", "type text", False, None),
    ("Characteristic", "string", "type text", False, None),
    ("Characteristic Result", "string", "type text", False, None),
    ("Inspection Result", "string", "type text", False, None),
    ("Inspection ID", "int64", "Int64.Type", True, "0"),
    ("Inspection Reason", "string", "type text", False, None),
    ("Press", "string", "type text", False, None),
    ("KPC", "string", "type text", False, None),
    ("Key KPC Code", "int64", "Int64.Type", True, "0"),
    ("Process Name", "string", "type text", False, None),
    ("RL Violation", "int64", "Int64.Type", True, "0"),
    ("RL Time", "dateTime", "type datetime", False, "dd/MM/yyyy HH:mm"),
    ("RL Value", "double", "type number", False, "0.####"),
    ("RL Low Limit", "double", "type number", False, "0.####"),
    ("RL High Limit", "double", "type number", False, "0.####"),
    ("RL LSL", "double", "type number", False, "0.####"),
    ("RL USL", "double", "type number", False, "0.####"),
    ("Cpk Group", "int64", "Int64.Type", True, "0"),
    ("Cpk Value Count", "int64", "Int64.Type", True, "#,0"),
    ("Cpk Value Sum", "double", "type number", True, None),
    ("Cpk Range Count", "int64", "Int64.Type", True, "#,0"),
    ("Cpk Range Sum", "double", "type number", True, None),
    ("Cpk USL", "double", "type number", True, "0.####"),
    ("Cpk LSL", "double", "type number", True, "0.####"),
    ("Cpk UCL", "double", "type number", True, "0.####"),
    ("Cpk LCL", "double", "type number", True, "0.####"),
    ("Measured Value", "double", "type number", False, "0.####"),
    ("Measured At", "dateTime", "type datetime", False, "dd/MM/yy HH:mm"),
    ("Refreshed At", "dateTime", "type datetime", True, "General Date"),
    ("Trial Type", "string", "type text", False, None),
    ("Run Number", "string", "type text", False, None),
    ("Coquille", "string", "type text", False, None),
    ("TS Value", "double", "type number", False, "0.####"),
    ("TS Range", "double", "type number", True, None),
    ("TS USL", "double", "type number", True, "0.####"),
    ("TS LSL", "double", "type number", True, "0.####"),
    ("TS Nominal", "double", "type number", True, "0.####"),
    ("Key Field", "string", "type text", False, None),
    ("Method", "string", "type text", False, None),
    ("Period Key", "int64", "Int64.Type", True, "0"),
]
CPK_SUMS = "Filled on one row per characteristic, inspection reason and day (its last measurement), empty elsewhere."
RL_DETAIL = "Only filled for values outside the reaction limits (RL Violation = 1)."
TS_ONLY = "Empty outside the trial rows."
COLUMN_INFO = {  # name: (display folder, description)
    "Process Name": (None, "Name of the process (test), from procedure_reference: the More filters list of the "
                           "process names, for users who do not know the test numbers."),
    "RL Time": ("Reaction limit details", "Date and time of the measurement. " + RL_DETAIL),
    "RL Value": ("Reaction limit details", "Measured value. " + RL_DETAIL),
    "RL Low Limit": ("Reaction limit details", "Lower reaction (alert) limit, in the unit of the values (the table "
                                               "stores thousandths). " + RL_DETAIL),
    "RL High Limit": ("Reaction limit details", "Upper reaction (alert) limit, in the unit of the values (the table "
                                                "stores thousandths). " + RL_DETAIL),
    "RL LSL": ("Reaction limit details", "Lower specification limit of the inspection plan. " + RL_DETAIL),
    "RL USL": ("Reaction limit details", "Upper specification limit of the inspection plan. " + RL_DETAIL),
    "Cpk Group": ("Cpk sums", "Key of the plant, part, test and characteristic: one Cpk per group. " + CPK_SUMS),
    "Cpk Value Count": ("Cpk sums", "Measured values of the group that day (variable characteristics, Pass or Fail). " + CPK_SUMS),
    "Cpk Value Sum": ("Cpk sums", "Sum of those values, for the mean. " + CPK_SUMS),
    "Cpk Range Count": ("Cpk sums", "Number of moving ranges |x(i) - x(i-1)|, values of the group in time order. "
                        + CPK_SUMS),
    "Cpk Range Sum": ("Cpk sums", "Sum of the moving ranges, for sigma. " + CPK_SUMS),
    "Cpk USL": ("Cpk sums", "Upper specification limit of the last measurement of the group. " + CPK_SUMS),
    "Cpk LSL": ("Cpk sums", "Lower specification limit of the last measurement of the group. " + CPK_SUMS),
    "Cpk UCL": ("Cpk sums", "Upper reaction (control) limit of the last measurement of the group. " + CPK_SUMS),
    "Cpk LCL": ("Cpk sums", "Lower reaction (control) limit of the last measurement of the group. " + CPK_SUMS),
    "Measured Value": ("Trend", "Measured value of a variable characteristic, as it enters the Cpk (Pass or Fail, "
                                "below 100 000, at least one limit); empty on the other rows."),
    "Measured At": ("Trend", "Time of that measured value, local time of the plant; empty on the other rows."),
    "Refreshed At": (None, "Time (UTC) of the refresh that loaded the row; the latest one is the last refresh."),
    "Period Key": (None, "Link to the period filter (table Period): date as yyyymmdd x 10, + 1 when the value is in "
                         "the last 24 hours of its plant (counted back from the latest measurement of the plant)."),
    "Trial Type": ("Trial synthesis", "Trial or Development, from the inspection reason (Trial, TRIAL PRODUCTION, Ensayo, "
                                      "Essai / Development, Desarrollo; not the periodic tests). " + TS_ONLY),
    "Run Number": ("Trial synthesis", "Run number of QDA (run_number, free text); (none) when empty or a dummy value "
                                      "(0, 00, N/A, NA, -). " + TS_ONLY),
    "Coquille": ("Trial synthesis", "Cookie / coquille (cooling_coquille), 01 written 1; (none) when empty. " + TS_ONLY),
    "TS Value": ("Trial synthesis", "Measured value of a variable characteristic of a trial row (below 100 000, with "
                                    "or without limits). " + TS_ONLY),
    "TS Range": ("Trial synthesis", "Moving range |x(i) - x(i-1)|: the previous trial value of the same plant, part, "
                                    "test and characteristic, in time order (sigma = average / 1.128). " + TS_ONLY),
    "TS USL": ("Trial synthesis", "Upper specification limit of the last trial value of the characteristic. " + TS_ONLY),
    "TS LSL": ("Trial synthesis", "Lower specification limit of the last trial value of the characteristic. " + TS_ONLY),
    "TS Nominal": ("Trial synthesis", "Nominal (target value, nominal_value) of the last trial value of the "
                                      "characteristic. " + TS_ONLY),
    "Key Field": ("Trial synthesis", "Key Field: critical characteristic symbol (kpc_code_raw, DOKUPFLICHT in QDA). "
                                     + TS_ONLY),
    "Method": ("Trial synthesis", "Statistical method of the characteristic (statistical_method, METHODE in QDA). "
                                  + TS_ONLY),
}


def m_text(t):
    return '"' + t.replace('"', '""') + '"'


M_MARKS = {SOURCE_MARK: "SourceTable", **{mark: f"Env[{key}]" for key, mark in FIELD_MARKS.items()}}


def m_line(x):
    """A line of the query in M: the marks of the environment become M values."""
    parts = re.split("(" + "|".join(map(re.escape, M_MARKS)) + ")", x)
    return "        " + " & ".join(M_MARKS.get(part) or m_text(part) for part in parts if part) + ","


def m_environments():
    """M record of the environments: catalog and SQL of each trial field."""
    items = []
    for env in ENVIRONMENTS:
        fields = ", ".join(f"{key} = {m_text(ts_field_sql(env, key))}" for key in FIELD_MARKS)
        items.append(f"{env} = [Catalog = {m_text(ENVIRONMENTS[env]['catalog'])}, {fields}]")
    return "[" + ", ".join(items) + "]"


def m_source():
    where = ('        "  WHERE posting_date >= DATE\'" & StartDate & "\' AND posting_date < DATE\'" & EndDate & "\'",')
    lines = [where if x == WHERE_MARK else m_line(x) for x in SQL_LINES]
    lines += [f"        {m_text(SQL_ORDER)}"]
    types = ",\n        ".join("{" + m_text(c[0]) + ", " + c[2] + "}" for c in COLUMNS)
    return "\n".join([
        "let",
        "    // Power BI Desktop loads RangeStart..RangeEnd only; the service loads 12 months (incremental refresh).",
        '    StartDate = Date.ToText(Date.From(RangeStart), [Format = "yyyy-MM-dd"]),',
        '    EndDate = Date.ToText(Date.From(RangeEnd), [Format = "yyyy-MM-dd"]),',
        "    // Environment parameter: catalog of the data product (QUAL or PRD) and the trial fields it has",
        f"    Env = Record.Field({m_environments()}, Environment),",
        f'    SourceTable = Env[Catalog] & ".{TABLE}",',
        "    Sql = Text.Combine({",
        *lines,
        '    }, "#(lf)"),',
        "    Source = Databricks.Query(DatabricksHost, DatabricksHttpPath,"
        " [Catalog = null, Database = null, EnableAutomaticProxyDiscovery = null]),",
        "    Result = Source(Sql),",
        "    // time of this refresh (UTC), on every row: the report shows the latest one",
        "    RefreshedAt = DateTimeZone.RemoveZone(DateTimeZone.FixedUtcNow()),",
        "    WithRefreshTime = Table.AddColumn(Result, \"Refreshed At\", each RefreshedAt, type datetime),",
        "    Typed = Table.TransformColumnTypes(WithRefreshTime, {",
        "        " + types,
        "    })",
        "in",
        "    Typed",
    ])


# --------------------------------------------------------------------------- measures (DAX)
MEASURES = [  # (name, expression, format, folder, description, dynamic format)
    ("Inspections", "DISTINCTCOUNT('Quality Tracker'[Inspection ID])", "#,0", "Inspections",
     "Number of inspections (one result per test on a part).", None),
    ("Inspections Pass", "IF(\n\tNOT ISBLANK([Inspections]),\n\tCALCULATE([Inspections], KEEPFILTERS("
     "'Quality Tracker'[Inspection Result] = \"Pass\")) + 0\n)", "#,0", "Inspections", None, None),
    ("Inspections Fail", "IF(\n\tNOT ISBLANK([Inspections]),\n\tCALCULATE([Inspections], KEEPFILTERS("
     "'Quality Tracker'[Inspection Result] = \"Fail\")) + 0\n)", "#,0", "Inspections", None, None),
    ("Inspections Assessed", "[Inspections Pass] + [Inspections Fail]", "#,0", "Inspections",
     "Inspections with a Pass or Fail result (not assessed ones are left out of the percentages).", None),
    ("Inspection Pass %", "DIVIDE([Inspections Pass], [Inspections Assessed])", "0.0%", "Inspections", None, None),
    ("Inspection Fail %", "DIVIDE([Inspections Fail], [Inspections Assessed])", "0.0%", "Inspections", None, None),
    ("Inspection Pass % 12M", "CALCULATE(\n\t[Inspection Pass %],\n\tALLEXCEPT('Quality Tracker', "
     "'Quality Tracker'[Plant]),\n\t'Quality Tracker'[Date] > EDATE(TODAY(), -12),\n\t'Quality Tracker'[Date] <= "
     "TODAY()\n)", "0.0%", "Inspections", "Gauge: last 12 months rolling, follows the Plant filter only.", None),
    ("Pass % Target", "0.95", "0%", "Inspections", None, None),
    ("Measured Values", "COUNTROWS('Quality Tracker')", "#,0", "Characteristics", "Number of measured values.", None),
    ("Char Pass", "IF(\n\tNOT ISBLANK([Measured Values]),\n\tCALCULATE([Measured Values], KEEPFILTERS("
     "'Quality Tracker'[Characteristic Result] = \"Pass\")) + 0\n)", "#,0", "Characteristics", None, None),
    ("Char Fail", "IF(\n\tNOT ISBLANK([Measured Values]),\n\tCALCULATE([Measured Values], KEEPFILTERS("
     "'Quality Tracker'[Characteristic Result] = \"Fail\")) + 0\n)", "#,0", "Characteristics", None, None),
    ("Char Evaluated", "[Char Pass] + [Char Fail]", "#,0", "Characteristics",
     "Measured values with a Pass or Fail result (not evaluated ones are left out of the percentages).", None),
    ("Char Pass %", "DIVIDE([Char Pass], [Char Evaluated])", "0.0%", "Characteristics", None, None),
    ("Char Fail %", "DIVIDE([Char Fail], [Char Evaluated])", "0.0%", "Characteristics", None, None),
    ("Char Pass Bar", "[Char Pass]", None, "Bars", "Bar length = number of values, label = share of the bar.",
     '"""" & FORMAT([Char Pass %], "0.0%") & """"'),
    ("Char Fail Bar", "[Char Fail]", None, "Bars", None, '"""" & FORMAT([Char Fail %], "0.0%") & """"'),
    ("Last Refresh", "\"Last refresh · \" & FORMAT(CALCULATE(MAX('Quality Tracker'[Refreshed At]), REMOVEFILTERS()),"
     " \"dd/mm/yyyy hh:nn\") & \" UTC\"",
     None, "Report", None, None),
    # Reaction limits (page 3): a violation is a measured value that passes but is outside the reaction limits.
    ("RL Violations", "SUM('Quality Tracker'[RL Violation])", "#,0", "Reaction limits",
     "Measured values that pass but are outside the reaction (alert) limits.", None),
    ("RL Share", "DIVIDE([RL Violations], CALCULATE([RL Violations], ALLSELECTED()))", "0.0%", "Reaction limits",
     "Share of all the violations in the current selection.", None),
    ("RL Violation %", "DIVIDE([RL Violations], [Char Evaluated])", "0.00%", "Reaction limits",
     "Violations out of the evaluated values (Pass + Fail).", None),
    ("RL Summary", "IF(\n\tISBLANK([Measured Values]),\n\t\"No measured values in this selection\",\n\t"
     "FORMAT([RL Violations], \"#,0\") & \" values outside the reaction limits · \" & FORMAT([RL Violation %], "
     "\"0.00%\") & \" of evaluated values\"\n)", None, "Reaction limits",
     "Subtitle of the violations-per-day chart.", None),
    ("RL Details Title", "VAR part = SELECTEDVALUE('Quality Tracker'[Part])\nRETURN\n\tIF(ISBLANK(part), \"All parts\", "
     "\"Part \" & part) & \" · \" & FORMAT([RL Violations] + 0, \"#,0\") & \" values outside the reaction limits\"",
     None, "Reaction limits", "Context line of the details page (the part chosen with the Details button).", None),
]


def tmdl_name(n):
    return n if n.replace("_", "").isalnum() and not n[0].isdigit() else "'" + n.replace("'", "''") + "'"


def tmdl_expr(text, indent):
    """Single line stays inline; multi-line goes below the declaration, one level deeper than the properties."""
    if "\n" not in text:
        return " " + text, []
    pad = "\t" * indent
    return "", [pad + line for line in text.split("\n")]


def table_tmdl(name, columns, measures, source_m, info=None, sort_by=None, policy=None):
    """TMDL of one import table.
    columns: (name, TMDL dataType, M type, hidden, format); measures: tuples as in MEASURES;
    info: {column: (display folder, description)}; sort_by: {column: column it is sorted by};
    policy: incremental refresh (rolling granularity, rolling periods, incremental granularity, incremental periods)."""
    info, sort_by = info or {}, sort_by or {}
    lines = [f"table {tmdl_name(name)}", f"\tlineageTag: {uuid.uuid4()}", ""]
    for mname, expr, fmt, folder, desc, dyn in measures:
        if desc:
            lines.append(f"\t/// {desc}")
        inline, below = tmdl_expr(expr, 3)
        lines.append(f"\tmeasure {tmdl_name(mname)} ={inline}")
        lines += below
        if fmt:
            lines.append(f"\t\tformatString: {fmt}")
        lines.append(f"\t\tdisplayFolder: {folder}")
        lines.append(f"\t\tlineageTag: {uuid.uuid4()}")
        if dyn:
            lines += ["", f"\t\tformatStringDefinition = {dyn}"]
        lines.append("")
    for cname, dtype, m_type, hidden, fmt in columns:
        folder, desc = info.get(cname, (None, None))
        if desc:
            lines.append(f"\t/// {desc}")
        lines.append(f"\tcolumn {tmdl_name(cname)}")
        lines.append(f"\t\tdataType: {dtype}")
        if fmt:
            lines.append(f"\t\tformatString: {fmt}")
        if hidden:
            lines.append("\t\tisHidden")
        if folder:
            lines.append(f"\t\tdisplayFolder: {folder}")
        lines += [f"\t\tlineageTag: {uuid.uuid4()}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {cname}"]
        if cname in sort_by:
            lines.append(f"\t\tsortByColumn: {tmdl_name(sort_by[cname])}")
        lines += ["", "\t\tannotation SummarizationSetBy = Automatic", ""]
        if m_type == "type date":
            lines[-1:-1] = ["\t\tannotation UnderlyingDateTimeDataType = Date", ""]
    if policy:
        lines += ["\trefreshPolicy", "\t\tpolicyType: basic", f"\t\trollingWindowGranularity: {policy[0]}",
                  f"\t\trollingWindowPeriods: {policy[1]}", f"\t\tincrementalGranularity: {policy[2]}",
                  f"\t\tincrementalPeriods: {policy[3]}", "\t\tsourceExpression ="]
        lines += ["\t\t\t\t" + x for x in source_m.split("\n")]
        lines.append("")
    lines += [f"\tpartition {tmdl_name(name)} = m", "\t\tmode: import", "\t\tsource ="]
    lines += ["\t\t\t\t" + x for x in source_m.split("\n")]
    lines += ["", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(lines) + "\n"


def field_parameter_tmdl(name, items):
    """TMDL of a field parameter, as Power BI Desktop writes it: a calculated table of (name shown, field, order),
    the field column flagged as parameter (ParameterMetadata), the name column grouped by it.
    items: [(name shown, 'Table'[Column])]."""
    fields, order = f"{name} Fields", f"{name} Order"
    rows = ",\n".join(f'\t\t\t\t    ("{label}", NAMEOF({ref}), {i})' for i, (label, ref) in enumerate(items))
    return "\n".join([
        f"table {tmdl_name(name)}", f"\tlineageTag: {uuid.uuid4()}", "",
        f"\tcolumn {tmdl_name(name)}", "\t\tdataType: string", f"\t\tlineageTag: {uuid.uuid4()}",
        "\t\tsummarizeBy: none", "\t\tsourceColumn: [Value1]", f"\t\tsortByColumn: {tmdl_name(order)}", "",
        "\t\trelatedColumnDetails", f"\t\t\tgroupByColumn: {tmdl_name(fields)}", "",
        "\t\tannotation SummarizationSetBy = Automatic", "",
        f"\tcolumn {tmdl_name(fields)}", "\t\tdataType: string", "\t\tisHidden", f"\t\tlineageTag: {uuid.uuid4()}",
        "\t\tsummarizeBy: none", "\t\tsourceColumn: [Value2]", f"\t\tsortByColumn: {tmdl_name(order)}", "",
        "\t\textendedProperty ParameterMetadata =", "\t\t\t\t{", '\t\t\t\t  "version": 3,', '\t\t\t\t  "kind": 2',
        "\t\t\t\t}", "", "\t\tannotation SummarizationSetBy = Automatic", "",
        f"\tcolumn {tmdl_name(order)}", "\t\tdataType: int64", "\t\tisHidden", "\t\tformatString: 0",
        f"\t\tlineageTag: {uuid.uuid4()}", "\t\tsummarizeBy: sum", "\t\tsourceColumn: [Value3]", "",
        "\t\tannotation SummarizationSetBy = Automatic", "",
        f"\tpartition {tmdl_name(name)} = calculated", "\t\tmode: import", "\t\tsource =", "\t\t\t\t{",
        rows, "\t\t\t\t}", "", f"\tannotation PBI_Id = {uuid.uuid4().hex}", "",
    ]) + "\n"


def write_model(out, settings, source_m=None, columns=None, extra_measures=(), extra_tables=(), policy=None,
                relationships=()):
    """TMDL model in out/model. source_m / columns replace the Quality Tracker query and column list (variants).
    extra_measures go to Quality Tracker, extra_tables are table_tmdl() keyword arguments (or {"name", "tmdl"} for a
    calculated table written as is, such as a field parameter: not a query), policy is the
    incremental refresh policy of Quality Tracker. relationships: (from table, from column, to table, to column,
    to cardinality), filters flowing from the "to" table to the "from" table."""
    source_m = source_m or m_source()
    columns = columns or COLUMNS
    model_dir = out / "model"
    if model_dir.exists():
        shutil.rmtree(model_dir)
    (model_dir / "tables").mkdir(parents=True)
    (model_dir / "database.tmdl").write_text("database 'Quality Dashboard'\n\tcompatibilityLevel: 1601\n\n")
    names = [T] + [t["name"] for t in extra_tables]
    queries = [T] + [t["name"] for t in extra_tables if "tmdl" not in t]
    (model_dir / "model.tmdl").write_text(
        "model Model\n\tculture: en-US\n\n"
        "\tannotation __PBI_TimeIntelligenceEnabled = 0\n\n"
        '\tannotation PBI_QueryOrder = ["Environment","DatabricksHost","DatabricksHttpPath","RangeStart","RangeEnd",'
        + ",".join(f'"{n}"' for n in queries) + "]\n\n"
        + "".join(f"ref table {tmdl_name(n)}\n" for n in names) + "\n")
    for t in extra_tables:
        (model_dir / "tables" / f"{t['name']}.tmdl").write_text(t["tmdl"] if "tmdl" in t else table_tmdl(**t))

    rs = settings["range_start"].split("-")
    re_ = settings["range_end"].split("-")
    envs = "{" + ", ".join(m_text(e) for e in ENVIRONMENTS) + "}"
    params = [
        ("Environment", m_text(settings.get("environment", DEFAULT_ENV)), "Text",
         f"List={envs}, DefaultValue={m_text(DEFAULT_ENV)}, "),
        ("DatabricksHost", m_text(settings["host"]), "Text"),
        ("DatabricksHttpPath", m_text(settings["http_path"]), "Text"),
        ("RangeStart", f"#datetime({int(rs[0])}, {int(rs[1])}, {int(rs[2])}, 0, 0, 0)", "DateTime"),
        ("RangeEnd", f"#datetime({int(re_[0])}, {int(re_[1])}, {int(re_[2])}, 0, 0, 0)", "DateTime"),
    ]
    exp = []
    for name, value, typ, *extra in params:
        meta = f'IsParameterQuery=true, {extra[0] if extra else ""}Type="{typ}", IsParameterQueryRequired=true'
        exp += [f"expression {name} = {value} meta [{meta}]",
                f"\tlineageTag: {uuid.uuid4()}", "", f"\tannotation PBI_ResultType = {typ}", ""]
    (model_dir / "expressions.tmdl").write_text("\n".join(exp) + "\n")

    (model_dir / "tables" / f"{T}.tmdl").write_text(
        table_tmdl(T, columns, list(MEASURES) + list(extra_measures), source_m, info=COLUMN_INFO, policy=policy))

    if relationships:
        rel = []
        for from_table, from_col, to_table, to_col, to_card in relationships:
            rel += [f"relationship {uuid.uuid4()}", f"\tfromColumn: {tmdl_name(from_table)}.{tmdl_name(from_col)}",
                    f"\ttoColumn: {tmdl_name(to_table)}.{tmdl_name(to_col)}", "\tfromCardinality: many",
                    f"\ttoCardinality: {to_card}", "\tcrossFilteringBehavior: oneDirection", ""]
        (model_dir / "relationships.tmdl").write_text("\n".join(rel) + "\n")
    return model_dir


# --------------------------------------------------------------------------- report pages
F = {
    "plant": col(T, "Plant", "Plant"),
    "part": col(T, "Part", "Part (inspection plan)"),
    "test": col(T, "Test", "Test"),
    "char": col(T, "Characteristic", "Characteristic"),
    "reason": col(T, "Inspection Reason", "Inspection reason"),
    "date": col(T, "Date", "Date"),
    "month": col(T, "Month", "Month"),
    "press": col(T, "Press", "Press"),
    "kpc": col(T, "KPC", "KPC label"),
    "insp_result": col(T, "Inspection Result"),
    "insp": mea(T, "Inspections", "Inspections"),
    "insp_pass": mea(T, "Inspections Pass"),
    "insp_fail": mea(T, "Inspections Fail"),
    "insp_pass_pct": mea(T, "Inspection Pass %"),
    "insp_fail_pct": mea(T, "Inspection Fail %"),
    "pass12": mea(T, "Inspection Pass % 12M", "Pass %"),
    "target": mea(T, "Pass % Target", "Target"),
    "last_refresh": mea(T, "Last Refresh", "Last refresh"),
    "mv": mea(T, "Measured Values", "Measured values"),
    "c_eval": mea(T, "Char Evaluated", "Evaluated values"),
    "c_pass": mea(T, "Char Pass"),
    "c_fail": mea(T, "Char Fail"),
    "c_pass_pct": mea(T, "Char Pass %"),
    "c_fail_pct": mea(T, "Char Fail %"),
    "c_pass_bar": mea(T, "Char Pass Bar"),
    "c_fail_bar": mea(T, "Char Fail Bar"),
}
SLICERS = {  # key: (field, mode, sync group)
    "plant": ("plant", "Dropdown", "Plant"), "part": ("part", "Dropdown", "Part"),
    "test": ("test", "Dropdown", "Test"), "char": ("char", "Dropdown", "Characteristic"),
    "reason": ("reason", "Dropdown", "Inspection reason"), "date": ("date", "Between", "Date"),
    "press": ("press", "Dropdown", "Press"), "kpc": ("kpc", "Dropdown", "KPC"),
}
SEARCHABLE = {"part", "test", "char", "reason", "press"}
NAV = [("overview", "Overview"), ("chars", "Characteristics")]


def build_pages(bookmarks):
    pages = {k: Page(hexid(), t) for k, t in NAV}
    names = {k: p.name for k, p in pages.items()}

    def header(p, key, title, slicers, panel_slicers):
        p.add(textbox([para([run("", 10, WHITE)])], vc=vc_plain(bg=NAVY)), 0, 0, 196, 720)
        p.add(textbox([para([run("OP", 22, WHITE, True), run("mobility", 22, WHITE)])]), 14, 16, 178, 40)
        p.add(textbox([para([run("Quality Dashboard", 11, WHITE, True)]),
                       para([run("Plant Visual Management", 10, NAV_SUB)])]), 14, 60, 178, 44)
        for i, (k, label) in enumerate(NAV):
            active = k == key
            p.add(button(label, fill=NAV_ACTIVE if active else None, text_color=NAVY if active else WHITE, size=11,
                         bold=active, align="left", link=link_page(names[k]), hover_fill=None if active else WHITE),
                  14, 126 + i * 41, 168, 34)
        p.add(button("Clear all filters", outline=WHITE, text_color=WHITE, size=10, link=link_clear()),
              24, 645, 158, 29)
        p.add(textbox([para([run("ⓘ  Information", 10, WHITE)])]), 14, 684, 160, 24)
        p.add(textbox([para([run(title, 20, NAVY, True, "Segoe UI Semibold")])]), 204, 10, 420, 44)
        p.add(visual("card", {"Values": [F["last_refresh"]]},
                     objects={"labels": [props(color=color(NAVY), fontSize=d(9), fontFamily=s("Segoe UI"))],
                              "categoryLabels": [props(show=b(False))]},
                     vc=vc_card(None, radius=14, shadow=False, pad=(0, 0, 6, 6), header=False)),
              1055, 18, 210, 30)
        pos = distribute([w for _, w in slicers] + [0.62])
        for (sk, _), (x, w) in zip(slicers, pos):
            fk, mode, group = SLICERS[sk]
            p.add(slicer(F[fk], mode, sync=group, search=sk in SEARCHABLE), x, ROW_SLICER_Y, w, ROW_SLICER_H)
        mx, mw = pos[-1]
        more_btn = p.add(button(f"More filters ({len(panel_slicers)})", fill=WHITE, size=10, bold=True, radius=10),
                         mx, ROW_SLICER_Y, mw, ROW_SLICER_H)
        return lambda: more_filters_panel(p, title, panel_slicers, more_btn)

    def more_filters_panel(p, title, panel_slicers, more_btn):
        panel = {}
        overlay = p.add(button(None, fill=NAVY, fill_transp=72, radius=0, hidden=True), 0, 0, 980, 720)
        panel[overlay] = "actionButton"
        panel[p.add(textbox([para([run("More filters", 15, NAVY, True, "Segoe UI Semibold")]),
                             para([run("Opened with the “More filters” button. "
                                       "Selections apply to all pages.", 9, MUTED)])],
                            vc=dict(vc_plain(bg=WHITE),
                                    padding=[props(top=d(18), bottom=d(0), left=d(16), right=d(40))]),
                            hidden=True), 980, 0, 300, 720)] = "textbox"
        close_x = p.add(button("✕", size=13, text_color=NAVY, hidden=True), 1240, 14, 26, 26)
        panel[close_x] = "actionButton"
        y = 92
        for sk in panel_slicers:
            fk, mode, group = SLICERS[sk]
            panel[p.add(slicer(F[fk], mode, sync=group, hidden=True, panel=True, search=sk in SEARCHABLE),
                        996, y, 268, 54)] = "slicer"
            y += 62
        panel[p.add(button("Reset", outline=NAVY, size=10, bold=True, link=link_clear(), hidden=True),
                    996, y + 8, 128, 32)] = "actionButton"
        close_btn = p.add(button("Close", fill=NAVY, text_color=WHITE, size=10, bold=True, hidden=True),
                          1136, y + 8, 128, 32)
        panel[close_btn] = "actionButton"
        bm_open = bookmark(f"{title} – More filters open", p.name, {n: (t, False) for n, t in panel.items()})
        bm_close = bookmark(f"{title} – More filters closed", p.name, {n: (t, True) for n, t in panel.items()})
        bookmarks.extend([bm_open, bm_close])
        set_link(p, more_btn, link_bookmark(bm_open["name"]))
        for n in (overlay, close_x, close_btn):
            set_link(p, n, link_bookmark(bm_close["name"]))

    # ---------------- Page 1: Overview (inspections)
    p = pages["overview"]
    finish = header(p, "overview", "Overview",
                    [("plant", 1), ("part", 1.05), ("test", 1), ("reason", 1.05), ("date", 1.75)], ["press", "kpc"])
    p.add(visual("gauge", {"Y": [F["pass12"]], "TargetValue": [F["target"]]},
                 objects={"axis": [props(min=d(0), max=d(1))],
                          "dataPoint": [props(fill=color(BLUE), target=color(NAVY))],
                          "calloutValue": [props(show=b(True), color=color(BLUE), fontSize=d(24), labelPrecision=l(1))],
                          "labels": [props(show=b(True), color=color(MUTED), fontSize=d(9))],
                          "target": [props(show=b(True), color=color(MUTED), fontSize=d(9))]},
                 vc=vc_card("Pass % vs target – last 12 months")), 210, 126, 253, 244)
    pass_pct = F["insp_pass_pct"].as_("Pass %")
    p.add(visual("lineChart", {"Category": [F["month"]], "Y": [pass_pct, F["target"]]},
                 objects={
                     "categoryAxis": [props(axisType=s("Categorical"), showAxisTitle=b(False), gridlineShow=b(False),
                                            labelColor=color(MUTED), fontSize=d(9))],
                     "valueAxis": [props(showAxisTitle=b(False), gridlineShow=b(True), gridlineStyle=s("dotted"),
                                         gridlineColor=color(CARD_BORDER), labelColor=color(MUTED), end=d(1),
                                         fontSize=d(9))],
                     "legend": [props(show=b(True), position=s("TopLeft"), showTitle=b(False), fontSize=d(9))],
                     "dataPoint": [{"properties": {"fill": color(BLUE)}, "selector": meta(pass_pct.ref)},
                                   {"properties": {"fill": color(NAVY)}, "selector": meta(F["target"].ref)}],
                     "lineStyles": [{"properties": {"showMarker": b(True), "strokeWidth": l(2)},
                                     "selector": meta(pass_pct.ref)},
                                    {"properties": {"lineStyle": s("dashed"), "showMarker": b(False),
                                                    "strokeWidth": l(2)}, "selector": meta(F["target"].ref)}],
                     "labels": [props(show=b(True), color=color(TEXT), fontSize=d(9), labelPrecision=l(0)),
                                {"properties": {"showSeries": b(False)}, "selector": meta(F["target"].ref)}],
                 },
                 vc=vc_card("Pass % per month"), order=[(F["month"], ASC)]), 474, 126, 473, 244)
    p.add(donut(T, "Inspection Result", F["insp"], "Pass & Fail %"), 958, 126, 307, 244,
          filters=[in_filter(F["insp_result"], ["Pass", "Fail"])])
    p.add(visual("decompositionTreeVisual",
                 {"Analyze": [F["insp_fail"].as_("Fail count")],
                  "ExplainBy": [F["part"].as_("Part"), F["test"], F["reason"]]},
                 vc=vc_card("Where do inspections fail? (click + to drill down)")), 210, 383, 642, 324)
    n_test = p.add(pass_fail_table(F["test"], F["insp_pass_pct"], F["insp_pass"], F["insp_fail"], F["insp_fail_pct"],
                                   F["insp_fail"], "Results per test"), 863, 383, 402, 324)
    n_part = p.add(pass_fail_table(F["part"].as_("Part"), F["insp_pass_pct"], F["insp_pass"], F["insp_fail"],
                                   F["insp_fail_pct"], F["insp_fail"], "Results per part", hidden=True),
                   863, 383, 402, 324)
    sw = dict(size=9, radius=6)
    n_part_off = p.add(button("Part", fill="#F1F4F9", text_color=NAVY, **sw), 1164, 391, 46, 22)
    n_test_on = p.add(button("Test", fill=NAVY, text_color=WHITE, bold=True, **sw), 1212, 391, 46, 22)
    n_part_on = p.add(button("Part", fill=NAVY, text_color=WHITE, bold=True, hidden=True, **sw), 1164, 391, 46, 22)
    n_test_off = p.add(button("Test", fill="#F1F4F9", text_color=NAVY, hidden=True, **sw), 1212, 391, 46, 22)
    by_test = bookmark("Overview – Results per test", p.name, {
        n_test: ("tableEx", False), n_part: ("tableEx", True), n_part_off: ("actionButton", False),
        n_test_on: ("actionButton", False), n_part_on: ("actionButton", True), n_test_off: ("actionButton", True)})
    by_part = bookmark("Overview – Results per part", p.name, {
        n_test: ("tableEx", True), n_part: ("tableEx", False), n_part_off: ("actionButton", True),
        n_test_on: ("actionButton", True), n_part_on: ("actionButton", False), n_test_off: ("actionButton", False)})
    bookmarks.extend([by_test, by_part])
    set_link(p, n_part_off, link_bookmark(by_part["name"]))
    set_link(p, n_test_off, link_bookmark(by_test["name"]))
    finish()

    # ---------------- Page 2: Characteristics (measured values)
    p = pages["chars"]
    finish = header(p, "chars", "Characteristics",
                    [("plant", 0.85), ("part", 1.05), ("test", 0.95), ("char", 1.05), ("reason", 1.05),
                     ("date", 1.7)], ["kpc", "press"])
    p.add(kpi_card(F["c_pass_pct"].as_("Characteristic pass %"), "Characteristic pass %"), 210, 126, 253, 117)
    p.add(kpi_card(F["mv"], "Measured values"), 210, 253, 253, 117)
    p.add(visual("lineChart", {"Category": [F["date"]], "Y": [F["c_fail"].as_("Fail"), F["c_pass"].as_("Pass")]},
                 objects={
                     "categoryAxis": [props(showAxisTitle=b(False), gridlineShow=b(False), labelColor=color(MUTED),
                                            fontSize=d(9))],
                     "valueAxis": [props(showAxisTitle=b(False), gridlineShow=b(True), gridlineStyle=s("dotted"),
                                         gridlineColor=color(CARD_BORDER), labelColor=color(MUTED), fontSize=d(9))],
                     "legend": [props(show=b(True), position=s("TopLeft"), showTitle=b(False), fontSize=d(9))],
                     "dataPoint": [{"properties": {"fill": color(ORANGE)}, "selector": meta(F["c_fail"].ref)},
                                   {"properties": {"fill": color(BLUE)}, "selector": meta(F["c_pass"].ref)}],
                     "lineStyles": [props(showMarker=b(True), strokeWidth=l(2))],
                 },
                 vc=vc_card("Measured values per day – Pass & Fail"), order=[(F["date"], ASC)]),
          474, 126, 791, 244)
    p.add(stacked_pass_fail(F["part"].as_("Part"), F["c_fail_bar"], F["c_pass_bar"], F["c_eval"],
                            "Part – Pass & Fail %"), 210, 383, 337, 324)
    p.add(stacked_pass_fail(F["test"], F["c_fail_bar"], F["c_pass_bar"], F["c_eval"], "Test – Pass & Fail %"),
          556, 383, 337, 324)
    p.add(pass_fail_table(F["char"], F["c_pass_pct"], F["c_pass"], F["c_fail"], F["c_fail_pct"], F["c_fail_pct"],
                          "Results per characteristic"), 902, 383, 363, 324)
    finish()
    return [pages[k] for k, _ in NAV]


def build_layout(orig_layout, bookmarks):
    pages = build_pages(bookmarks)
    cfg = json.loads(orig_layout["config"])
    cfg.pop("linguisticSchemaSyncVersion", None)
    cfg["activeSectionIndex"] = 0
    cfg["bookmarks"] = bookmarks
    return {
        "id": 0,
        "resourcePackages": orig_layout["resourcePackages"],
        "sections": [pg.section(i) for i, pg in enumerate(pages)],
        "config": json.dumps(cfg, ensure_ascii=False),
        "layoutOptimization": 0,
        "publicCustomVisuals": [],
        "pods": [],
    }


# --------------------------------------------------------------------------- packaging
CONTENT_TYPES = ('﻿<?xml version="1.0" encoding="utf-8"?><Types xmlns="http://schemas.openxmlformats.org/'
                 'package/2006/content-types"><Default Extension="json" ContentType="" />'
                 '<Override PartName="/Version" ContentType="" /><Override PartName="/DataModelSchema" '
                 'ContentType="" /><Override PartName="/DiagramLayout" ContentType="" /><Override '
                 'PartName="/Report/Layout" ContentType="" /><Override PartName="/Settings" '
                 'ContentType="application/json" /><Override PartName="/Metadata" ContentType="application/json" '
                 '/></Types>')


def model_schema(model_dir, schema):
    """Validates the TMDL folder with Microsoft's Tabular Object Model and writes the DataModelSchema (TMSL)."""
    tool = HERE / "tools" / "tmdl2json"
    run_ = subprocess.run(["dotnet", "run", "-c", "Release", "--project", str(tool), "--", str(model_dir), str(schema)],
                          capture_output=True, text=True, env={**__import__("os").environ,
                                                               "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
                                                               "DOTNET_NOLOGO": "1"})
    print(run_.stdout.strip())
    if run_.returncode != 0:
        print(run_.stderr[-3000:])
        sys.exit("model conversion failed")
    return json.loads(schema.read_bytes().decode("utf-16-le"))


def diagram_layout(model_json):
    tags = {t["name"]: t.get("lineageTag") for t in model_json["model"]["tables"]}
    return {"version": "1.1.0", "diagrams": [{
        "ordinal": 0, "scrollPosition": {"x": 0, "y": 0},
        "nodes": [{"location": {"x": 40 + 300 * i, "y": 40}, "nodeIndex": name, "nodeLineageTag": tag,
                   "size": {"height": 300, "width": 234}, "zIndex": 0} for i, (name, tag) in enumerate(tags.items())],
        "name": "All tables", "zoomValue": 100, "pinKeyFieldsToTop": False, "showExtraHeaderInfo": False,
        "hideKeyFieldsWhenCollapsed": False, "tablesLocked": False}],
        "selectedDiagram": "All tables", "defaultDiagram": "All tables"}


def main(src_pbix, settings_path):
    settings = json.loads(pathlib.Path(settings_path).read_text())
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    model_dir = write_model(out, settings)
    schema = out / "DataModelSchema.json"
    model_json = model_schema(model_dir, schema)

    zin = zipfile.ZipFile(src_pbix)
    orig_layout = json.loads(zin.read("Report/Layout").decode("utf-16-le"))
    bookmarks = []
    layout = build_layout(orig_layout, bookmarks)
    diagram = diagram_layout(model_json)

    theme = "Report/StaticResources/SharedResources/BaseThemes/CY26SU02.json"
    dst = out / "Quality_Dashboard_V2.pbit"
    entries = [
        ("Version", zin.read("Version")),
        ("[Content_Types].xml", CONTENT_TYPES.encode("utf-8")),
        ("DataModelSchema", schema.read_bytes()),
        ("DiagramLayout", json.dumps(diagram).encode("utf-16-le")),
        ("Report/Layout", json.dumps(layout, ensure_ascii=False).encode("utf-16-le")),
        ("Settings", zin.read("Settings")),
        ("Metadata", zin.read("Metadata")),
        (theme, zin.read(theme)),
    ]
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            z.writestr(name, data)
    print(f"written {dst} ({dst.stat().st_size:,} bytes): {len(layout['sections'])} pages, {len(bookmarks)} bookmarks")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else HERE / "databricks.local.json")
