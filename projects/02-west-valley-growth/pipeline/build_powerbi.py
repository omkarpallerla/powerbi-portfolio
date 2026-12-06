"""Generates the Power BI project (PBIP): TMDL semantic model + PBIR report over the gold layer.

Re-running overwrites the powerbi folder, so do not re-run after editing in Power BI Desktop.
"""
import json
import uuid
from pathlib import Path

import duckdb

BASE = Path(__file__).resolve().parents[1]
GOLD = BASE / "lake" / "gold"
PBI = BASE / "powerbi"
NAME = "WestValleyGrowth"
MODEL, REPORT = PBI / f"{NAME}.SemanticModel", PBI / f"{NAME}.Report"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"


def put(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content, indent=2), encoding="utf-8")


def tag(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "wv/" + key))


# ================================================================ model
TABLES = ["DimDate", "DimCity", "DimHousingType", "FactPermitAnnual", "FactPermitMonthly",
          "FactPopulation", "FactWeather", "DataQuality", "IngestLog"]
HIDDEN = {"CityKey", "TypeKey", "MonthNo", "FIPS", "IsExtremeHeat"}
NUM, ONE, TWO, PCT, USD = "#,0", "#,0.0", "#,0.00", "0.0%;-0.0%;0.0%", "\\$#,0"


def latest(table, measure):
    """Value of a measure in the newest period of a fact, whatever the date filter."""
    return (f"VAR p = CALCULATE ( MAX ( {table}[Period] ), REMOVEFILTERS ( DimDate ) ) "
            f"RETURN CALCULATE ( {measure}, REMOVEFILTERS ( DimDate ), DimDate[Date] = p )")


def ytd(offset):
    return ("VAR lastM = CALCULATE ( MAX ( FactPermitMonthly[Period] ), REMOVEFILTERS ( DimDate ) ) "
            f"VAR y = YEAR ( lastM ) - {offset} "
            "RETURN CALCULATE ( [Monthly Units], REMOVEFILTERS ( DimDate ), "
            "DimDate[Date] >= DATE ( y, 1, 1 ), DimDate[Date] <= DATE ( y, MONTH ( lastM ), 1 ) )")


UNITS_1K = ("VAR yrs = FILTER ( VALUES ( DimDate[Year] ), NOT ISBLANK ( CALCULATE ( SUM ( FactPopulation[Estimate] ) ) ) "
            "&& NOT ISBLANK ( [Annual Units] ) ) "
            "RETURN DIVIDE ( SUMX ( yrs, [Annual Units] ), SUMX ( yrs, CALCULATE ( SUM ( FactPopulation[Estimate] ) ) ) ) * 1000")

MEASURES = {
    "FactPermitAnnual": [
        ("Annual Units", "SUM ( FactPermitAnnual[Units] )", NUM),
        ("Annual Units YoY %", "VAR prev = CALCULATE ( [Annual Units], DATEADD ( DimDate[Date], -1, YEAR ) ) RETURN IF ( HASONEVALUE ( DimDate[Year] ) && NOT ISBLANK ( [Annual Units] ), DIVIDE ( [Annual Units] - prev, prev ) )", PCT),
        ("Permit Value", "SUM ( FactPermitAnnual[Value] )", USD),
        ("Value per Unit", "DIVIDE ( [Permit Value], [Annual Units] )", USD),
        ("Multifamily Share %", 'DIVIDE ( CALCULATE ( [Annual Units], DimHousingType[HousingGroup] = "Multifamily" ) + 0, [Annual Units] )', PCT),
        ("Units per 1,000 Residents", UNITS_1K, ONE),
        ("Latest Year Units", latest("FactPermitAnnual", "[Annual Units]"), NUM),
        ("Latest Units per 1,000", latest("FactPermitAnnual", "[Units per 1,000 Residents]"), ONE),
    ],
    "FactPermitMonthly": [
        ("Monthly Units", "SUM ( FactPermitMonthly[Units] )", NUM),
        ("YTD Units", ytd(0), NUM),
        ("Prior YTD Units", ytd(1), NUM),
        ("YTD Change %", "DIVIDE ( [YTD Units] - [Prior YTD Units], [Prior YTD Units] )", PCT),
    ],
    "FactPopulation": [
        ("Population", "VAR p = MAX ( FactPopulation[Period] ) RETURN CALCULATE ( SUM ( FactPopulation[Estimate] ), FactPopulation[Period] = p )", NUM),
        ("Population Growth %", "VAR a = MIN ( FactPopulation[Period] ) VAR first = CALCULATE ( SUM ( FactPopulation[Estimate] ), FactPopulation[Period] = a ) RETURN DIVIDE ( [Population] - first, first )", PCT),
    ],
    "FactWeather": [
        ("Avg High F", "AVERAGE ( FactWeather[MaxF] )", ONE),
        ("Normal High F", "AVERAGE ( FactWeather[NormalMaxF] )", ONE),
        ("Avg Departure F", "AVERAGE ( FactWeather[DepartureF] )", "+0.0;-0.0;0.0"),
        ("Extreme Heat Days", "SUM ( FactWeather[IsExtremeHeat] ) + 0", NUM),
        ("Unusually Hot Days", 'CALCULATE ( COUNTROWS ( FactWeather ), FactWeather[DayType] = "Unusually hot" ) + 0', NUM),
        ("Rain Inches", "SUM ( FactWeather[RainIn] )", TWO),
    ],
    "DataQuality": [
        ("Checks Run", "COUNTROWS ( DataQuality )", NUM),
        ("Checks Passed", 'CALCULATE ( COUNTROWS ( DataQuality ), DataQuality[Status] = "Pass" ) + 0', NUM),
        ("Checks to Review", 'CALCULATE ( COUNTROWS ( DataQuality ), DataQuality[Status] = "Review" ) + 0', NUM),
        ("Checks Failed", 'CALCULATE ( COUNTROWS ( DataQuality ), DataQuality[Status] = "Fail" ) + 0', NUM),
    ],
    "IngestLog": [
        ("Files Ingested", "SUM ( IngestLog[Files] )", NUM),
        ("MB Ingested", "DIVIDE ( SUM ( IngestLog[Bytes] ), 1000000 )", ONE),
    ],
}


def schema_of(table):
    path = (GOLD / f"{table}.parquet").as_posix()
    out = {}
    for name, kind, *_ in duckdb.execute(f"DESCRIBE SELECT * FROM '{path}'").fetchall():
        if kind == "DATE":
            out[name] = ("dateTime", "type date")
        elif kind in ("INTEGER", "BIGINT", "HUGEINT"):
            out[name] = ("int64", "Int64.Type")
        elif kind == "DOUBLE":
            out[name] = ("double", "type number")
        else:
            out[name] = ("string", "type text")
    return out


def table_tmdl(table):
    cols = schema_of(table)
    clash = {c.lower() for c in cols} & {m[0].lower() for m in MEASURES.get(table, [])}
    assert not clash, f"measure and column share a name in {table}: {clash}"
    out = [f"table {table}", f"\tlineageTag: {tag(table)}"]
    if table == "DimDate":
        out.append("\tdataCategory: Time")
    out.append("")
    for name, dax, fmt in MEASURES.get(table, []):
        out += [f"\tmeasure '{name}' = {dax}", f"\t\tformatString: {fmt}", f"\t\tlineageTag: {tag(name)}", ""]
    for col, (kind, _m) in cols.items():
        out += [f"\tcolumn {col}", f"\t\tdataType: {kind}"]
        if col in HIDDEN:
            out.append("\t\tisHidden")
        if table == "DimDate" and col == "Date":
            out.append("\t\tisKey")
        if kind == "dateTime":
            out.append("\t\tformatString: " + ("mmm yy" if col == "MonthStart" else "yyyy-mm-dd"))
        if kind == "int64" and col == "Year":
            out.append("\t\tformatString: 0")
        if col == "Month":
            out.append("\t\tsortByColumn: MonthNo")
        out += [f"\t\tlineageTag: {tag(table + col)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {col}", ""]
    types = ", ".join(f'{{"{c}", {m}}}' for c, (_k, m) in cols.items())
    out += [f"\tpartition {table} = m", "\t\tmode: import", "\t\tsource =", "\t\t\t\tlet",
            f'\t\t\t\t    Source = Parquet.Document(File.Contents(DataFolder & "\\{table}.parquet")),',
            f"\t\t\t\t    Typed = Table.TransformColumnTypes(Source, {{{types}}})",
            "\t\t\t\tin", "\t\t\t\t    Typed", ""]
    return "\n".join(out)


def build_model():
    put(MODEL / "definition.pbism", {"$schema": SCHEMA + "item/semanticModel/definitionProperties/1.0.0/schema.json",
                                     "version": "4.2", "settings": {}})
    d = MODEL / "definition"
    put(d / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n")
    refs = "\n".join(f"ref table {t}" for t in TABLES)
    put(d / "model.tmdl", "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
                          "\tsourceQueryCulture: en-US\n\n\tannotation __PBI_TimeIntelligenceEnabled = 0\n\n"
                          f"{refs}\n\nref role 'Goodyear Viewer'\n")
    put(d / "expressions.tmdl", f'expression DataFolder = "{GOLD}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
                                f"\tlineageTag: {tag('DataFolder')}\n")
    for t in TABLES:
        put(d / "tables" / f"{t}.tmdl", table_tmdl(t))
    links = [(f, "Period", "DimDate.Date") for f in ("FactPermitAnnual", "FactPermitMonthly", "FactPopulation")]
    links += [("FactWeather", "Date", "DimDate.Date")]
    links += [(f, "CityKey", "DimCity.CityKey") for f in ("FactPermitAnnual", "FactPermitMonthly", "FactPopulation")]
    links += [(f, "TypeKey", "DimHousingType.TypeKey") for f in ("FactPermitAnnual", "FactPermitMonthly")]
    put(d / "relationships.tmdl", "\n".join(
        f"relationship {tag(f + c)}\n\tfromColumn: {f}.{c}\n\ttoColumn: {t}\n" for f, c, t in links))
    put(d / "roles" / "Goodyear Viewer.tmdl",
        "role 'Goodyear Viewer'\n\tmodelPermission: read\n\n\ttablePermission DimCity = [City] = \"Goodyear\"\n")


# ================================================================ report
NAVY, TEAL, ORANGE = "#14365C", "#0F8B8D", "#E07A1F"
MEASURE_NAMES = {(t, m[0]) for t, ms in MEASURES.items() for m in ms}


def lit(v):
    if isinstance(v, bool):
        s = "true" if v else "false"
    elif isinstance(v, (int, float)):
        s = f"{v}D"
    else:
        s = "'" + v.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def color(c):
    return {"solid": {"color": lit(c)}}


def field(ref):
    table, name = ref.split(".", 1)
    kind = "Measure" if (table, name) in MEASURE_NAMES else "Column"
    return {"field": {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
            "queryRef": ref, "nativeQueryRef": name}


def only(ref, values):
    """Categorical filter. Strings are quoted; integers use the L suffix."""
    table, col = ref.split(".", 1)
    literals = [[{"Literal": {"Value": f"'{v}'" if isinstance(v, str) else f"{v}L"}}] for v in values]
    return {"name": tag(ref + str(values))[:20].replace("-", ""), "field": field(ref)["field"], "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}],
                       "Where": [{"Condition": {"In": {
                           "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": col}}],
                           "Values": literals}}}]}}


def visual(kind, pos, roles=None, title=None, objects=None, sort=None, filters=()):
    v = {"visualType": kind, "drillFilterOtherVisuals": True}
    if roles:
        v["query"] = {"queryState": {r: {"projections": [field(f) for f in fs]} for r, fs in roles.items()}}
        if sort:
            v["query"]["sortDefinition"] = {"sort": [{"field": field(sort[0])["field"], "direction": sort[1]}]}
    if objects:
        v["objects"] = objects
    if title:
        v["visualContainerObjects"] = {"title": [{"properties": {
            "show": lit(True), "text": lit(title), "fontSize": lit(11), "fontColor": color(NAVY)}}]}
    return {"pos": pos, "visual": v, "filters": list(filters)}


def text(pos, lines):
    paras = [{"textRuns": [{"value": s, "textStyle": {"fontSize": size, "color": c,
              **({"fontWeight": "bold"} if bold else {})}}]} for s, size, c, bold in lines]
    return visual("textbox", pos, objects={"general": [{"properties": {"paragraphs": paras}}]})


def header(title, question, source, width=1060):
    return [text((16, 4, width, 76), [(title, "18pt", NAVY, True), (f"{question}  |  Source: {source}", "9pt", "#52606D", False)])]


def slicer(x, ref, label):
    return visual("slicer", (x, 8, 180, 66), {"Values": [ref]}, label,
                  {"data": [{"properties": {"mode": lit("Dropdown")}}], "header": [{"properties": {"show": lit(False)}}]})


def cards(items, filters=(), y=84):
    w = (1248 - 12 * (len(items) - 1)) // len(items)
    out = []
    for i, (ref, title) in enumerate(items):
        labels = {"fontSize": lit(24), "color": color(NAVY)}
        if "Value" not in ref:
            labels["labelDisplayUnits"] = lit(1)
        out.append(visual("card", (16 + i * (w + 12), y, w, 108), {"Values": [ref]}, title,
                          {"categoryLabels": [{"properties": {"show": lit(False)}}], "labels": [{"properties": labels}]},
                          filters=filters))
    return out


def chart(kind, pos, title, category, measures, series=None, sort=None, filters=(), labels=False):
    roles = {"Category": [category], "Y": measures}
    if series:
        roles["Series"] = [series]
    objects = {"labels": [{"properties": {"show": lit(True)}}]} if labels else None
    return visual(kind, pos, roles, title, objects, sort or (category, "Ascending"), filters)


def bar(pos, title, category, measure, filters=()):
    return chart("clusteredBarChart", pos, title, category, [measure], sort=(measure, "Descending"),
                 filters=filters, labels=True)


def grid(pos, title, refs, sort=None, filters=()):
    return visual("tableEx", pos, {"Values": refs}, title, sort=sort, filters=filters)


GY = [only("DimCity.City", ["Goodyear"])]
PERMITS = "US Census Building Permits Survey"
BOTH = "US Census Bureau (permits, population estimates)"

PAGES = [
    ("overview", "Goodyear Overview", GY,
     header("Goodyear Growth Overview", "How fast is the city growing and building?", BOTH, 1248)
     + cards([("FactPopulation.Population", "Population (2025 estimate)"),
              ("FactPopulation.Population Growth %", "Population growth, 2020-2025"),
              ("FactPermitAnnual.Latest Year Units", "Housing units permitted, 2025"),
              ("FactPermitAnnual.Latest Units per 1,000", "Units per 1,000 residents, 2025"),
              ("FactPermitMonthly.YTD Change %", "2026 Jan-Oct vs 2025")])
     + [chart("columnChart", (16, 204, 744, 270), "Housing units permitted by year and type", "DimDate.Year",
              ["FactPermitAnnual.Annual Units"], "DimHousingType.HousingType",
              filters=[only("DimDate.Year", list(range(2019, 2026)))]),
        chart("clusteredColumnChart", (772, 204, 492, 270), "Population estimate", "DimDate.Year",
              ["FactPopulation.Population"], filters=[only("DimDate.Year", list(range(2020, 2026)))], labels=True),
        grid((16, 486, 1248, 220), "Year by year",
             ["DimDate.Year", "FactPopulation.Population", "FactPermitAnnual.Annual Units",
              "FactPermitAnnual.Annual Units YoY %", "FactPermitAnnual.Units per 1,000 Residents",
              "FactPermitAnnual.Multifamily Share %", "FactPermitAnnual.Permit Value"],
             sort=("DimDate.Year", "Descending"), filters=[only("DimDate.Year", list(range(2019, 2026)))])]),
    ("compare", "West Valley Comparison", [],
     header("How Goodyear Compares", "Who is growing fastest relative to size?", BOTH, 1248)
     + [bar((16, 88, 618, 280), "Units permitted per 1,000 residents, 2025", "DimCity.City", "FactPermitAnnual.Latest Units per 1,000"),
        bar((646, 88, 618, 280), "Population growth, 2020-2025", "DimCity.City", "FactPopulation.Population Growth %"),
        chart("lineChart", (16, 380, 618, 326), "Units per 1,000 residents by year", "DimDate.Year",
              ["FactPermitAnnual.Units per 1,000 Residents"], "DimCity.City",
              filters=[only("DimDate.Year", list(range(2020, 2026)))]),
        grid((646, 380, 618, 326), "City scorecard, 2025",
             ["DimCity.City", "FactPopulation.Population", "FactPermitAnnual.Annual Units",
              "FactPermitAnnual.Units per 1,000 Residents", "FactPermitAnnual.Multifamily Share %"],
             sort=("FactPermitAnnual.Units per 1,000 Residents", "Descending"), filters=[only("DimDate.Year", [2025])])]),
    ("housing", "Housing Mix", [],
     header("Housing Mix and Construction Value", "What is being built, and where?", PERMITS)
     + [slicer(1084, "DimCity.City", "City"),
        chart("hundredPercentStackedColumnChart", (16, 88, 618, 300), "Share of permitted units by type", "DimDate.Year",
              ["FactPermitAnnual.Annual Units"], "DimHousingType.HousingType",
              filters=[only("DimDate.Year", list(range(2019, 2026)))]),
        chart("lineChart", (646, 88, 618, 300), "Permit value per unit", "DimDate.Year",
              ["FactPermitAnnual.Value per Unit"], "DimHousingType.HousingGroup",
              filters=[only("DimDate.Year", list(range(2019, 2026)))]),
        bar((16, 400, 618, 306), "Multifamily share of units, 2019-2025", "DimCity.City", "FactPermitAnnual.Multifamily Share %"),
        grid((646, 400, 618, 306), "Units and value by type, 2019-2025",
             ["DimHousingType.HousingType", "FactPermitAnnual.Annual Units", "FactPermitAnnual.Permit Value",
              "FactPermitAnnual.Value per Unit"], filters=[only("DimDate.Year", list(range(2019, 2026)))])]),
    ("pace", "2026 Pace", [],
     header("This Year Against Last Year", "Is 2026 ahead or behind, through October?", PERMITS + ", monthly files", 1248)
     + cards([("FactPermitMonthly.YTD Units", "Goodyear units, Jan-Oct 2026"),
              ("FactPermitMonthly.Prior YTD Units", "Goodyear units, Jan-Oct 2025"),
              ("FactPermitMonthly.YTD Change %", "Goodyear change")], filters=GY)
     + [chart("lineChart", (16, 204, 1248, 260), "Goodyear units permitted by month", "DimDate.Month",
              ["FactPermitMonthly.Monthly Units"], "DimDate.Year",
              filters=GY + [only("DimDate.Year", [2025, 2026])]),
        bar((16, 476, 618, 230), "Year-to-date change by city", "DimCity.City", "FactPermitMonthly.YTD Change %"),
        grid((646, 476, 618, 230), "Year-to-date units by city",
             ["DimCity.City", "FactPermitMonthly.Prior YTD Units", "FactPermitMonthly.YTD Units",
              "FactPermitMonthly.YTD Change %"], sort=("FactPermitMonthly.YTD Change %", "Descending"))]),
    ("climate", "Heat Watch", [],
     header("Heat and Rainfall Anomalies", "Which days broke from the 1991-2020 normal?", "NOAA, Phoenix Sky Harbor station (not in Goodyear)")
     + [slicer(1084, "DimDate.Year", "Year")]
     + cards([("FactWeather.Avg Departure F", "Avg high vs normal (F)"), ("FactWeather.Extreme Heat Days", "Days at 110F or hotter"),
              ("FactWeather.Unusually Hot Days", "Unusually hot days"), ("FactWeather.Rain Inches", "Rain (inches)")])
     + [chart("lineChart", (16, 204, 744, 250), "Monthly average high against normal", "DimDate.MonthStart",
              ["FactWeather.Avg High F", "FactWeather.Normal High F"]),
        chart("clusteredColumnChart", (772, 204, 492, 250), "Days at 110F or hotter by year", "DimDate.Year",
              ["FactWeather.Extreme Heat Days"], labels=True),
        grid((16, 466, 744, 240), "Unusual days (2+ standard deviations from normal), newest first",
             ["DimDate.Date", "FactWeather.DayType", "FactWeather.Avg High F", "FactWeather.Normal High F",
              "FactWeather.Avg Departure F"], sort=("DimDate.Date", "Descending"),
             filters=[only("FactWeather.DayType", ["Unusually hot", "Unusually cool"])]),
        chart("clusteredColumnChart", (772, 466, 492, 240), "Rain by year (inches)", "DimDate.Year",
              ["FactWeather.Rain Inches"], labels=True)]),
    ("health", "Data Lake Health", [],
     header("Data Lake Health", "Can these numbers be trusted?", "pipeline run log and quality checks", 1248)
     + cards([("IngestLog.Files Ingested", "Source files"), ("IngestLog.MB Ingested", "MB in bronze"),
              ("DataQuality.Checks Passed", "Checks passed"), ("DataQuality.Checks to Review", "Checks to review"),
              ("DataQuality.Checks Failed", "Checks failed")])
     + [grid((16, 204, 1248, 270), "Quality checks", ["DataQuality.Layer", "DataQuality.Check", "DataQuality.Result", "DataQuality.Status"]),
        grid((16, 486, 560, 220), "Bronze ingestion", ["IngestLog.Source", "IngestLog.Files", "IngestLog.Bytes", "IngestLog.Retrieved"]),
        text((592, 486, 672, 220), [
            ("How the data flows", "13pt", NAVY, True),
            ("Bronze: public files saved exactly as published, with size, hash and time.", "10pt", "#323F4B", False),
            ("Silver: parsed and typed Parquet; Arizona West Valley cities only.", "10pt", "#323F4B", False),
            ("Gold: star schema Parquet built with DuckDB SQL, read by Power BI.", "10pt", "#323F4B", False),
            ("Local lakehouse on one laptop; the same layers map to Microsoft Fabric.", "10pt", "#323F4B", False)])]),
]


def build_report():
    put(PBI / f"{NAME}.pbip", {"$schema": SCHEMA + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
                              "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                              "settings": {"enableAutoRecovery": True}})
    put(REPORT / "definition.pbir", {"$schema": SCHEMA + "item/report/definitionProperties/1.0.0/schema.json",
                                     "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    d = REPORT / "definition"
    put(d / "version.json", {"$schema": SCHEMA + "item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    put(REPORT / "StaticResources" / "RegisteredResources" / "CityOps.json", {
        "name": "CityOps", "dataColors": [TEAL, ORANGE, NAVY, "#9AA5B1", "#5B8DB8", "#8E6C8A"],
        "background": "#FFFFFF", "foreground": "#1F2933", "tableAccent": TEAL,
        "visualStyles": {"*": {"*": {"background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
                                     "border": [{"show": True, "color": {"solid": {"color": "#D9E2EC"}}, "radius": 6}]}},
                         "textbox": {"*": {"background": [{"show": False}], "border": [{"show": False}]}},
                         "page": {"*": {"background": [{"color": {"solid": {"color": "#F4F6F8"}}, "transparency": 0}]}}}})
    put(d / "report.json", {
        "$schema": SCHEMA + "item/report/definition/report/1.0.0/schema.json",
        "themeCollection": {
            "baseTheme": {"name": "CY24SU10", "reportVersionAtImport": "5.59", "type": "SharedResources"},
            "customTheme": {"name": "CityOps.json", "reportVersionAtImport": "5.59", "type": "RegisteredResources"}},
        "layoutOptimization": "None",
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "CityOps.json", "path": "CityOps.json", "type": "CustomTheme"}]}]})
    put(d / "pages" / "pages.json", {"$schema": SCHEMA + "item/report/definition/pagesMetadata/1.0.0/schema.json",
                                     "pageOrder": [p[0] for p in PAGES], "activePageName": PAGES[0][0]})
    for pid, label, page_filters, visuals in PAGES:
        folder = d / "pages" / pid
        page = {"$schema": SCHEMA + "item/report/definition/page/1.0.0/schema.json", "name": pid,
                "displayName": label, "displayOption": "FitToPage", "height": 720, "width": 1280}
        if page_filters:
            page["filterConfig"] = {"filters": page_filters}
        put(folder / "page.json", page)
        for i, item in enumerate(visuals):
            vid = f"{pid}_{i:02d}"
            x, y, w, h = item["pos"]
            doc = {"$schema": SCHEMA + "item/report/definition/visualContainer/1.0.0/schema.json", "name": vid,
                   "position": {"x": x, "y": y, "z": i * 100, "width": w, "height": h, "tabOrder": i * 100},
                   "visual": item["visual"]}
            if item["filters"]:
                doc["filterConfig"] = {"filters": item["filters"]}
            put(folder / "visuals" / vid / "visual.json", doc)


if __name__ == "__main__":
    build_model()
    build_report()
    print("built", PBI / f"{NAME}.pbip")
