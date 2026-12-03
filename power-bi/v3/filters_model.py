"""More filters (client feedback): the More filters button shows when its filters have a selection, and the panel
reminds the selection of each filter.

One pair of measures per panel, as the panels differ from page to page: the number of filters of the panel with a
selection, and the colour of the outline of the button (Fail orange when there is one, else white: no change on the
white button). One measure per filter of the panels (V21): the reminder of its selection, under its slicer. The recap
of the other filters at the bottom of the panel (V22): the table 'Filter List', the measure Filter Selection and one
measure per panel with the rows it lists. The Trial synthesis pages have their own panel (V28): KPC label, Key field
and Trial type, their recap names the filters of their bar (Inspection plan, Test name, ...).
"""
Q = "'Quality Tracker'"
PANELS = {  # set: (pages, columns of the More filters panel)
    "1": (("overview", "chars", "fails"), [f"{Q}[KPC]", f"{Q}[Press]"]),
    "2": (("rl",), [f"{Q}[Inspection Reason]", f"{Q}[KPC]"]),
    "3": (("cpk",), [f"{Q}[Inspection Reason]", "'Cpk Threshold'[Threshold]", "'Cpk Status'[Status]"]),
    "4": (("trend",), [f"{Q}[Inspection Reason]", "'Cpk Threshold'[Threshold]"]),
    "5": (("ts_home", "ts_summary"), [f"{Q}[KPC]", f"{Q}[Key Field]", f"{Q}[Trial Type]"]),  # Trial synthesis (V28)
}
FOLDER = "More filters"
TRIAL_TYPE = f"{Q}[Trial Type]"


def set_of(page_key):
    return next(k for k, (pages, _) in PANELS.items() if page_key in pages)


def chosen(column):
    """DAX condition: the filter of the column has a selection. Trial Type: the Trial synthesis pages keep the trial
    rows with a page filter (Trial and Development), so ISFILTERED is always true there; a selection leaves a type
    out."""
    if column == TRIAL_TYPE:
        return (f"ISFILTERED({column})\n\t\t&& NOT ISEMPTY(\n\t\t\tEXCEPT(\n"
                f"\t\t\t\tCALCULATETABLE(VALUES({column}), ALL({Q}), NOT ISBLANK({column})),\n"
                f"\t\t\t\tFILTERS({column})\n\t\t\t)\n\t\t)")
    return f"ISFILTERED({column})"


FILTER_MEASURES = []  # (name, expression, format, folder, description, dynamic format)
for key, (pages, columns) in PANELS.items():
    count = f"More Filters On {key}"
    names = ", ".join(c.split("[")[1].rstrip("]") for c in columns)
    FILTER_MEASURES += [
        (count, " +\n".join(f"INT({chosen(c)})" for c in columns), "0", FOLDER,
         f"Filters of the More filters panel ({names}) with a selection; pages: {', '.join(pages)}.", None),
        (f"More Filters Outline {key}", f'IF([{count}] > 0, "#ED7D31", "#FFFFFF")', None, FOLDER,
         "Outline of the More filters button: Fail orange when a filter of its panel has a selection, else white.",
         None),
    ]


# Reminder of the selection, under each slicer of the More filters panel: "Selected: A, B, C +2", empty when the
# filter has no selection (client feedback of 30/11/2026). FILTERS: the values chosen in the slicer, not the values that
# the other filters leave. Long values are cut so that the reminder holds in two lines of the panel.
SELECTION = {  # column: name of the measure
    f"{Q}[Press]": "Selection Press",
    f"{Q}[KPC]": "Selection KPC",
    f"{Q}[Inspection Reason]": "Selection Inspection Reason",
    "'Cpk Threshold'[Threshold]": "Selection Cpk Threshold",
    "'Cpk Status'[Status]": "Selection Cpk Status",
    f"{Q}[Key Field]": "Selection Key Field",  # Trial synthesis (V28); its KPC label is the KPC column above
    TRIAL_TYPE: "Selection Trial Type",
}
SHOWN = 3  # values written, then "+n"
CUT = 20  # longest value written in full


def _selection(column):
    if column.endswith("[Threshold]"):
        value = f'FORMAT({column}, "0.00")'
    else:
        value = (f'VAR _v = IF(ISBLANK({column}), "(Blank)", {column})\n\t\t\t\tRETURN '
                 f'IF(LEN(_v) > {CUT}, LEFT(_v, {CUT - 1}) & "…", _v)')
    return (f"VAR _chosen = FILTERS({column})\nVAR _n = COUNTROWS(_chosen)\nRETURN\n"
            f"\tSWITCH(\n\t\tTRUE(),\n\t\tNOT ({chosen(column)}), \"\",\n"
            f'\t\t_n = 0, "Selected: no data with the other filters",\n'
            f'\t\t"Selected: "\n\t\t\t& CONCATENATEX(\n\t\t\t\tTOPN({SHOWN}, _chosen, {column}, ASC),\n'
            f'\t\t\t\t{value},\n\t\t\t\t", ", {column}, ASC\n\t\t\t)\n'
            f'\t\t\t& IF(_n > {SHOWN}, " +" & FORMAT(_n - {SHOWN}, "0"))\n\t)')


for _column, _name in SELECTION.items():
    FILTER_MEASURES.append((_name, _selection(_column), None, FOLDER,
                            f"Reminder of the selection of this More filters filter: its first {SHOWN} values (cut at "
                            f"{CUT} characters), then the number of the others; empty when it has no selection.", None))


# Recap of the other filters, at the bottom of the More filters panel (client request of 30/11/2026): a table lists the
# filters of the page bar and of the other pages that have a selection (Plant, Part, Test, ...), with their selection;
# the filters of the panel are left out (each has its reminder under its slicer). The list of the filters is a small
# table without relationship; one measure gives the selection of the filter of the row, empty when it has none (the
# table then hides the row). Period is always listed: it always applies (Year by default; the Trial synthesis pages
# have no period filter: "All loaded data"). The Trial synthesis pages name the filters as their bar does (V28).
LIST_TABLE = "Filter List"
RECAP = [  # (name in the list, column), in the order of the list
    ("Plant", f"{Q}[Plant]"), ("Part", f"{Q}[Part]"), ("Inspection plan", f"{Q}[Part]"), ("Test", f"{Q}[Test]"),
    ("Process", f"{Q}[Process Name]"), ("Test name", f"{Q}[Process Name]"),
    ("Characteristic", f"{Q}[Characteristic]"), ("Run #", f"{Q}[Run Number]"),
    ("Inspection reason", f"{Q}[Inspection Reason]"), ("Date", f"{Q}[Date]"), ("Period", "'Period'[Period]"),
    ("Press", f"{Q}[Press]"), ("KPC", f"{Q}[KPC]"),
]
RECAP_ROWS = {  # rows listed by the recap of each chapter (the filters of its pages), less those of the panel
    "plant": ["Plant", "Part", "Test", "Process", "Characteristic", "Inspection reason", "Date", "Period", "Press",
              "KPC"],
    "trial": ["Inspection plan", "Test name", "Characteristic", "Run #", "Period"],
}
TRIAL_SET = "5"
RECAP_CUT = 24  # longest value written in full in the recap
RECAP_MEASURE = "Filter Selection"
NO_DATA = "no data with the other filters"


def extra_tables():
    rows = ", ".join(f'{{"{name}", {i}}}' for i, (name, _) in enumerate(RECAP, 1))
    return [dict(name=LIST_TABLE, columns=[("Filter", "string", "type text", False, None),
                                           ("Order", "int64", "Int64.Type", True, "0")], measures=[],
                 source_m=f"let\n    Source = #table(type table [Filter = text, Order = Int64.Type], {{{rows}}})"
                          "\nin\n    Source",
                 sort_by={"Filter": "Order"},
                 info={"Filter": (None, "Filters listed by the recap of the More filters panel (no relationship: "
                                        "the measure Filter Selection reads the filter of each row).")})]


def _recap_values(column, key):
    """Selection of a filter in the recap: first values cut at RECAP_CUT characters, then +n; empty without one."""
    chosen, n, v = f"_chosen{key}", f"_n{key}", f"_v{key}"
    return (f"IF(\n\t\t\tISFILTERED({column}),\n\t\t\tVAR {chosen} = FILTERS({column})\n"
            f"\t\t\tVAR {n} = COUNTROWS({chosen})\n\t\t\tRETURN\n\t\t\t\tIF(\n\t\t\t\t\t{n} = 0, \"{NO_DATA}\",\n"
            f"\t\t\t\t\tCONCATENATEX(\n\t\t\t\t\t\tTOPN({SHOWN}, {chosen}, {column}, ASC),\n"
            f'\t\t\t\t\t\tVAR {v} = IF(ISBLANK({column}), "(Blank)", {column})\n'
            f'\t\t\t\t\t\tRETURN IF(LEN({v}) > {RECAP_CUT}, LEFT({v}, {RECAP_CUT - 1}) & "…", {v}),\n'
            f'\t\t\t\t\t\t", ", {column}, ASC\n\t\t\t\t\t)\n'
            f'\t\t\t\t\t\t& IF({n} > {SHOWN}, " +" & FORMAT({n} - {SHOWN}, "0"))\n\t\t\t\t)\n\t\t)')


def _recap_dates(column):
    """Date range of the date filter: first and last day chosen, empty without a selection."""
    return (f"IF(\n\t\t\tISFILTERED({column}),\n\t\t\tVAR _days = FILTERS({column})\n"
            f"\t\t\tVAR _first = MINX(_days, {column})\n\t\t\tVAR _last = MAXX(_days, {column})\n\t\t\tRETURN\n"
            f'\t\t\t\tSWITCH(\n\t\t\t\t\tTRUE(),\n\t\t\t\t\tISBLANK(_first), "{NO_DATA}",\n'
            f'\t\t\t\t\t_first = _last, FORMAT(_first, "d mmm yyyy"),\n'
            f'\t\t\t\t\tFORMAT(_first, "d mmm yyyy") & " – " & FORMAT(_last, "d mmm yyyy")\n\t\t\t\t)\n\t\t)')


def _recap_branch(name, column):
    if name == "Date":
        return _recap_dates(column)
    if name == "Period":
        return "[Period Label]"  # the period chosen in words; "All loaded data" without one
    return _recap_values(column, "".join(w.capitalize() for w in name.split() if w.isalnum()))  # Run #: _vRun


FILTER_MEASURES.append((
    RECAP_MEASURE,
    f"SWITCH(\n\tSELECTEDVALUE('{LIST_TABLE}'[Filter]),\n"
    + "".join(f'\t"{name}",\n\t\t{_recap_branch(name, column)},\n' for name, column in RECAP).rstrip(",\n")
    + "\n)",
    None, FOLDER,
    f"Selection of the filter of the row of '{LIST_TABLE}' (recap of the More filters panel): its first {SHOWN} values "
    f"(cut at {RECAP_CUT} characters) then the number of the others, the dates chosen, or the period; empty when "
    "the filter has no selection.", None))

_RECAP_COLUMNS = dict(RECAP)
for _key, (_pages, _columns) in PANELS.items():
    _rows = RECAP_ROWS["trial" if _key == TRIAL_SET else "plant"]
    _listed = [n for n in _rows if _RECAP_COLUMNS[n] not in _columns]  # in the panel: reminder under the slicer
    FILTER_MEASURES.append((
        f"Other Filters {_key}",
        f"IF(\n\tSELECTEDVALUE('{LIST_TABLE}'[Filter]) IN {{ "
        + ", ".join(f'"{n}"' for n in _listed) + f" }},\n\t[{RECAP_MEASURE}]\n)",
        None, FOLDER,
        f"Recap of the More filters panel of the pages {', '.join(_pages)}: [{RECAP_MEASURE}] for the filters that "
        f"are not in the panel ({', '.join(_listed)}); the filters of the panel have their reminder under their "
        "slicer.", None))
