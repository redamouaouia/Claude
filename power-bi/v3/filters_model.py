"""More filters (client feedback): the More filters button shows when its filters have a selection, and the panel
reminds the selection of each filter.

One pair of measures per panel, as the panels differ from page to page: the number of filters of the panel with a
selection, and the colour of the outline of the button (Fail orange when there is one, else white: no change on the
white button). One measure per filter of the panels (V21): the reminder of its selection, under its slicer.
"""
Q = "'Quality Tracker'"
PANELS = {  # set: (pages, columns of the More filters panel)
    "1": (("overview", "chars", "fails"), [f"{Q}[KPC]", f"{Q}[Press]"]),
    "2": (("rl",), [f"{Q}[Inspection Reason]", f"{Q}[KPC]"]),
    "3": (("cpk",), [f"{Q}[Inspection Reason]", "'Cpk Threshold'[Threshold]", "'Cpk Status'[Status]"]),
    "4": (("trend",), [f"{Q}[Inspection Reason]", "'Cpk Threshold'[Threshold]"]),
}
FOLDER = "More filters"


def set_of(page_key):
    return next(k for k, (pages, _) in PANELS.items() if page_key in pages)


FILTER_MEASURES = []  # (name, expression, format, folder, description, dynamic format)
for key, (pages, columns) in PANELS.items():
    count = f"More Filters On {key}"
    names = ", ".join(c.split("[")[1].rstrip("]") for c in columns)
    FILTER_MEASURES += [
        (count, " +\n".join(f"INT(ISFILTERED({c}))" for c in columns), "0", FOLDER,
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
            f"\tSWITCH(\n\t\tTRUE(),\n\t\tNOT ISFILTERED({column}), \"\",\n"
            f'\t\t_n = 0, "Selected: no data with the other filters",\n'
            f'\t\t"Selected: "\n\t\t\t& CONCATENATEX(\n\t\t\t\tTOPN({SHOWN}, _chosen, {column}, ASC),\n'
            f'\t\t\t\t{value},\n\t\t\t\t", ", {column}, ASC\n\t\t\t)\n'
            f'\t\t\t& IF(_n > {SHOWN}, " +" & FORMAT(_n - {SHOWN}, "0"))\n\t)')


for _column, _name in SELECTION.items():
    FILTER_MEASURES.append((_name, _selection(_column), None, FOLDER,
                            f"Reminder of the selection of this More filters filter: its first {SHOWN} values (cut at "
                            f"{CUT} characters), then the number of the others; empty when it has no selection.", None))
