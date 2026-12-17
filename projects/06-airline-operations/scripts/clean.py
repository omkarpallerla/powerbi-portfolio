"""Clean BTS on-time performance files into a flight fact table plus dimensions and web aggregates."""
import json, os, sys, zipfile
import pandas as pd

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
cols = ["FlightDate", "Reporting_Airline", "Origin", "OriginCityName", "OriginState", "Dest", "DepTimeBlk",
        "DepDelay", "DepDel15", "ArrDelay", "ArrDel15", "Cancelled", "CancellationCode", "Diverted",
        "CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay", "TaxiOut", "Distance"]
frames = []
for z in sorted(f for f in os.listdir(src) if f.endswith(".zip")):
    with zipfile.ZipFile(os.path.join(src, z)) as zf:
        name = [n for n in zf.namelist() if n.lower().endswith(".csv")][0]
        with zf.open(name) as f:
            frames.append(pd.read_csv(f, usecols=cols, low_memory=False))
df = pd.concat(frames, ignore_index=True)
print("codes:", sorted(df.Reporting_Airline.unique()))

NAMES = {"AA": "American", "DL": "Delta", "UA": "United", "WN": "Southwest", "B6": "JetBlue", "AS": "Alaska",
         "NK": "Spirit", "F9": "Frontier", "G4": "Allegiant", "HA": "Hawaiian", "OO": "SkyWest", "YX": "Republic",
         "9E": "Endeavor", "MQ": "Envoy", "OH": "PSA", "ZW": "Air Wisconsin", "QX": "Horizon", "C5": "CommuteAir",
         "G7": "GoJet", "PT": "Piedmont", "EV": "ExpressJet", "MX": "Breeze", "XE": "JSX", "SY": "Sun Country"}
df["Airline"] = df.Reporting_Airline.map(NAMES).fillna(df.Reporting_Airline)
for c in ["DepDel15", "ArrDel15", "Cancelled", "Diverted"]:
    df[c] = df[c].fillna(0).astype(int)
df["Completed"] = ((df.Cancelled == 0) & (df.Diverted == 0)).astype(int)
df["OnTime"] = ((df.Completed == 1) & (df.ArrDel15 == 0)).astype(int)
df["CancelReason"] = df.CancellationCode.map({"A": "Carrier", "B": "Weather", "C": "National Air System", "D": "Security"}).fillna("")
df["Hour"] = df.DepTimeBlk.str[:2].astype(int)
fact = df[["FlightDate", "Reporting_Airline", "Origin", "Dest", "Hour", "DepDelay", "ArrDelay", "ArrDel15", "OnTime",
           "Completed", "Cancelled", "CancelReason", "Diverted", "CarrierDelay", "WeatherDelay", "NASDelay",
           "SecurityDelay", "LateAircraftDelay", "TaxiOut", "Distance"]]
fact.to_csv(os.path.join(out, "flights.csv"), index=False)
air = df.groupby("Reporting_Airline").Airline.first().reset_index()
air.to_csv(os.path.join(out, "airlines.csv"), index=False)
ap = df.groupby("Origin").agg(City=("OriginCityName", "first"), State=("OriginState", "first")).reset_index().rename(columns={"Origin": "Airport"})
ap.to_csv(os.path.join(out, "airports.csv"), index=False)
dates = pd.DataFrame({"Date": pd.date_range(df.FlightDate.min(), df.FlightDate.max())})
dates["Month"] = dates.Date.dt.strftime("%b %Y"); dates["MonthNum"] = dates.Date.dt.year * 100 + dates.Date.dt.month
dates["Weekday"] = dates.Date.dt.strftime("%a"); dates["WeekdayNum"] = dates.Date.dt.dayofweek + 1
dates["Date"] = dates.Date.dt.date
dates.to_csv(os.path.join(out, "dates.csv"), index=False)

# ---- web aggregates: by month x airline x origin (top airports) ----
df["Month"] = pd.to_datetime(df.FlightDate).dt.strftime("%Y-%m")
top = df.Origin.value_counts().head(30).index.tolist()
df["Org"] = df.Origin.where(df.Origin.isin(top), "Other")
cause = ["CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay"]
g = df.groupby(["Month", "Reporting_Airline", "Org"]).agg(
    n=("Cancelled", "size"), comp=("Completed", "sum"), ot=("OnTime", "sum"), canc=("Cancelled", "sum"),
    dly=("ArrDelay", lambda s: float(s[s > 0].sum())), **{c[:3].lower(): (c, "sum") for c in cause}).reset_index()
hr = df.groupby(["Month", "Reporting_Airline", "Hour"]).agg(comp=("Completed", "sum"), ot=("OnTime", "sum")).reset_index()
web = {"months": sorted(df.Month.unique()), "airlines": air.set_index("Reporting_Airline").Airline.to_dict(),
       "airports": {a: ap.set_index("Airport").City.get(a, a) for a in top},
       "cols": list(g.columns), "rows": g.round(0).values.tolist(),
       "hcols": list(hr.columns), "hrows": hr.values.tolist()}
with open(os.path.join(out, "ops_web.json"), "w") as f:
    json.dump(web, f, separators=(",", ":"))

tot = len(df); comp = df.Completed.sum()
ins = dict(flights=int(tot), ontime=round(df.OnTime.sum() / comp * 100, 1), canc=round(df.Cancelled.mean() * 100, 2),
           avg_delay=round(df.loc[(df.ArrDel15 == 1) & (df.Completed == 1), "ArrDelay"].mean(), 1),
           cause_share={c: round(df[c].sum() / df[cause].sum().sum() * 100, 1) for c in cause},
           by_airline=(df[df.Completed == 1].groupby("Airline").OnTime.mean() * 100).round(1).sort_values().to_dict(),
           by_hour=(df[df.Completed == 1].groupby("Hour").OnTime.mean() * 100).round(1).to_dict(),
           by_month=(df[df.Completed == 1].groupby("Month").OnTime.mean() * 100).round(1).to_dict(),
           worst_airports=(df[(df.Completed == 1) & df.Origin.isin(top)].groupby("Origin").OnTime.mean() * 100).round(1).nsmallest(5).to_dict(),
           best_airports=(df[(df.Completed == 1) & df.Origin.isin(top)].groupby("Origin").OnTime.mean() * 100).round(1).nlargest(5).to_dict(),
           canc_reason=df[df.Cancelled == 1].CancelReason.value_counts(normalize=True).mul(100).round(1).to_dict(),
           airports=int(df.Origin.nunique()), airlines=int(df.Reporting_Airline.nunique()))
json.dump(ins, open(os.path.join(out, "ops_insights.json"), "w"), indent=1)
print(json.dumps(ins, indent=1))
print("web json KB", os.path.getsize(os.path.join(out, "ops_web.json")) // 1024)
