import pandas as pd, numpy as np, json, sys, os
raw, out = sys.argv[1], sys.argv[2]
ins = {}
# ---------- Retail ----------
sheets = pd.read_excel(os.path.join(raw,'online_retail_II.xlsx'), sheet_name=None, dtype={'Invoice':str,'StockCode':str})
df = pd.concat(sheets.values(), ignore_index=True).drop_duplicates()
df.columns = ['InvoiceNo','StockCode','Description','Quantity','InvoiceDate','UnitPrice','CustomerID','Country']
df['StockCode'] = df['StockCode'].astype(str).str.strip().str.upper()
nonprod = df['StockCode'].str.upper().str.match(r'^(POST|DOT|M|C2|D|S|B|BANK CHARGES|AMAZONFEE|ADJUST.*|TEST.*|GIFT.*|PADS|CRUK)$')
df = df[~nonprod & (df['UnitPrice']>0)].copy()
df['IsReturn'] = df['InvoiceNo'].str.startswith('C').astype(int)
df = df[(df['IsReturn']==1) | (df['Quantity']>0)]
df['Revenue'] = (df['Quantity']*df['UnitPrice']).round(2)
df['CustomerID'] = df['CustomerID'].fillna(0).astype(int)
df['OrderDate'] = pd.to_datetime(df['InvoiceDate']).dt.date
# Orders cancelled in full on the day they were placed never really sold (two of them were worth 246K).
# Drop both the sale line and the cancellation that reverses it: same customer, product, price and quantity, same day.
_k = ['CustomerID','StockCode','UnitPrice','OrderDate','_q']
_s = df[(df.IsReturn==0)&(df.CustomerID>0)].assign(_q=lambda d: d.Quantity)
_r = df[(df.IsReturn==1)&(df.CustomerID>0)].assign(_q=lambda d: -d.Quantity)
_s['_n'] = _s.groupby(_k).cumcount(); _r['_n'] = _r.groupby(_k).cumcount()
_m = _r.reset_index().merge(_s.reset_index(), on=_k+['_n'], suffixes=('_r','_s'))
ins_cancel = dict(pairs=len(_m), value=round(float((_m.Quantity_s*_m.UnitPrice).sum())))
df = df.drop(index=pd.Index(_m.index_r).append(pd.Index(_m.index_s)))
df['Description'] = df['Description'].fillna('').str.strip()
prod = df.sort_values('InvoiceDate').groupby('StockCode').agg(Description=('Description', lambda s: s[s!=''].iloc[-1] if (s!='').any() else 'Unknown'), ListPrice=('UnitPrice','median')).reset_index()
cust = df[(df.CustomerID>0)&(df.IsReturn==0)].groupby('CustomerID').agg(Country=('Country', lambda s: s.mode().iloc[0]), FirstOrder=('OrderDate','min')).reset_index()
cust['CohortMonth'] = pd.to_datetime(cust['FirstOrder']).dt.to_period('M').dt.to_timestamp().dt.date
fact = df[['InvoiceNo','OrderDate','StockCode','CustomerID','Country','Quantity','UnitPrice','Revenue','IsReturn']]
dates = pd.DataFrame({'Date': pd.date_range('2009-12-01','2011-12-31')})
dates['Year']=dates.Date.dt.year; dates['Quarter']='Q'+dates.Date.dt.quarter.astype(str); dates['MonthNum']=dates.Date.dt.month; dates['Month']=dates.Date.dt.strftime('%b'); dates['YearMonth']=dates.Date.dt.strftime('%Y-%m'); dates['Date']=dates.Date.dt.date
dates.to_csv(os.path.join(out,'retail_dates.csv'), index=False)
fact.to_csv(os.path.join(out,'retail_sales.csv'), index=False)
prod.to_csv(os.path.join(out,'retail_products.csv'), index=False)
cust.to_csv(os.path.join(out,'retail_customers.csv'), index=False)
s = fact[fact.IsReturn==0]; r = fact[fact.IsReturn==1]
s2 = s.copy(); s2['Y']=pd.to_datetime(s2.OrderDate).dt.year
ins['retail'] = dict(same_day_cancels=ins_cancel, rows=len(fact), gross_revenue=round(s.Revenue.sum()), returns=round(-r.Revenue.sum()), orders=s.InvoiceNo.nunique(), customers=s[s.CustomerID>0].CustomerID.nunique(), countries=s.Country.nunique(), products=s.StockCode.nunique(),
  aov=round(s.Revenue.sum()/s.InvoiceNo.nunique(),2), uk_share=round(s[s.Country=='United Kingdom'].Revenue.sum()/s.Revenue.sum()*100,1),
  rev_2010=round(s2[s2.Y==2010].Revenue.sum()), rev_2011=round(s2[s2.Y==2011].Revenue.sum()),
  top_countries_ex_uk=s[s.Country!='United Kingdom'].groupby('Country').Revenue.sum().nlargest(5).round().to_dict(),
  monthly=s2.assign(M=pd.to_datetime(s2.OrderDate).dt.to_period('M').astype(str)).groupby('M').Revenue.sum().round().to_dict(),
  top_products=s.groupby('StockCode').Revenue.sum().nlargest(5).round().rename(index=dict(zip(prod.StockCode,prod.Description))).to_dict(),
  repeat_rate=round((s[s.CustomerID>0].groupby('CustomerID').InvoiceNo.nunique()>1).mean()*100,1),
  nov_share_2010=round(s2[(s2.Y==2010)&(pd.to_datetime(s2.OrderDate).dt.month>=9)].Revenue.sum()/s2[s2.Y==2010].Revenue.sum()*100,1))
# ---------- Hospitals ----------
h = pd.read_csv(os.path.join(raw,'cms_hospitals.csv'), dtype=str)
h = h.rename(columns={'Facility ID':'FacilityID','Facility Name':'FacilityName','City/Town':'City','County/Parish':'County','Hospital Type':'HospitalType','Hospital Ownership':'Ownership','Emergency Services':'EmergencyServices','Meets criteria for birthing friendly designation':'BirthingFriendly','Hospital overall rating':'StarRating','Count of MORT Measures Better':'MortBetter','Count of MORT Measures Worse':'MortWorse','Count of Safety Measures Better':'SafetyBetter','Count of Safety Measures Worse':'SafetyWorse','Count of READM Measures Better':'ReadmBetter','Count of READM Measures Worse':'ReadmWorse'})
keep = ['FacilityID','FacilityName','City','State','County','HospitalType','Ownership','EmergencyServices','BirthingFriendly','StarRating','MortBetter','MortWorse','SafetyBetter','SafetyWorse','ReadmBetter','ReadmWorse']
h = h[keep]
for c in keep[9:]: h[c] = pd.to_numeric(h[c], errors='coerce')
h['BirthingFriendly'] = h['BirthingFriendly'].fillna('N')
h['OwnershipGroup'] = np.select([h.Ownership.str.startswith('Government'), h.Ownership.str.startswith('Voluntary'), h.Ownership.str.startswith('Proprietary')], ['Government','Non-profit','For-profit'], h.Ownership.str.replace(r'^Physician.*','Physician-owned',regex=True))
h['StarLabel'] = h['StarRating'].map(lambda v: f'{int(v)} Star' if pd.notna(v) else 'Not rated')
h.to_csv(os.path.join(out,'cms_hospitals.csv'), index=False)
rated = h[h.StarRating.notna()]
ins['hospitals'] = dict(hospitals=len(h), rated=len(rated), avg=round(rated.StarRating.mean(),2), dist=rated.StarRating.value_counts().sort_index().astype(int).to_dict(),
  by_owner=rated.groupby('OwnershipGroup').StarRating.mean().round(2).to_dict(), by_type=h.groupby('HospitalType').size().to_dict(),
  top_states=rated.groupby('State').filter(lambda g: len(g)>=20).groupby('State').StarRating.mean().round(2).nlargest(5).to_dict(),
  bottom_states=rated.groupby('State').filter(lambda g: len(g)>=20).groupby('State').StarRating.mean().round(2).nsmallest(5).to_dict(),
  pct_45=round((rated.StarRating>=4).mean()*100,1), pct_rated=round(len(rated)/len(h)*100,1),
  er_avg=rated.groupby('EmergencyServices').StarRating.mean().round(2).to_dict())
# ---------- Emissions ----------
c = pd.read_csv(os.path.join(raw,'owid_co2.csv'))
world = c[c.country=='World'][['year','co2']]
c = c[c.iso_code.notna() & ~c.iso_code.astype(str).str.startswith('OWID') & (c.year>=1990)]
cols = ['country','iso_code','year','population','gdp','co2','co2_per_capita','coal_co2','oil_co2','gas_co2','cement_co2','flaring_co2','primary_energy_consumption','share_global_co2']
c = c[cols]
c = c[c.year <= c[c.co2.notna()].year.max()]
c.to_csv(os.path.join(out,'owid_co2_countries.csv'), index=False)
cc = pd.read_csv(os.path.join(raw,'owid_co2.csv'))
reg = cc[cc.country.isin(['Africa','Asia','Europe','North America','South America','Oceania'])][['country','year']].copy()
ly = int(c[c.co2.notna()].year.max())
last = c[c.year==ly]
ins['emissions'] = dict(latest_year=ly, countries=c.country.nunique(), world_1990=round(world[world.year==1990].co2.iloc[0]), world_latest=round(world[world.year==ly].co2.iloc[0]),
  top5=last.nlargest(5,'co2').set_index('country').co2.round().to_dict(), top5_share=last.nlargest(5,'co2').set_index('country').share_global_co2.round(1).to_dict(),
  top_pc=last[last.population>5e6].nlargest(5,'co2_per_capita').set_index('country').co2_per_capita.round(1).to_dict(),
  china_1990=round(c[(c.country=='China')&(c.year==1990)].co2.iloc[0]), china_latest=round(last[last.country=='China'].co2.iloc[0]),
  us_1990=round(c[(c.country=='United States')&(c.year==1990)].co2.iloc[0]), us_latest=round(last[last.country=='United States'].co2.iloc[0]),
  uk_1990=round(c[(c.country=='United Kingdom')&(c.year==1990)].co2.iloc[0]), uk_latest=round(last[last.country=='United Kingdom'].co2.iloc[0]),
  india_1990=round(c[(c.country=='India')&(c.year==1990)].co2.iloc[0]), india_latest=round(last[last.country=='India'].co2.iloc[0]),
  fuel_latest={k: round(last[k].sum()) for k in ['coal_co2','oil_co2','gas_co2','cement_co2','flaring_co2']},
  world_series=world[world.year>=1990].set_index('year').co2.round().astype(int).to_dict())
json.dump(ins, open(os.path.join(out,'insights.json'),'w'), indent=1, default=str)
print(json.dumps(ins, indent=1, default=str)[:6000])
