"""Build compact aggregate cubes from the cleaned flight table for the in-browser dashboard."""
import json, sys
import pandas as pd

src, out = sys.argv[1], sys.argv[2]
df = pd.read_csv(src, usecols=["FlightDate", "Reporting_Airline", "Origin", "Hour", "ArrDelay", "ArrDel15", "OnTime", "Completed", "Cancelled",
                               "CarrierDelay", "LateAircraftDelay", "NASDelay", "WeatherDelay", "SecurityDelay", "TaxiOut"])
air = {"AA": "American", "DL": "Delta", "UA": "United", "WN": "Southwest", "B6": "JetBlue", "AS": "Alaska", "F9": "Frontier",
       "G4": "Allegiant", "OO": "SkyWest", "YX": "Republic", "MQ": "Envoy", "OH": "PSA"}
ap = pd.read_csv(src.replace("flights.csv", "airports.csv")).set_index("Airport")
top = df.Origin.value_counts().head(30).index.tolist()
df["o"] = df.Origin.where(df.Origin.isin(top), "Other")
dates = sorted(df.FlightDate.unique())
df["d"] = df.FlightDate.map({d: i for i, d in enumerate(dates)})
df["m"] = df.FlightDate.str[:7]
A = sorted(df.Reporting_Airline.unique()); O = top + ["Other"]; M = sorted(df.m.unique())
df["a"] = df.Reporting_Airline.map({a: i for i, a in enumerate(A)})
df["oi"] = df.o.map({o: i for i, o in enumerate(O)})
df["mi"] = df.m.map({m: i for i, m in enumerate(M)})
# late means arriving 15 or more minutes late, the same rule as the on-time rate
late = (df.ArrDel15 == 1) & (df.Completed == 1)
df["late"] = late.astype(int)
df["lateMin"] = df.ArrDelay.where(late, 0)
df["tx"] = df.TaxiOut.notna().astype(int)
causes = ["CarrierDelay", "LateAircraftDelay", "NASDelay", "WeatherDelay", "SecurityDelay"]
# daily cube: day, airline, airport -> flights, completed, on-time, cancelled, late count, late minutes, taxi sum, taxi n, 5 causes
g = df.groupby(["d", "a", "oi"]).agg(n=("OnTime", "size"), c=("Completed", "sum"), t=("OnTime", "sum"), x=("Cancelled", "sum"),
                                       l=("late", "sum"), lm=("lateMin", "sum"), ts=("TaxiOut", "sum"), tn=("tx", "sum"),
                                       **{k: (k, "sum") for k in causes}).reset_index()
h = df.groupby(["mi", "a", "oi", "Hour"]).agg(c=("Completed", "sum"), t=("OnTime", "sum")).reset_index()
cube = {"dates": dates, "months": M, "airlines": [[a, air.get(a, a)] for a in A],
        "airports": [[o, (ap.City.get(o, "All other airports") if o != "Other" else "All other airports")] for o in O],
        "day": g.round(0).astype(int).values.ravel().tolist(), "dayW": g.shape[1],
        "hour": h.astype(int).values.ravel().tolist(), "hourW": h.shape[1]}
with open(out, "w") as f:
    json.dump(cube, f, separators=(",", ":"))
print(len(g), len(h), "rows;", round(len(json.dumps(cube, separators=(",", ":"))) / 1024), "KB")
