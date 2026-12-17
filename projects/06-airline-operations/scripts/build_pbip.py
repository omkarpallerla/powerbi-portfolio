"""Generate Power BI Project (PBIP) folders: TMDL semantic model + PBIR report."""
import json, os, sys, shutil

ROOT = os.path.abspath(sys.argv[1])
DATA = os.path.join(ROOT, sys.argv[2] if len(sys.argv) > 2 else 'data')
SCH = 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition'

THEME = {"name": "Portfolio", "dataColors": ["#1F4E79", "#2E86AB", "#F18F01", "#C73E1D", "#3B8B5A", "#8E6C8A", "#6C757D", "#A4C3D2"],
         "background": "#FFFFFF", "foreground": "#1B1B1B", "tableAccent": "#1F4E79",
         "textClasses": {"title": {"fontFace": "Segoe UI Semibold", "fontSize": 12, "color": "#1B1B1B"},
                         "callout": {"fontFace": "Segoe UI Semibold", "fontSize": 26, "color": "#1F4E79"},
                         "label": {"fontFace": "Segoe UI", "fontSize": 10, "color": "#444444"}}}

def lit(v):
    if isinstance(v, bool): return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)): return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}}

def w(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(content if isinstance(content, str) else json.dumps(content, indent=2))

# ---------------- TMDL -----------------
MTYPE = {'string': 'type text', 'int64': 'Int64.Type', 'double': 'type number', 'dateTime': 'type date'}

def table_tmdl(name, csv, cols, measures=(), date_table=False, hidden=(), calc=()):
    L = [f"table {name}"]
    if date_table: L.append("\tdataCategory: Time")
    L.append("")
    for m in measures:
        mname, expr, fmt = m[0], m[1], m[2]
        folder = m[3] if len(m) > 3 else None
        L.append(f"\tmeasure '{mname}' = ```")
        for line in expr.strip().split('\n'):
            L.append("\t\t\t" + line)
        L.append("\t\t\t```")
        if fmt: L.append(f"\t\tformatString: {fmt}")
        if folder: L.append(f"\t\tdisplayFolder: {folder}")
        L.append("")
    for c, t, *rest in cols:
        L.append(f"\tcolumn {c}")
        L.append(f"\t\tdataType: {t}")
        if rest and rest[0]: L.append(f"\t\tformatString: {rest[0]}")
        if date_table and c == 'Date': L.append("\t\tisKey")
        if c in hidden: L.append("\t\tisHidden")
        L.append(f"\t\tsummarizeBy: none")
        L.append(f"\t\tsourceColumn: {c}")
        if c == 'Month' and date_table: L.append("\t\tsortByColumn: MonthNum")
        if c == 'Weekday' and date_table: L.append("\t\tsortByColumn: WeekdayNum")
        L.append("")
    for cname, expr, sort_by in calc:
        L += [f"\tcolumn '{cname}' = {expr}", "\t\tdataType: string", "\t\tsummarizeBy: none"]
        if sort_by: L.append(f"\t\tsortByColumn: {sort_by}")
        L.append("")
    path = os.path.normpath(os.path.join(DATA, csv))
    types = ", ".join('{"%s", %s}' % (c, MTYPE[t]) for c, t, *_ in cols)
    L += [f"\tpartition {name} = m", "\t\tmode: import", "\t\tsource =",
          "\t\t\t\tlet",
          f"\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & \"\\{csv}\"), [Delimiter=\",\", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),",
          "\t\t\t\t    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
          f"\t\t\t\t    Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, \"en-US\")",
          "\t\t\t\tin", "\t\t\t\t    Typed", ""]
    return "\n".join(L) + "\n"

def model(proj, tables, rels):
    sm = os.path.join(ROOT, proj, f"{proj}.SemanticModel")
    w(os.path.join(sm, 'definition.pbism'), {"version": "4.2", "settings": {}})
    w(os.path.join(sm, 'definition', 'database.tmdl'), "database\n\tcompatibilityLevel: 1600\n")
    ml = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
          "\tdiscourageImplicitMeasures", "\tsourceQueryCulture: en-US", ""]
    for t in tables: ml.append(f"ref table {t[0]}")
    ml += ["", "annotation __PBI_TimeIntelligenceEnabled = 0"]
    w(os.path.join(sm, 'definition', 'model.tmdl'), "\n".join(ml) + "\n")
    # One parameter holds the data folder, so a new clone only changes it in one place
    w(os.path.join(sm, 'definition', 'expressions.tmdl'),
      f'expression DataFolder = "{os.path.normpath(DATA)}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
      '\tannotation PBI_ResultType = Text\n')
    for t in tables:
        w(os.path.join(sm, 'definition', 'tables', f"{t[0]}.tmdl"), table_tmdl(t[0], t[1], t[2], t[3] if len(t) > 3 else (), **(t[4] if len(t) > 4 else {})))
    if rels:
        R = []
        for i, (f, to) in enumerate(rels):
            R += [f"relationship r{i+1}", f"\tfromColumn: {f}", f"\ttoColumn: {to}", ""]
        w(os.path.join(sm, 'definition', 'relationships.tmdl'), "\n".join(R))

# ---------------- PBIR -----------------
def fld(ref):
    ent, prop = ref.split('.', 1)
    kind = 'Measure' if prop.startswith('[') else 'Column'
    prop = prop.strip('[]')
    return {kind: {"Expression": {"SourceRef": {"Entity": ent}}, "Property": prop}}, f"{ent}.{prop}", prop

NICE = {"FacilityName": "Hospital", "HospitalType": "Type", "OwnershipGroup": "Ownership", "StarLabel": "Rating",
        "YearMonth": "Month", "country": "Country", "year": "Year", "Description": "Product", "Hour": "Departure hour", "CancelReason": "Cancellation reason"}

def visual(name, vtype, pos, roles=None, title=None, sort=None, objects=None, vco=None, units=None):
    v = {"visualType": vtype, "drillFilterOtherVisuals": True}
    if roles:
        qs = {}
        for role, refs in roles.items():
            proj = []
            for r in refs:
                f, qref, nref = fld(r)
                pj = {"field": f, "queryRef": qref, "nativeQueryRef": nref}
                if 'Column' in f: pj["displayName"] = NICE.get(nref, nref)
                proj.append(pj)
            qs[role] = {"projections": proj}
        v["query"] = {"queryState": qs}
        if sort:
            f, _, _ = fld(sort[0])
            v["query"]["sortDefinition"] = {"sort": [{"field": f, "direction": sort[1]}], "isDefaultSort": True}
    if objects: v["objects"] = objects
    if vtype in ("tableEx", "pivotTable"):  # bigger text so tables fill their cards
        for k in ("values", "columnHeaders", "rowHeaders", "total"):
            v.setdefault("objects", {}).setdefault(k, [{"properties": {"fontSize": lit(10)}}])
    if vtype in ("clusteredBarChart", "clusteredColumnChart"):
        v.setdefault("objects", {})["labels"] = [{"properties": {"show": lit(True), "fontSize": lit(8), **({"labelDisplayUnits": lit(units)} if units else {})}}]
    c = {"title": [{"properties": {"show": lit(bool(title)), "fontSize": lit(11), "bold": lit(True), "fontColor": {"solid": {"color": lit("#1B1B1B")}}, **({"text": lit(title)} if title else {})}}],
         "background": [{"properties": {"show": lit(True), "color": {"solid": {"color": lit("#FFFFFF")}}}}],
         "border": [{"properties": {"show": lit(vtype not in ('textbox',)), "color": {"solid": {"color": lit("#E3E6EA")}}, "radius": lit(6)}}]}
    if vco: c.update(vco)
    v["visualContainerObjects"] = c
    x, y, wd, ht = pos
    return {"$schema": f"{SCH}/visualContainer/1.0.0/schema.json", "name": name,
            "position": {"x": x, "y": y, "z": 0, "width": wd, "height": ht}, "visual": v}

def textbox(name, pos, lines):
    paras = []
    for text, size, bold, color in lines:
        paras.append({"textRuns": [{"value": text, "textStyle": {"fontSize": f"{size}pt", "fontWeight": "bold" if bold else "normal", "color": color}}]})
    return visual(name, "textbox", pos, objects={"general": [{"properties": {"paragraphs": paras}}]})

def card(name, pos, measure, label, units=None):
    lab = [{"properties": {"labelDisplayUnits": lit(units)}}] if units else None
    o = {"categoryLabels": [{"properties": {"show": lit(False)}}]}
    if lab: o["labels"] = lab
    return visual(name, "card", pos, {"Values": [measure]}, title=label, objects=o)

def slicer(name, pos, col, label):
    return visual(name, "slicer", pos, {"Values": [col]}, title=label,
                  objects={"data": [{"properties": {"mode": lit("Dropdown")}}], "header": [{"properties": {"show": lit(False)}}]})

def report(proj, pages):
    rp = os.path.join(ROOT, proj, f"{proj}.Report")
    w(os.path.join(ROOT, proj, f"{proj}.pbip"), {"version": "1.0", "artifacts": [{"report": {"path": f"{proj}.Report"}}], "settings": {"enableAutoRecovery": True}})
    w(os.path.join(rp, 'definition.pbir'), {"version": "4.0", "datasetReference": {"byPath": {"path": f"../{proj}.SemanticModel"}}})
    w(os.path.join(rp, 'definition', 'version.json'), {"$schema": f"{SCH}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    w(os.path.join(rp, 'StaticResources', 'RegisteredResources', 'PortfolioTheme.json'), THEME)
    w(os.path.join(rp, 'definition', 'report.json'), {
        "$schema": f"{SCH}/report/1.0.0/schema.json",
        "themeCollection": {"customTheme": {"name": "PortfolioTheme.json", "reportVersionAtImport": "5.55", "type": "RegisteredResources"}},
        "layoutOptimization": "None",
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "PortfolioTheme.json", "path": "PortfolioTheme.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True}})
    order = []
    for pid, disp, visuals in pages:
        order.append(pid)
        pp = os.path.join(rp, 'definition', 'pages', pid)
        w(os.path.join(pp, 'page.json'), {"$schema": f"{SCH}/page/1.0.0/schema.json", "name": pid, "displayName": disp,
                                          "displayOption": "FitToPage", "height": 720, "width": 1280,
                                          "objects": {"background": [{"properties": {"color": {"solid": {"color": lit("#F4F6F9")}}, "transparency": lit(0)}}]}})
        for v in visuals:
            w(os.path.join(pp, 'visuals', v['name'], 'visual.json'), v)
    w(os.path.join(rp, 'definition', 'pages', 'pages.json'), {"$schema": f"{SCH}/pagesMetadata/1.0.0/schema.json", "pageOrder": order, "activePageName": order[0]})

def header(title, sub):
    return textbox("hdr", (20, 6, 870, 70), [(title, 18, True, "#1F4E79"), (sub, 9, False, "#555555")])

def kpis(prefix, items, y=78):
    n = len(items); gap = 12; wd = (1240 - gap * (n - 1)) / n
    return [card(f"{prefix}{i}", (20 + i * (wd + gap), y, wd, 92), it[0], it[1], *it[2:]) for i, it in enumerate(items)]

# ======================= 6. AIRLINE OPERATIONS =======================
F = 'flights'
CAUSES = [("Carrier", "CarrierDelay"), ("Late Aircraft", "LateAircraftDelay"), ("Air Traffic System", "NASDelay"),
          ("Weather", "WeatherDelay"), ("Security", "SecurityDelay")]
ops_measures = [
    ("Flights", f"COUNTROWS({F})", "#,0", "Volume"),
    ("Completed Flights", f"SUM({F}[Completed])", "#,0", "Volume"),
    ("Flights per Day", f"DIVIDE([Flights], DISTINCTCOUNT({F}[FlightDate]))", "#,0", "Volume"),
    ("On-Time Flights", f"SUM({F}[OnTime])", "#,0", "Reliability"),
    ("On-Time %", "DIVIDE([On-Time Flights], [Completed Flights])", "0.0%", "Reliability"),
    ("On-Time % Network", "CALCULATE([On-Time %], REMOVEFILTERS(airlines), REMOVEFILTERS(airports))", "0.0%", "Reliability"),
    ("On-Time vs Network (pts)", "IF(NOT ISBLANK([Flights]), ([On-Time %] - [On-Time % Network]) * 100)", "+0.0;-0.0;0.0", "Reliability"),
    ("vs Network Label", 'IF(ISFILTERED(airlines[Airline]), FORMAT([On-Time vs Network (pts)], "+0.0;-0.0;0.0") & " pts", "Pick an airline")', None, "Reliability"),
    ("On-Time % Prior Month", "CALCULATE([On-Time %], DATEADD(dates[Date], -1, MONTH))", "0.0%", "Reliability"),
    ("On-Time MoM (pts)", "VAR PM = [On-Time % Prior Month]\nRETURN IF(NOT ISBLANK(PM), ([On-Time %] - PM) * 100)", "+0.0;-0.0;0.0", "Reliability"),
    ("On-Time % Rolling 7D", "CALCULATE([On-Time %], DATESINPERIOD(dates[Date], MAX(dates[Date]), -7, DAY))", "0.0%", "Reliability"),
    ("Cancellations", f"CALCULATE(SUM({F}[Cancelled]), KEEPFILTERS({F}[CancelReason] <> \"\"))", "#,0", "Disruption"),
    ("Cancellation %", f"DIVIDE(SUM({F}[Cancelled]), [Flights])", "0.00%", "Disruption"),
    ("Diversion %", f"DIVIDE(SUM({F}[Diverted]), [Flights])", "0.00%", "Disruption"),
    ("Avg Arrival Delay (min)", f"CALCULATE(AVERAGE({F}[ArrDelay]), {F}[ArrDel15] = 1)", "0.0", "Delay"),
    ("Avg Taxi-Out (min)", f"AVERAGE({F}[TaxiOut])", "0.0", "Delay"),
    *[(f"{n} Delay (min)", f"SUM({F}[{c}])", "#,0", "Delay causes") for n, c in CAUSES],
    ("Total Cause Minutes", " + ".join(f"[{n} Delay (min)]" for n, _ in CAUSES), "#,0", "Delay causes"),
    ("Late Aircraft Share %", "DIVIDE([Late Aircraft Delay (min)], [Total Cause Minutes])", "0.0%", "Delay causes"),
    ("Carrier Share %", "DIVIDE([Carrier Delay (min)], [Total Cause Minutes])", "0.0%", "Delay causes"),
    ("Weather Share %", "DIVIDE([Weather Delay (min)], [Total Cause Minutes])", "0.0%", "Delay causes"),
    ("Air Traffic Share %", "DIVIDE([Air Traffic System Delay (min)], [Total Cause Minutes])", "0.0%", "Delay causes"),
    ("Delay Minutes per Flight", "DIVIDE([Total Cause Minutes], [Completed Flights])", "0.0", "Delay causes"),
]
model('Airline_Operations', [
    (F, 'flights.csv', [("FlightDate", "dateTime", "yyyy-mm-dd"), ("Reporting_Airline", "string"), ("Origin", "string"), ("Dest", "string"),
                        ("Hour", "int64", "0"), ("DepDelay", "double"), ("ArrDelay", "double"), ("ArrDel15", "int64"), ("OnTime", "int64"),
                        ("Completed", "int64"), ("Cancelled", "int64"), ("CancelReason", "string"), ("Diverted", "int64"),
                        ("CarrierDelay", "double"), ("WeatherDelay", "double"), ("NASDelay", "double"), ("SecurityDelay", "double"),
                        ("LateAircraftDelay", "double"), ("TaxiOut", "double"), ("Distance", "double")],
     ops_measures, {"hidden": ("FlightDate", "Reporting_Airline", "Origin", "OnTime", "Completed", "Cancelled", "Diverted", "ArrDel15"),
                    "calc": [("Departure Hour", 'IF(flights[Hour] = 0, "Before 6am", FORMAT(flights[Hour], "0") & ":00")', "Hour")]}),
    ('airlines', 'airlines.csv', [("Reporting_Airline", "string"), ("Airline", "string")], (), {"hidden": ("Reporting_Airline",)}),
    ('airports', 'airports.csv', [("Airport", "string"), ("City", "string"), ("State", "string")]),
    ('dates', 'dates.csv', [("Date", "dateTime", "mmm d"), ("Month", "string"), ("MonthNum", "int64"), ("Weekday", "string"), ("WeekdayNum", "int64")],
     (), {"date_table": True, "hidden": ("MonthNum", "WeekdayNum")}),
], [(f"{F}.FlightDate", "dates.Date"), (f"{F}.Reporting_Airline", "airlines.Reporting_Airline"), (f"{F}.Origin", "airports.Airport")])

OM = lambda m: f"{F}.[{m}]"
o_p1 = [header("Airline Operations: On-Time Performance", "1.81M US domestic flights · Jul to Sep 2026 · 12 reporting carriers, 355 airports · Source: US DOT Bureau of Transportation Statistics"),
        slicer("slMonth", (900, 14, 170, 56), "dates.Month", "Month"),
        slicer("slAir", (1080, 14, 180, 56), "airlines.Airline", "Airline"),
        *kpis("k", [(OM("Flights"), "Flights"), (OM("On-Time %"), "On-time arrivals"), (OM("vs Network Label"), "vs network (on-time pts)"),
                    (OM("Cancellation %"), "Cancelled"), (OM("Avg Arrival Delay (min)"), "Avg delay when late (min)"), (OM("Avg Taxi-Out (min)"), "Avg taxi-out (min)")]),
        visual("trend", "lineChart", (20, 184, 780, 260), {"Category": ["dates.Date"], "Y": [OM("On-Time %"), OM("On-Time % Rolling 7D")]},
               "Daily on-time rate with 7-day rolling average", sort=("dates.Date", "Ascending")),
        visual("air", "clusteredBarChart", (812, 184, 448, 260), {"Category": ["airlines.Airline"], "Y": [OM("On-Time %")]},
               "On-time rate by airline", sort=(OM("On-Time %"), "Descending")),
        visual("hour", "clusteredColumnChart", (20, 456, 780, 250), {"Category": [f"{F}.Departure Hour"], "Y": [OM("On-Time %")]},
               "On-time rate by scheduled departure hour: delays stack up through the day", sort=(f"{F}.Departure Hour", "Ascending")),
        visual("cause", "donutChart", (812, 456, 448, 250), {"Y": [OM(f"{n} Delay (min)") for n, _ in CAUSES]},
               "Share of delay minutes by cause",
               objects={"labels": [{"properties": {"show": lit(True), "labelStyle": lit("Percent of total")}}],
                        "legend": [{"properties": {"show": lit(True), "position": lit("Bottom")}}]})]
for pj, (n, _) in zip(o_p1[-1]["visual"]["query"]["queryState"]["Y"]["projections"], CAUSES):
    pj["displayName"] = n  # short legend names, e.g. "Weather" instead of "Weather Delay (min)"
o_p1[5]["visual"]["objects"]["labels"] = [{"properties": {"fontSize": lit(18)}}]  # text card: "Pick an airline" fits
o_p1[3]["visual"]["objects"]["labels"] = [{"properties": {"labelDisplayUnits": lit(1000000), "labelPrecision": lit(2)}}]
o_p2 = [header("Where Delays Come From", "Airports, weekdays and cancellations · use the slicers to compare one airline against the network"),
        slicer("slMonth2", (900, 14, 170, 56), "dates.Month", "Month"),
        slicer("slAir2", (1080, 14, 180, 56), "airlines.Airline", "Airline"),
        *kpis("c", [(OM("Late Aircraft Share %"), "Delay from late inbound aircraft"), (OM("Carrier Share %"), "Delay the airline controls"),
                    (OM("Air Traffic Share %"), "Air traffic system"), (OM("Weather Share %"), "Weather"), (OM("Delay Minutes per Flight"), "Delay min per flight")]),
        visual("apt", "tableEx", (20, 184, 780, 522), {"Values": ["airports.Airport", "airports.City", OM("Flights"), OM("On-Time %"), OM("On-Time vs Network (pts)"),
                                                                  OM("Avg Taxi-Out (min)"), OM("Cancellation %")]},
               "Airport scorecard (sorted by volume)", sort=(OM("Flights"), "Descending")),
        visual("wk", "clusteredColumnChart", (812, 184, 448, 260), {"Category": ["dates.Weekday"], "Y": [OM("On-Time %")]},
               "On-time rate by weekday", sort=("dates.Weekday", "Ascending")),
        visual("canc", "clusteredBarChart", (812, 456, 448, 250), {"Category": [f"{F}.CancelReason"], "Y": [OM("Cancellations")]},
               "Cancellations by reason", sort=(OM("Cancellations"), "Descending"))]
report('Airline_Operations', [("p1", "Operations Overview", o_p1), ("p2", "Delay Drivers", o_p2)])
print("built")
