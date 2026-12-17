"""Generate Power BI Project (PBIP) folders: TMDL semantic model + PBIR report."""
import json, os, sys, shutil

ROOT = os.path.abspath(sys.argv[1])
DATA = os.path.join(ROOT, 'data')
SCH = 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition'

THEME = {"name": "Portfolio", "dataColors": ["#1F4E79", "#2E86AB", "#F18F01", "#C73E1D", "#3B8B5A", "#8E6C8A", "#6C757D", "#A4C3D2"],
         "background": "#FFFFFF", "foreground": "#1B1B1B", "tableAccent": "#1F4E79",
         "textClasses": {"title": {"fontFace": "Segoe UI Semibold", "fontSize": 12, "color": "#1B1B1B"},
                         "callout": {"fontFace": "Segoe UI Semibold", "fontSize": 26, "color": "#1F4E79"},
                         "label": {"fontFace": "Segoe UI", "fontSize": 10, "color": "#444444"}}}

PRIMARY, PAGE_BG = "#1F4E79", "#F4F6F9"

def style(colors, primary, bg):
    """Give each report its own palette, title colour and page background."""
    global THEME, PRIMARY, PAGE_BG
    THEME = json.loads(json.dumps(THEME)); THEME["dataColors"] = colors; THEME["tableAccent"] = primary
    THEME["textClasses"]["callout"]["color"] = primary
    PRIMARY, PAGE_BG = primary, bg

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

def table_tmdl(name, csv, cols, measures=(), date_table=False, hidden=()):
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
        "YearMonth": "Month", "country": "Country", "year": "Year", "Description": "Product"}

def visual(name, vtype, pos, roles=None, title=None, sort=None, objects=None, vco=None, units=None, filters=None):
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
    if vtype in ("clusteredBarChart", "clusteredColumnChart", "waterfallChart", "hundredPercentStackedBarChart"):
        v.setdefault("objects", {})["labels"] = [{"properties": {"show": lit(True), "fontSize": lit(8), **({"labelDisplayUnits": lit(units)} if units else {})}}]
    c = {"title": [{"properties": {"show": lit(bool(title)), "fontSize": lit(11), "bold": lit(True), "fontColor": {"solid": {"color": lit("#1B1B1B")}}, **({"text": lit(title)} if title else {})}}],
         "background": [{"properties": {"show": lit(True), "color": {"solid": {"color": lit("#FFFFFF")}}}}],
         "border": [{"properties": {"show": lit(vtype not in ('textbox',)), "color": {"solid": {"color": lit("#E3E6EA")}}, "radius": lit(6)}}]}
    if vco: c.update(vco)
    v["visualContainerObjects"] = c
    x, y, wd, ht = pos
    out = {"$schema": f"{SCH}/visualContainer/1.0.0/schema.json", "name": name,
           "position": {"x": x, "y": y, "z": 0, "width": wd, "height": ht}, "visual": v}
    if filters: out["filterConfig"] = {"filters": filters}
    return out

def cat_filter(name, col, values, exclude=False):
    """Visual-level filter: keep (or drop) a list of values in one column."""
    ent, prop = col.split('.', 1)
    vals = [[{"Literal": {"Value": f"{x}L" if isinstance(x, int) else "'" + x + "'"}}] for x in values]
    cond = {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "a"}}, "Property": prop}}], "Values": vals}}
    if exclude: cond = {"Not": {"Expression": cond}}
    return {"name": name, "field": {"Column": {"Expression": {"SourceRef": {"Entity": ent}}, "Property": prop}}, "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "a", "Entity": ent, "Type": 0}], "Where": [{"Condition": cond}]}, "howCreated": "User"}

def series_colors(col, colors):
    """Fixed colour per series value, so a value keeps its colour whatever is filtered."""
    ent, prop = col.split('.', 1)
    return [{"properties": {"fill": {"solid": {"color": lit(c)}}},
             "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0,
                          "Left": {"Column": {"Expression": {"SourceRef": {"Entity": ent}}, "Property": prop}},
                          "Right": {"Literal": {"Value": "'" + val + "'"}}}}}]}} for val, c in colors]

def gradient(measure, low, high):
    """Colour every data point on a light-to-dark scale of one measure (one hue, so darker = more)."""
    f, _, _ = fld(measure)
    rule = {"FillRule": {"Input": f, "FillRule": {"linearGradient2": {
        "min": {"color": {"Literal": {"Value": f"'{low}'"}}}, "max": {"color": {"Literal": {"Value": f"'{high}'"}}},
        "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'asZero'"}}}}}}}
    return [{"properties": {"fill": {"solid": {"color": {"expr": rule}}}},
             "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]

def one_color(c):
    return {"dataPoint": [{"properties": {"fill": {"solid": {"color": lit(c)}}}}]}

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
                                          "objects": {"background": [{"properties": {"color": {"solid": {"color": lit(PAGE_BG)}}, "transparency": lit(0)}}]}})
        for v in visuals:
            w(os.path.join(pp, 'visuals', v['name'], 'visual.json'), v)
    w(os.path.join(rp, 'definition', 'pages', 'pages.json'), {"$schema": f"{SCH}/pagesMetadata/1.0.0/schema.json", "pageOrder": order, "activePageName": order[0]})

def header(title, sub):
    return textbox("hdr", (20, 6, 870, 70), [(title, 18, True, PRIMARY), (sub, 9, False, "#555555")])

def kpis(prefix, items, y=78):
    n = len(items); gap = 12; wd = (1240 - gap * (n - 1)) / n
    return [card(f"{prefix}{i}", (20 + i * (wd + gap), y, wd, 92), it[0], it[1], *it[2:]) for i, it in enumerate(items)]

# ======================= 1. RETAIL =======================
S = 'retail_sales'
retail_measures = [
    ("Gross Revenue", f"CALCULATE(SUM({S}[Revenue]), {S}[IsReturn] = 0)", '"£"#,0', "Revenue"),
    ("Returns", f"-CALCULATE(SUM({S}[Revenue]), {S}[IsReturn] = 1)", '"£"#,0', "Revenue"),
    ("Net Revenue", "[Gross Revenue] - [Returns]", '"£"#,0', "Revenue"),
    ("Return Rate %", "DIVIDE([Returns], [Gross Revenue])", "0.0%", "Revenue"),
    ("Orders", f"CALCULATE(DISTINCTCOUNT({S}[InvoiceNo]), {S}[IsReturn] = 0)", "#,0", "Volume"),
    ("Units Sold", f"CALCULATE(SUM({S}[Quantity]), {S}[IsReturn] = 0)", "#,0", "Volume"),
    ("Customers", f"CALCULATE(DISTINCTCOUNT({S}[CustomerID]), {S}[IsReturn] = 0, {S}[CustomerID] <> 0)", "#,0", "Customers"),
    ("Avg Order Value", "DIVIDE([Gross Revenue], [Orders])", '"£"#,0.00', "Revenue"),
    ("Revenue PY", "CALCULATE([Gross Revenue], SAMEPERIODLASTYEAR(retail_dates[Date]))", '"£"#,0', "Time Intelligence"),
    ("Revenue YoY %", "VAR PY = [Revenue PY]\nRETURN IF(NOT ISBLANK(PY), DIVIDE([Gross Revenue] - PY, PY))", "+0.0%;-0.0%;0.0%", "Time Intelligence"),
    ("Revenue YTD", "TOTALYTD([Gross Revenue], retail_dates[Date])", '"£"#,0', "Time Intelligence"),
    ("Revenue Rolling 3M", "CALCULATE([Gross Revenue], DATESINPERIOD(retail_dates[Date], MAX(retail_dates[Date]), -3, MONTH))", '"£"#,0', "Time Intelligence"),
    ("Last 12M Growth %",
     f"VAR MaxD = MAX({S}[OrderDate])\n"
     "VAR Cur = CALCULATE([Gross Revenue], DATESINPERIOD(retail_dates[Date], MaxD, -12, MONTH))\n"
     "VAR Prev = CALCULATE([Gross Revenue], DATESINPERIOD(retail_dates[Date], EDATE(MaxD, -12), -12, MONTH))\n"
     "RETURN IF(EDATE(MaxD, -24) >= DATE(2009, 12, 1), DIVIDE(Cur - Prev, Prev))", "+0.0%;-0.0%;0.0%", "Time Intelligence"),
    ("Revenue Share %", f"DIVIDE([Gross Revenue], CALCULATE([Gross Revenue], ALLSELECTED({S}[Country])))", "0.0%", "Revenue"),
    ("Repeat Customer Rate %",
     f"VAR Cust = FILTER(VALUES({S}[CustomerID]), {S}[CustomerID] <> 0)\n"
     "VAR Repeaters = COUNTROWS(FILTER(Cust, [Orders] > 1))\n"
     "RETURN DIVIDE(Repeaters, COUNTROWS(FILTER(Cust, [Orders] > 0)))", "0.0%", "Customers"),
    ("Revenue per Customer", f"DIVIDE(CALCULATE([Gross Revenue], {S}[CustomerID] <> 0), [Customers])", '"£"#,0', "Customers"),
    ("New Customers",
     "VAR MinD = MIN(retail_dates[Date]) VAR MaxD = MAX(retail_dates[Date])\n"
     "RETURN CALCULATE(COUNTROWS(retail_customers), FILTER(ALL(retail_customers[FirstOrder]), retail_customers[FirstOrder] >= MinD && retail_customers[FirstOrder] <= MaxD), ALL(retail_dates))",
     "#,0", "Customers"),
]
model('Retail_Sales_Performance', [
    (S, 'retail_sales.csv', [("InvoiceNo", "string"), ("OrderDate", "dateTime", "yyyy-mm-dd"), ("StockCode", "string"), ("CustomerID", "int64"),
                             ("Country", "string"), ("Quantity", "int64"), ("UnitPrice", "double", '"£"#,0.00'), ("Revenue", "double", '"£"#,0.00'), ("IsReturn", "int64")],
     retail_measures, {"hidden": ("StockCode", "OrderDate", "CustomerID", "IsReturn")}),
    ('retail_products', 'retail_products.csv', [("StockCode", "string"), ("Description", "string"), ("ListPrice", "double", '"£"#,0.00')]),
    ('retail_customers', 'retail_customers.csv', [("CustomerID", "int64"), ("Country", "string"), ("FirstOrder", "dateTime", "yyyy-mm-dd"), ("CohortMonth", "dateTime", "mmm yyyy")]),
    ('retail_dates', 'retail_dates.csv', [("Date", "dateTime", "yyyy-mm-dd"), ("Year", "int64", "0"), ("Quarter", "string"), ("MonthNum", "int64"), ("Month", "string"), ("YearMonth", "string")],
     (), {"date_table": True, "hidden": ("MonthNum",)}),
], [(f"{S}.OrderDate", "retail_dates.Date"), (f"{S}.StockCode", "retail_products.StockCode"), (f"{S}.CustomerID", "retail_customers.CustomerID")])

style(["#A63D4B", "#D99A2B", "#2E9468", "#7A5FC7", "#6C757D", "#E8B4A0"], "#A63D4B", "#FAF6F2")
M = lambda m: f"{S}.[{m}]"
# Dec 2011 holds only 9 trading days, so monthly charts stop at Nov 2011 rather than show a false drop
FULL_MONTHS = [cat_filter("fullMonths", "retail_dates.YearMonth", ["2011-12"], exclude=True)]
r_p1 = [header("Retail Sales Performance", "UK online gift retailer · 1.02M real transactions · Dec 2009 to Dec 2011 · Monthly charts stop at Nov 2011, as Dec 2011 has only 9 days · Source: UCI Online Retail II"),
        slicer("slYear", (900, 14, 170, 56), "retail_dates.Year", "Year"),
        slicer("slCountry", (1080, 14, 180, 56), f"{S}.Country", "Country"),
        *kpis("k", [(M("Gross Revenue"), "Gross Revenue"), (M("Last 12M Growth %"), "Last-12-Month Growth"), (M("Orders"), "Orders"),
                    (M("Customers"), "Customers"), (M("Avg Order Value"), "Avg Order Value"), (M("Return Rate %"), "Return Rate")]),
        visual("trend", "lineChart", (20, 184, 780, 260), {"Category": ["retail_dates.YearMonth"], "Y": [M("Gross Revenue"), M("Revenue PY")]},
               "Monthly revenue vs prior year: Q4 peaks every year", sort=("retail_dates.YearMonth", "Ascending"), filters=FULL_MONTHS),
        visual("country", "clusteredBarChart", (812, 184, 448, 260), {"Category": [f"{S}.Country"], "Y": [M("Gross Revenue")]},
               "Revenue by country", sort=(M("Gross Revenue"), "Descending"), units=1000),
        visual("products", "tableEx", (20, 456, 620, 250), {"Values": ["retail_products.Description", M("Gross Revenue"), M("Units Sold"), M("Orders")]},
               "Top products by revenue", sort=(M("Gross Revenue"), "Descending")),
        visual("bridge", "waterfallChart", (652, 456, 608, 250), {"Category": ["retail_dates.Year"], "Breakdown": [f"{S}.Country"], "Y": [M("Gross Revenue")]},
               "2010 to 2011: which countries moved revenue (2011 data ends 9 Dec)", sort=("retail_dates.Year", "Ascending"), units=1000,
               filters=[cat_filter("years1011", "retail_dates.Year", [2010, 2011])],
               objects={"sentimentColors": [{"properties": {"increaseFill": {"solid": {"color": lit("#2E9468")}}, "decreaseFill": {"solid": {"color": lit("#A63D4B")}},
                                                             "totalFill": {"solid": {"color": lit("#8A8F98")}}}}]})]
r_p2 = [header("Customer Insights", "Who buys, how often, and how much they are worth · registered customers only · monthly charts stop at Nov 2011 (Dec 2011 has only 9 days)"),
        slicer("slYear2", (900, 14, 170, 56), "retail_dates.Year", "Year"),
        slicer("slCountry2", (1080, 14, 180, 56), f"{S}.Country", "Country"),
        *kpis("c", [(M("Customers"), "Active Customers"), (M("New Customers"), "New Customers"), (M("Repeat Customer Rate %"), "Repeat Rate"),
                    (M("Revenue per Customer"), "Revenue / Customer"), (M("Net Revenue"), "Net Revenue")]),
        visual("ribbon", "ribbonChart", (652, 456, 608, 250), {"Category": ["retail_dates.YearMonth"], "Series": [f"{S}.Country"], "Y": [M("Gross Revenue")]},
               "Top 5 markets outside the UK: monthly revenue and rank", sort=("retail_dates.YearMonth", "Ascending"),
               filters=[cat_filter("top5", f"{S}.Country", ["EIRE", "Netherlands", "Germany", "France", "Australia"])] + FULL_MONTHS,
               objects={"legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]}),
        visual("newc", "clusteredColumnChart", (20, 184, 620, 260), {"Category": ["retail_dates.YearMonth"], "Y": [M("Customers")]},
               "Active customers per month", sort=("retail_dates.YearMonth", "Ascending"), filters=FULL_MONTHS),
        visual("roll", "lineChart", (652, 184, 608, 260), {"Category": ["retail_dates.YearMonth"], "Y": [M("Revenue Rolling 3M"), M("Revenue YTD")]},
               "Rolling 3-month and year-to-date revenue", sort=("retail_dates.YearMonth", "Ascending"), filters=FULL_MONTHS),
        visual("matrix", "pivotTable", (20, 456, 620, 250), {"Rows": [f"{S}.Country"], "Columns": ["retail_dates.Year"], "Values": [M("Gross Revenue")]},
               "Revenue by country and year", sort=(M("Gross Revenue"), "Descending"),
               objects={k: [{"properties": {"fontSize": lit(10)}}] for k in ("values", "columnHeaders", "rowHeaders", "total")})]
report('Retail_Sales_Performance', [("p1", "Executive Overview", r_p1), ("p2", "Customer Insights", r_p2)])

# ======================= 2. HOSPITALS =======================
H = 'cms_hospitals'
h_measures = [
    ("Hospitals", f"COUNTROWS({H})", "#,0"),
    ("Rated Hospitals", f"COUNT({H}[StarRating])", "#,0"),
    ("% Rated", "DIVIDE([Rated Hospitals], [Hospitals])", "0.0%"),
    ("Avg Star Rating", f"AVERAGE({H}[StarRating])", "0.00"),
    ("% 4-5 Star", f"DIVIDE(CALCULATE([Rated Hospitals], {H}[StarRating] >= 4), [Rated Hospitals])", "0.0%"),
    ("% 1-2 Star", f"DIVIDE(CALCULATE([Rated Hospitals], {H}[StarRating] <= 2), [Rated Hospitals])", "0.0%"),
    ("Rating vs National", f"[Avg Star Rating] - CALCULATE([Avg Star Rating], REMOVEFILTERS({H}))", "+0.00;-0.00;0.00"),
    ("Hospitals Worse on Mortality", f"CALCULATE([Hospitals], {H}[MortWorse] > 0)", "#,0"),
    ("Hospitals Worse on Readmission", f"CALCULATE([Hospitals], {H}[ReadmWorse] > 0)", "#,0"),
    ("% Worse on Readmission", f"DIVIDE([Hospitals Worse on Readmission], CALCULATE([Hospitals], NOT ISBLANK({H}[ReadmWorse])))", "0.0%"),
]
model('US_Hospital_Quality', [
    (H, 'cms_hospitals.csv', [("FacilityID", "string"), ("FacilityName", "string"), ("City", "string"), ("State", "string"), ("County", "string"),
                              ("HospitalType", "string"), ("Ownership", "string"), ("EmergencyServices", "string"), ("BirthingFriendly", "string"),
                              ("StarRating", "int64"), ("MortBetter", "int64"), ("MortWorse", "int64"), ("SafetyBetter", "int64"), ("SafetyWorse", "int64"),
                              ("ReadmBetter", "int64"), ("ReadmWorse", "int64"), ("OwnershipGroup", "string"), ("StarLabel", "string")], h_measures)], [])
style(["#5B4FC4", "#D9577A", "#D98A3D", "#00A08A", "#6C757D", "#B9B3EE"], "#5B4FC4", "#F6F5FB")
HM = lambda m: f"{H}.[{m}]"
STARS = [("1 Star", "#C23B5A"), ("2 Star", "#E79AAB"), ("3 Star", "#CFCBE0"), ("4 Star", "#9A90DE"), ("5 Star", "#4A3FB0")]
h_p1 = [header("US Hospital Quality Scorecard", "5,435 Medicare-certified hospitals · CMS Overall Star Ratings (1-5) · Source: CMS Provider Data Catalog, Hospital General Information"),
        slicer("slType", (900, 14, 170, 56), f"{H}.HospitalType", "Hospital type"),
        slicer("slOwn", (1080, 14, 180, 56), f"{H}.OwnershipGroup", "Ownership"),
        *kpis("k", [(HM("Hospitals"), "Hospitals"), (HM("% Rated"), "% With a Star Rating"), (HM("Avg Star Rating"), "Avg Star Rating"),
                    (HM("% 4-5 Star"), "% Rated 4-5 Stars"), (HM("% Worse on Readmission"), "% Worse on 1+ Readmission Measures")]),
        visual("dist", "clusteredColumnChart", (20, 184, 400, 260), {"Category": [f"{H}.StarLabel"], "Y": [HM("Hospitals")]},
               "Hospitals by star rating", sort=(f"{H}.StarLabel", "Ascending"),
               objects={"dataPoint": series_colors(f"{H}.StarLabel", STARS + [("Not rated", "#B8BCC6")])}),
        visual("own", "hundredPercentStackedBarChart", (432, 184, 420, 260), {"Category": [f"{H}.OwnershipGroup"], "Series": [f"{H}.StarLabel"], "Y": [HM("Hospitals")]},
               "Star mix by ownership (rated hospitals)", sort=(HM("Hospitals"), "Descending"),
               filters=[cat_filter("ratedOnly", f"{H}.StarLabel", ["Not rated"], exclude=True)],
               objects={"dataPoint": series_colors(f"{H}.StarLabel", STARS), "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]}),
        visual("state", "scatterChart", (864, 184, 396, 260), {"Category": [f"{H}.State"], "X": [HM("% Worse on Readmission")], "Y": [HM("Avg Star Rating")], "Size": [HM("Hospitals")]},
               "States: readmission problems vs star rating",
               objects={"categoryLabels": [{"properties": {"show": lit(True), "fontSize": lit(7)}}], **one_color("#5B4FC4")}),
        visual("list", "tableEx", (20, 456, 1240, 250), {"Values": [f"{H}.FacilityName", f"{H}.City", f"{H}.State", f"{H}.HospitalType", f"{H}.OwnershipGroup", HM("Avg Star Rating"), HM("Rating vs National")]},
               "Hospital lookup: rating vs national average", sort=(HM("Avg Star Rating"), "Descending"))]
report('US_Hospital_Quality', [("p1", "Quality Scorecard", h_p1)])

# ======================= 3. EMISSIONS =======================
E = 'owid_co2'
e_measures = [
    ("Total CO2 (Mt)", f"SUM({E}[co2])", "#,0"),
    ("Latest Year", f"CALCULATE(MAX({E}[year]), {E}[co2] > 0)", "0"),
    ("CO2 Latest Year (Mt)", f"VAR Y = MAX({E}[year]) RETURN CALCULATE([Total CO2 (Mt)], {E}[year] = Y)", "#,0"),
    ("CO2 1990 (Mt)", f"CALCULATE([Total CO2 (Mt)], {E}[year] = 1990)", "#,0"),
    ("Change since 1990 %", "DIVIDE([CO2 Latest Year (Mt)] - [CO2 1990 (Mt)], [CO2 1990 (Mt)])", "+0%;-0%;0%"),
    ("CO2 per Capita (t)", f"VAR Y = MAX({E}[year]) RETURN CALCULATE(DIVIDE(SUM({E}[co2]) * 1000000, SUM({E}[population])), {E}[year] = Y, NOT ISBLANK({E}[co2]))", "0.0"),
    ("Share of Global CO2 %", f"DIVIDE([CO2 Latest Year (Mt)], CALCULATE([CO2 Latest Year (Mt)], REMOVEFILTERS({E}[country])))", "0.0%"),
    ("Top 5 Emitters Share %", f"VAR T = TOPN(5, VALUES({E}[country]), [CO2 Latest Year (Mt)])\nRETURN DIVIDE(CALCULATE([CO2 Latest Year (Mt)], T), [CO2 Latest Year (Mt)])", "0.0%"),
    ("Coal CO2 (Mt)", f"SUM({E}[coal_co2])", "#,0"),
    ("Oil CO2 (Mt)", f"SUM({E}[oil_co2])", "#,0"),
    ("Gas CO2 (Mt)", f"SUM({E}[gas_co2])", "#,0"),
    ("Coal Share %", f"VAR Y = MAX({E}[year]) RETURN CALCULATE(DIVIDE(SUM({E}[coal_co2]), SUM({E}[co2])), {E}[year] = Y)", "0.0%"),
]
model('Global_CO2_Emissions', [
    (E, 'owid_co2_countries.csv', [("country", "string"), ("iso_code", "string"), ("year", "int64", "0"), ("population", "double", "#,0"), ("gdp", "double", "#,0"),
                                   ("co2", "double", "#,0.0"), ("co2_per_capita", "double", "0.00"), ("coal_co2", "double"), ("oil_co2", "double"), ("gas_co2", "double"),
                                   ("cement_co2", "double"), ("flaring_co2", "double"), ("primary_energy_consumption", "double"), ("share_global_co2", "double")], e_measures)], [])
style(["#5B62A8", "#A8642F", "#D4A13C", "#4E9A4A", "#6C757D", "#C9B79C"], "#4A4F7A", "#F5F4EF")
EM = lambda m: f"{E}.[{m}]"
e_p1 = [header("Global CO₂ Emissions 1990-2025", "Fossil-fuel & industry CO₂ for 223 countries · Source: Our World in Data / Global Carbon Project (latest year preliminary)"),
        slicer("slCountry", (1080, 14, 180, 56), f"{E}.country", "Country"),
        *kpis("k", [(EM("CO2 Latest Year (Mt)"), "CO₂ Latest Year (Mt)", 1), (EM("Change since 1990 %"), "Change since 1990"),
                    (EM("CO2 per Capita (t)"), "Tonnes CO₂ per Person"), (EM("Top 5 Emitters Share %"), "Top 5 Countries' Share"), (EM("Coal Share %"), "Share from Coal")]),
        visual("trend", "stackedAreaChart", (20, 184, 620, 260), {"Category": [f"{E}.year"], "Y": [EM("Coal CO2 (Mt)"), EM("Oil CO2 (Mt)"), EM("Gas CO2 (Mt)")]},
               "CO₂ by fuel source (Mt)", sort=(f"{E}.year", "Ascending")),
        visual("top", "clusteredBarChart", (652, 184, 608, 522), {"Category": [f"{E}.country"], "Y": [EM("CO2 Latest Year (Mt)")]},
               "Largest emitters, latest year (Mt)", sort=(EM("CO2 Latest Year (Mt)"), "Descending"), units=1, objects=one_color("#A8642F")),
        visual("pc", "tableEx", (20, 456, 620, 250), {"Values": [f"{E}.country", EM("CO2 Latest Year (Mt)"), EM("Change since 1990 %"), EM("CO2 per Capita (t)"), EM("Share of Global CO2 %")]},
               "Country comparison", sort=(EM("CO2 Latest Year (Mt)"), "Descending"),
               objects={k: [{"properties": {"fontSize": lit(9)}}] for k in ("values", "columnHeaders", "total")})]
report('Global_CO2_Emissions', [("p1", "Emissions Overview", e_p1)])
print("built")
