// Pages for the "How I built them" cards. Each one explains one technique with material from the actual models.
window.TOPICS = (() => {
const code = (t) => `<div class="code"><pre>${t.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</pre></div>`;
const link = (href, t) => `<a class="btn" href="${href}">${t}</a>`;
const GH = "https://github.com/omkarpallerla/powerbi-portfolio/tree/main/projects/";

// small star diagram: fact in the middle, dimensions around it, key column on each line
function star(fact, dims) {
  const W = 620, row = 74, H = dims.length * row + 10, fx = 105, dx = 505, fy = H / 2;
  const box = (x, y, w, label, sub, cls) => `<g class="${cls}"><rect x="${x - w / 2}" y="${y - 22}" width="${w}" height="44" rx="6"/><text x="${x}" y="${y - 4}" text-anchor="middle" class="t1">${label}</text><text x="${x}" y="${y + 12}" text-anchor="middle" class="t2">${sub}</text></g>`;
  const ys = dims.map((_, i) => 5 + row / 2 + i * row);
  return `<svg class="star" viewBox="0 0 ${W} ${H}" role="img" aria-label="${fact.name} star schema: ${dims.map(d => d.name).join(", ")}">
    ${dims.map((d, i) => `<path d="M${fx + 95} ${fy} C ${fx + 200} ${fy}, ${dx - 190} ${ys[i]}, ${dx - 90} ${ys[i]}"/><text class="key" x="${dx - 96}" y="${ys[i] - 7}" text-anchor="end">${d.key}</text>`).join("")}
    ${dims.map((d, i) => box(dx, ys[i], 180, d.name, d.sub, "dim")).join("")}
    ${box(fx, fy, 190, fact.name, fact.sub, "fact")}
    <text class="key" x="${fx + 98}" y="${fy - 8}">*</text>${dims.map((d, i) => `<text class="key" x="${dx - 97}" y="${ys[i] + 14}" text-anchor="end">1</text>`).join("")}
  </svg>`;
}

return [
{id: "how-measures", title: "KPIs defined once, in DAX", kind: "How I built them",
 intro: "Every number on a page comes from a named measure, not from dragging a column into a visual and letting Power BI sum it. Then the on-time rate on a card, in a chart and in the airport table is one calculation, and changing the definition means changing it in one place.",
 body: `
  <h3>Measures per report</h3>
  <div class="tbl"><table class="plain"><thead><tr><th scope="col">Report</th><th scope="col">Written</th><th scope="col">Used in visuals</th><th scope="col">How they're organised</th></tr></thead><tbody>
    <tr><th scope="row">The Road Ledger</th><td>121</td><td>28</td><td>Separate measures table, grouped by severity, time intelligence, conditions, urban vs rural</td></tr>
    <tr><th scope="row">West Valley Growth</th><td>26</td><td>25</td><td>Per-capita, year-to-date and housing-mix measures</td></tr>
    <tr><th scope="row">Airline Operations</th><td>27</td><td>23</td><td>Five display folders, listed below</td></tr>
    <tr><th scope="row">Retail Sales</th><td>17</td><td>15</td><td>Revenue, volume, customers, time intelligence</td></tr>
    <tr><th scope="row">Global CO2</th><td>12</td><td>11</td><td>Latest-year, per-capita and fuel-mix measures</td></tr>
    <tr><th scope="row">Hospital Quality</th><td>10</td><td>8</td><td>Ratings, shares and benchmark measures</td></tr>
  </tbody></table></div>
  <h3>The Airline Operations measures</h3>
  <div class="folders">
    <div><b>Volume</b><span>Flights · Completed Flights · Flights per Day</span></div>
    <div><b>Reliability</b><span>On-Time Flights · On-Time % · On-Time % Network · On-Time vs Network (pts) · On-Time % Prior Month · On-Time MoM (pts) · On-Time % Rolling 7D</span></div>
    <div><b>Disruption</b><span>Cancellations · Cancellation % · Diversion %</span></div>
    <div><b>Delay</b><span>Avg Arrival Delay (min) · Avg Taxi-Out (min)</span></div>
    <div><b>Delay causes</b><span>Minutes for each of the five causes · Total Cause Minutes · four cause shares · Delay Minutes per Flight</span></div>
  </div>
  <p>Simple measures are built first and the rest reuse them. On-Time % never touches the flight table directly:</p>
  ${code(`On-Time Flights   = SUM ( flights[OnTime] )
Completed Flights = SUM ( flights[Completed] )

On-Time % =
DIVIDE ( [On-Time Flights], [Completed Flights] )

Cancellation % =
DIVIDE ( SUM ( flights[Cancelled] ), [Flights] )`)}
  <p>Rates are always a ratio of two totals. Averaging the daily or per-airport percentages would give small airports the same weight as Chicago.</p>
  <div class="links">${link("#airline-ops", "Airline Operations report")}${link(GH + "06-airline-operations/Airline_Operations.SemanticModel/definition/tables", "Measure definitions on GitHub")}</div>`},

{id: "how-benchmarks", title: "Benchmarks and time comparisons", kind: "How I built them",
 intro: "A number on its own doesn't say much. Most of my KPI cards sit next to something to compare against: the rest of the network, the national average, last month or last year. These are the patterns I use and the detail that makes each one hold up when someone changes a slicer.",
 body: `
  <h3>Against the whole network</h3>
  <p>The benchmark removes the airline and airport filters but keeps the month filter. That way, picking August compares one airport's August with the network's August, not with the whole quarter. REMOVEFILTERS goes on the dimension tables, not on the flight table, so the date filter still applies.</p>
  ${code(`On-Time % Network =
CALCULATE ( [On-Time %],
    REMOVEFILTERS ( airlines ), REMOVEFILTERS ( airports ) )

On-Time vs Network (pts) =
IF ( NOT ISBLANK ( [Flights] ),
    ( [On-Time %] - [On-Time % Network] ) * 100 )`)}
  <h3>Against the national average</h3>
  <p>The hospital model is one flat table, so here the whole table's filters are removed. The hospital lookup then shows each facility's gap from the national rating.</p>
  ${code(`Rating vs National =
[Avg Star Rating]
    - CALCULATE ( [Avg Star Rating], REMOVEFILTERS ( cms_hospitals ) )`)}
  <h3>Against an earlier period</h3>
  <p>DATEADD for month over month, DATESINPERIOD for rolling windows. Both need a proper date table that's marked as one.</p>
  ${code(`On-Time MoM (pts) =
VAR PM = CALCULATE ( [On-Time %], DATEADD ( dates[Date], -1, MONTH ) )
RETURN IF ( NOT ISBLANK ( PM ), ( [On-Time %] - PM ) * 100 )

On-Time % Rolling 7D =
CALCULATE ( [On-Time %],
    DATESINPERIOD ( dates[Date], MAX ( dates[Date] ), -7, DAY ) )`)}
  <h3>When the earlier period is incomplete</h3>
  <p>The retail data starts in December 2009, so a plain year-over-year figure for 2010 compared twelve months with one and showed +91%. This version compares the last 12 months with the 12 before and stays blank until a full prior year exists. The real figure is +2.0%.</p>
  ${code(`Last 12M Growth % =
VAR MaxD = MAX ( retail_sales[OrderDate] )
VAR Cur  = CALCULATE ( [Gross Revenue],
             DATESINPERIOD ( retail_dates[Date], MaxD, -12, MONTH ) )
VAR Prev = CALCULATE ( [Gross Revenue],
             DATESINPERIOD ( retail_dates[Date], EDATE ( MaxD, -12 ), -12, MONTH ) )
RETURN
    IF ( EDATE ( MaxD, -24 ) >= DATE ( 2009, 12, 1 ), DIVIDE ( Cur - Prev, Prev ) )`)}
  <div class="links">${link("#airline-ops", "Airline Operations")}${link("#hospitals", "Hospital Quality")}${link("#retail", "Retail Sales")}</div>`},

{id: "how-models", title: "Data models", kind: "How I built them",
 intro: "Where the data has more than one thing to describe, I split it into one fact table of events and small dimension tables that describe them. Slicers then filter through clean one-to-many relationships, and the fact table stays narrow. These are the actual models from three of the reports.",
 body: () => `
  <h3>Airline Operations</h3>
  ${star({name: "flights", sub: "1.81M rows · one per flight"}, [
    {name: "dates", sub: "92 days, marked date table", key: "FlightDate → Date"},
    {name: "airlines", sub: "12 carriers", key: "Reporting_Airline"},
    {name: "airports", sub: "355 origin airports", key: "Origin → Airport"}])}
  <p class="legend-note">Fact table on the left, dimension tables on the right. Each line is a one-to-many relationship (1 on the dimension side, * on the fact side), labelled with its key.</p>
  <h3>Retail Sales</h3>
  ${star({name: "retail_sales", sub: "1.02M invoice lines"}, [
    {name: "retail_dates", sub: "marked date table", key: "OrderDate → Date"},
    {name: "retail_products", sub: "4,734 products", key: "StockCode"},
    {name: "retail_customers", sub: "5,849 customers + cohort", key: "CustomerID"}])}
  <h3>West Valley Growth</h3>
  <p>Four fact tables at different grains (annual permits, monthly permits, population, daily weather) share the same dimensions. That lets one city slicer filter the permit and population pages together.</p>
  <div class="tbl"><table class="plain"><thead><tr><th scope="col">Fact table</th><th scope="col">DimDate</th><th scope="col">DimCity</th><th scope="col">DimHousingType</th></tr></thead><tbody>
    <tr><th scope="row">FactPermitAnnual</th><td>✓</td><td>✓</td><td>✓</td></tr>
    <tr><th scope="row">FactPermitMonthly</th><td>✓</td><td>✓</td><td>✓</td></tr>
    <tr><th scope="row">FactPopulation</th><td>✓</td><td>✓</td><td>–</td></tr>
    <tr><th scope="row">FactWeather</th><td>✓</td><td>–</td><td>–</td></tr>
  </tbody></table></div>
  <h3>The rules I keep</h3>
  <ul class="ticks">
    <li>All relationships are one-to-many and filter in one direction. None of the six models uses a two-way filter.</li>
    <li>The four reports that work with dates have their own date table, marked as a date table, so time intelligence behaves.</li>
    <li>In the Airline and Retail models, keys and helper columns are hidden, so only fields that make sense on a visual show up.</li>
    <li>West Valley has a row-level security role, Goodyear Viewer, that filters DimCity to Goodyear. The filter flows through the relationships to the permit and population tables.</li>
    <li>Hospital Quality and Global CO2 are single tables on purpose. Each row is already one hospital or one country-year, so splitting them would add joins without adding anything.</li>
  </ul>
  <div class="links">${link("#airline-ops", "Airline Operations")}${link("#retail", "Retail Sales")}${link("#west-valley", "West Valley Growth")}</div>`},

{id: "how-prep", title: "Data prep", kind: "How I built them",
 intro: "Power Query is fine for small, tidy files. For the bigger or messier ones I clean the data in Python or SQL first and hand Power BI a file that's ready to model. The scripts are in each project's folder, so the CSVs can be rebuilt from the original downloads.",
 body: `
  <h3>Airline Operations · 3 monthly files to 1.81M rows</h3>
  <ol class="steps">
    <li>Read the three monthly zip files from the Bureau of Transportation Statistics (93 MB), keeping 21 of the roughly 110 columns.</li>
    <li>Add the flags the measures need: Completed (not cancelled or diverted) and OnTime (completed and less than 15 minutes late), matching how DOT counts it.</li>
    <li>Turn cancellation codes A to D into names, and take the departure hour from the scheduled time block.</li>
    <li>Write a flight table plus airline, airport and date tables. A second script totals the flights into the small file that runs the live dashboard.</li>
  </ol>
  <h3>Retail Sales · 1,018,112 rows after cleaning</h3>
  <ol class="steps">
    <li>Merge the two yearly Excel sheets and remove duplicate lines.</li>
    <li>Drop postage, bank charges and other lines that aren't products.</li>
    <li>Split cancelled invoices out as returns instead of deleting them. The exception is an order cancelled in full on the same day it was placed, which never really sold: 1,571 of those pairs (£366K) are removed.</li>
    <li>Fix product codes that only differed by upper and lower case, and build the customer table from purchases only.</li>
  </ol>
  <h3>West Valley Growth · a small data lake</h3>
  <ol class="steps">
    <li>Bronze: Python downloads 31 public Census and NOAA files exactly as published and logs the size and a hash of each one.</li>
    <li>Silver: DuckDB SQL parses them into typed Parquet files for the West Valley cities.</li>
    <li>Gold: a star schema of three dimensions and four fact tables.</li>
    <li>Quality checks run before Power BI reads anything. The report's Data Lake Health page shows the load log and the check results.</li>
  </ol>
  <h3>Smaller fixes</h3>
  <p>Hospital Quality: "Not Available" turned into blanks so it doesn't count as zero, and eleven ownership types grouped into a few readable ones. Global CO2: regions and income groups removed so no emissions are counted twice.</p>
  <div class="links">${link(GH + "06-airline-operations/scripts", "Airline scripts")}${link(GH + "03-retail-sales/scripts", "Retail scripts")}${link(GH + "02-west-valley-growth/pipeline", "West Valley pipeline")}</div>`},

{id: "how-design", title: "Report design", kind: "How I built them",
 intro: "A report should answer its main question before anyone has to click. These are the habits I follow, shown on two of the reports.",
 body: `
  <figure class="shot"><img src="assets/ops_1.png" alt="Airline operations report page" loading="lazy" width="1166" height="656"><figcaption>Airline Operations, page 1</figcaption></figure>
  <ul class="ticks">
    <li>Headline numbers along the top, with one comparison card (vs network) so the numbers have context.</li>
    <li>Slicers in the same top-right spot on every page, and only the ones that matter: month and airline.</li>
    <li>Chart titles that say what the chart shows, for example "delays stack up through the day", instead of only "On-time % by hour".</li>
    <li>Single-measure charts use one colour, so colour only appears when it means something, like the delay causes. In the Road Ledger, teal charts count accidents and orange charts show how deadly they are.</li>
    <li>Each report has its own palette, checked for colour-blind readers: blue for Airline, wine and gold for Retail, indigo for Hospital, earth tones for CO2.</li>
    <li>The chart type follows the question. A waterfall shows which countries moved retail revenue, a ribbon chart shows markets swapping rank, a 100% bar shows the star mix by hospital ownership, and a scatter puts every state on readmissions against rating.</li>
  </ul>
  <figure class="shot"><img src="assets/acc_5_takeaways.png" alt="Road Ledger takeaways page" loading="lazy" width="1376" height="774"><figcaption>The Road Ledger, takeaways page</figcaption></figure>
  <ul class="ticks">
    <li>A last page that turns the charts into findings, each with a suggested action.</li>
    <li>Problems in the data written on the page. Here, records drop after 2022, and the page says so, so the falling line isn't read as roads getting safer.</li>
    <li>Page tabs that work like a table of contents for a report that's meant to be read in order.</li>
  </ul>
  <div class="links">${link("#airline-ops", "Airline Operations")}${link("#road-ledger", "The Road Ledger")}</div>`},

{id: "how-git", title: "Version control", kind: "How I built them",
 intro: "All six reports are saved as Power BI Projects (PBIP) instead of a single .pbix file. The model and every visual become plain text files, so they can live in Git, show a readable diff when something changes, and be reviewed like code.",
 body: `
  <h3>What a project looks like</h3>
  ${code(`06-airline-operations/
├── Airline_Operations.pbip            open this in Power BI Desktop
├── Airline_Operations.SemanticModel/
│   └── definition/
│       ├── model.tmdl
│       ├── relationships.tmdl         the three one-to-many joins
│       └── tables/
│           ├── flights.tmdl           columns + all 26 measures
│           ├── airlines.tmdl
│           ├── airports.tmdl
│           └── dates.tmdl
├── Airline_Operations.Report/
│   └── definition/pages/              one folder per page, one JSON file per visual
├── data/                              the cleaned CSVs (large ones zipped)
└── scripts/                           clean.py, build_pbip.py, web_cube.py`)}
  <h3>A measure, as it's stored</h3>
  <p>This is the actual text from flights.tmdl. If I change the formula or the format, Git shows exactly that line.</p>
  ${code(`measure 'On-Time %' = \`\`\`
        DIVIDE([On-Time Flights], [Completed Flights])
        \`\`\`
    formatString: 0.0%
    displayFolder: Reliability`)}
  <h3>What this makes possible</h3>
  <ul class="ticks">
    <li>Anyone can read the DAX and the relationships on GitHub without opening Power BI.</li>
    <li>Changes have a history: who changed which measure, when and why.</li>
    <li>The data cache isn't committed, so the repo stays small and holds no loaded data. Open a report, click Refresh and it rebuilds from the CSVs.</li>
  </ul>
  <div class="links">${link("https://github.com/omkarpallerla/powerbi-portfolio", "Browse the repo")}${link(GH + "06-airline-operations/Airline_Operations.SemanticModel/definition/tables/flights.tmdl", "flights.tmdl on GitHub")}</div>`}
];
})();
