"""Trial synthesis pages (functional specification, sheets TS P1 Home and TS P2 Summary): measures over the trial rows
of Quality Tracker (columns Trial Type, Run Number, Coquille, TS Value, TS Range, TS USL, TS LSL of the query).

Decisions taken from the text of the specification:
- sigma = average moving range / 1.128 (d2 for n = 2), the moving ranges in time order (calculated in the query);
- Cp = (USL - LSL) / 6 sigma, Cpk = min(USL - mean, mean - LSL) / 3 sigma, one-sided with a single limit (the text
  names the columns Cm / Cmk but gives these formulas only);
- capability colours: 1.67 and more, from 1.33 to 1.66, below 1.33 (report colours: blue, amber, red);
- mean and sigma of the population per coquille (H03) only for one characteristic at a time: a mean of several
  characteristics mixes their units (validation rule of the specification: no misleading figure);
- the Summary matrix shows its statistics on the characteristic rows only (not on the inspection plan and test rows);
- target value, Key Field and Method come from the data product (nominal_value, kpc_code_raw, statistical_method):
  in the QUAL catalog (domain_qual_qua), empty in PRD that does not have them yet (build_template.ENVIRONMENTS); the
  distinct parts wait for part_traceability and show "–" (Project and Version are out of scope).
The conformity rates reuse the measures of the report: Char Pass / Char Fail (characteristic results) and
Inspections Pass / Inspections Fail (test results, process_status).
"""
import cpk_model as cm

Q = "'Quality Tracker'"
FOLDER = "Trial synthesis"
SUMMARY = "Trial synthesis\\Summary"
CHAR = f"{Q}[Characteristic]"
BLUE, AMBER, RED, TEXT = "#2F6EBA", "#B7791F", "#C00000", "#1B2A41"
TO_COME = "–"  # data not in the data product yet
COQUILLE_HINT = "Choose one inspection plan, test name and characteristic to see this chart"


def m(name, expr, fmt, folder, desc):
    return (name, expr, fmt, folder, desc, None)


def ready(field):
    """True when the data product has the field (its column name is set in build_template.TS_FIELDS)."""
    return cm.bt.TS_FIELDS.get(field) is not None


def waiting(name, what):
    return m(name, at_char(f"IF(NOT ISBLANK([Measured Values]), \"{TO_COME}\")"), None, SUMMARY,
             f"{what}: not in the data product yet (shows {TO_COME}).")


def listing(column):
    """The values of a text column (usually one per characteristic), blank when there is none: an empty text would
    show the matrix rows of combinations that do not exist."""
    c = f"{Q}[{column}]"
    return (f"VAR _t = CONCATENATEX(FILTER(VALUES({c}), NOT ISBLANK({c})), {c}, \", \", {c}, ASC)\n"
            f"\tRETURN IF(_t <> \"\", _t)")


def at_char(expr):
    """Only on the characteristic rows of the matrix."""
    return f"IF(\n\tISINSCOPE({CHAR}),\n\t{expr}\n)"


BASE = [
    m("TS Values", f"COUNT({Q}[TS Value])", "#,0", FOLDER,
      "Number of measured values (M): variable characteristics of the trial rows."),
    m("TS Mean", f"AVERAGE({Q}[TS Value])", "0.###", FOLDER, "Mean of the measured values (X bar)."),
    m("TS Sigma", f"DIVIDE(AVERAGE({Q}[TS Range]), 1.128)", "0.###", FOLDER,
      "Sigma = average moving range / 1.128 (d2 for n = 2); moving ranges of each characteristic in time order."),
    m("TS Min", f"MIN({Q}[TS Value])", "0.###", FOLDER, "Smallest measured value."),
    m("TS Max", f"MAX({Q}[TS Value])", "0.###", FOLDER, "Largest measured value."),
    m("TS IT Min", f"MIN({Q}[TS LSL])", "0.###", FOLDER,
      "Lower specification limit (IT min) of the last trial value of the characteristic."),
    m("TS IT Max", f"MAX({Q}[TS USL])", "0.###", FOLDER,
      "Upper specification limit (IT max) of the last trial value of the characteristic."),
    m("TS Minus 3 Sigma", "VAR _x = [TS Mean]\nVAR _s = [TS Sigma]\nRETURN\n\tIF(NOT ISBLANK(_x) && NOT ISBLANK(_s), _x - 3 * _s)",
      "0.###", FOLDER, "X bar - 3 sigma."),
    m("TS Plus 3 Sigma", "VAR _x = [TS Mean]\nVAR _s = [TS Sigma]\nRETURN\n\tIF(NOT ISBLANK(_x) && NOT ISBLANK(_s), _x + 3 * _s)",
      "0.###", FOLDER, "X bar + 3 sigma."),
    m("TS Cp", "VAR _s = [TS Sigma]\nVAR _u = [TS IT Max]\nVAR _l = [TS IT Min]\nRETURN\n"
               "\tIF(NOT ISBLANK(_u) && NOT ISBLANK(_l) && _s > 0, (_u - _l) / (6 * _s))",
      "0.00", FOLDER, "Cp = (USL - LSL) / (6 sigma); empty when a limit is missing."),
    m("TS Cpk", "VAR _x = [TS Mean]\nVAR _s = [TS Sigma]\nVAR _u = [TS IT Max]\nVAR _l = [TS IT Min]\nRETURN\n"
                "\tIF(\n\t\t_s > 0 && NOT ISBLANK(_x),\n\t\tSWITCH(\n\t\t\tTRUE(),\n"
                "\t\t\tNOT ISBLANK(_u) && NOT ISBLANK(_l), MIN(_u - _x, _x - _l) / (3 * _s),\n"
                "\t\t\tNOT ISBLANK(_u), (_u - _x) / (3 * _s),\n\t\t\tNOT ISBLANK(_l), (_x - _l) / (3 * _s)\n\t\t)\n\t)",
      "0.00", FOLDER, "Cpk = min(USL - X bar, X bar - LSL) / (3 sigma); one-sided when only one limit exists."),
]

# Page 1, client feedback of 02/12/2026: "Part tests" and "Characteristics – Pass & Fail" become one chart, with a field
# parameter to choose the axis (Test name or Characteristic). OK % / NOK % follow the choice: the test status
# (process_status) per test, the characteristic results per characteristic, as in the text of the specification.
BREAKDOWN = "Trial Breakdown"
BREAKDOWN_ITEMS = [("Test name", f"{Q}[Process Name]"), ("Characteristic", f"{Q}[Characteristic]")]


def extra_tables():
    return [dict(name=BREAKDOWN, tmdl=cm.bt.field_parameter_tmdl(BREAKDOWN, BREAKDOWN_ITEMS))]


def by_breakdown(test, char):
    return (f"VAR _by = SELECTEDVALUE('{BREAKDOWN}'[{BREAKDOWN} Order])\nRETURN\n"
            f"\tIF(_by = 1, {char}, {test})")


HOME = [  # page 1
    m("TS One Characteristic",
      f"INT(HASONEVALUE({Q}[Part]) && HASONEVALUE({Q}[Test]) && HASONEVALUE({CHAR}))", "0", FOLDER,
      "1 when the selection holds a single characteristic (one inspection plan, test and characteristic)."),
    m("TS Coquille Mean", "IF([TS One Characteristic] = 1, [TS Mean])", "0.###", FOLDER,
      "Mean of the measured values, for one characteristic at a time (H03, per coquille)."),
    m("TS Coquille Sigma", "IF([TS One Characteristic] = 1, [TS Sigma])", "0.###", FOLDER,
      "Sigma (average moving range / 1.128), for one characteristic at a time (H03, per coquille)."),
    m("TS OK %", by_breakdown("[Inspection Pass %]", "[Char Pass %]"), "0.0%", FOLDER,
      "OK share of the Pass & Fail chart: tests (status) by test name, measured values by characteristic."),
    m("TS NOK %", by_breakdown("[Inspection Fail %]", "[Char Fail %]"), "0.0%", FOLDER,
      "NOK share of the Pass & Fail chart: tests (status) by test name, measured values by characteristic."),
    m("TS Assessed", by_breakdown("[Inspections Assessed]", "[Char Evaluated]"), "#,0", FOLDER,
      "Tests assessed (by test name) or values evaluated (by characteristic): tooltip of the Pass & Fail chart."),
    m("TS Coquille Hint",
      f'IF([TS One Characteristic] = 1, "", "{COQUILLE_HINT}")', None, FOLDER,
      "Text in the Mean and StDev cells of H03 while they are empty: they need one characteristic; empty text "
      "otherwise, as the reminders of More filters (V28; the header card of the run was removed at the client's "
      "request)."),
]


def color(name, expr, desc):
    return m(name, expr, None, SUMMARY, desc)


SUMMARY_MEASURES = [  # page 2: the columns of the matrix, in the order of the text of the specification
    m("Summary KPC", at_char(f"SELECTEDVALUE({Q}[KPC])"), None, SUMMARY, "KPC label of the characteristic."),
    m("Summary IT Min", at_char("[TS IT Min]"), "0.###", SUMMARY, "IT min: lower specification limit."),
    m("Summary IT Max", at_char("[TS IT Max]"), "0.###", SUMMARY, "IT max: upper specification limit."),
    m("Summary Min", at_char("[TS Min]"), "0.###", SUMMARY, "MinDist: smallest measured value."),
    m("Summary Max", at_char("[TS Max]"), "0.###", SUMMARY, "MaxDist: largest measured value."),
    m("Summary Mean", at_char("[TS Mean]"), "0.###", SUMMARY, "Mean: X bar."),
    m("Summary StDev", at_char("[TS Sigma]"), "0.###", SUMMARY, "StDev: sigma = average moving range / 1.128."),
    m("Summary Minus 3 Sigma", at_char("[TS Minus 3 Sigma]"), "0.###", SUMMARY, "X bar - 3 sigma."),
    m("Summary Plus 3 Sigma", at_char("[TS Plus 3 Sigma]"), "0.###", SUMMARY, "X bar + 3 sigma."),
    m("Summary Cp", at_char("[TS Cp]"), "0.00", SUMMARY, "Cp (formula of the specification)."),
    m("Summary Cpk", at_char("[TS Cpk]"), "0.00", SUMMARY, "Cpk (formula of the specification)."),
    m("Summary OK Count", "[Char Pass]", "#,0", SUMMARY, "OKCount: characteristic results Pass."),
    m("Summary M", "[TS Values]", "#,0", SUMMARY, "M: number of measured values."),
    m("Summary KPC Code", at_char(f"SELECTEDVALUE({Q}[Key KPC Code])"), "0", SUMMARY,
      "Selected KPC: KPC code of the characteristic (key_kpc)."),
    m("Summary Target Value", at_char(f"MAX({Q}[TS Nominal])"), "0.###", SUMMARY,
      "Selected Target Value: nominal of the last trial value of the characteristic.")
    if ready("nominal") else waiting("Summary Target Value", "Selected Target Value (nominal)"),
    waiting("Summary Distinct Parts", "Nb of distinct parts measured (part_traceability)"),
    m("Summary Key Field", at_char(listing("Key Field")), None, SUMMARY,
      "Key Field: critical characteristic symbol (DOKUPFLICHT in QDA).")
    if ready("key_field") else waiting("Summary Key Field", "Key Field (DOKUPFLICHT)"),
    m("Summary Method", at_char(listing("Method")), None, SUMMARY,
      "Statistical method of the characteristic (METHODE in QDA).")
    if ready("method") else waiting("Summary Method", "Method (METHODE)"),
    color("Summary Cpk Color",
          f"VAR _c = [Summary Cpk]\nRETURN\n\tSWITCH(\n\t\tTRUE(),\n\t\tISBLANK(_c), \"{TEXT}\",\n"
          f"\t\t_c >= 1.67, \"{BLUE}\",\n\t\t_c >= 1.33, \"{AMBER}\",\n\t\t\"{RED}\"\n\t)",
          "Colour of Cpk: 1.67 and more blue, from 1.33 to 1.66 amber, below 1.33 red."),
    color("Summary Min Color",
          f"VAR _l = [Summary IT Min]\nRETURN\n\tIF(NOT ISBLANK(_l) && [Summary Min] < _l, \"{RED}\", \"{TEXT}\")",
          "Red when the smallest value is below the lower limit."),
    color("Summary Max Color",
          f"VAR _u = [Summary IT Max]\nRETURN\n\tIF(NOT ISBLANK(_u) && [Summary Max] > _u, \"{RED}\", \"{TEXT}\")",
          "Red when the largest value is above the upper limit."),
]

TS_MEASURES = BASE + HOME + SUMMARY_MEASURES
