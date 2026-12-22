"""Interactive Streamlit dashboard for Zippto Night Owl (run: streamlit run dashboard.py).

Note: Full standalone aggregate-backed version with drill-down and 'Ask the Data' chat
is scheduled for Day 4 (25 Dec 2026 IST).
"""
import json
from pathlib import Path
import pandas as pd
import streamlit as st

R=Path(__file__).parent
d=pd.read_csv(R/'cleaned_orders.csv',parse_dates=['ts_ist'])
st.set_page_config(page_title='Zippto Night Owl',layout='wide')
st.title('Zippto Night Owl | post-launch performance')
city=st.multiselect('City',sorted(d.city_clean.unique()),default=sorted(d.city_clean.unique()))
band=st.multiselect('Hour band',['Night','Day'],default=['Night','Day'])
weeks=sorted((((d.ts_ist.dt.tz_localize(None)-pd.Timestamp('2026-09-28')).dt.days//7)+1).clip(lower=1).unique())
week=st.multiselect('Launch week',weeks,default=weeks)
groups=st.multiselect('Experiment group',sorted(d.experiment_group.dropna().unique()),default=sorted(d.experiment_group.dropna().unique()))
d['week']=(((d.ts_ist.dt.tz_localize(None)-pd.Timestamp('2026-09-28')).dt.days//7)+1).clip(lower=1)
f=d[d.city_clean.isin(city)&d.band.isin(band)&d.week.isin(week)&d.experiment_group.isin(groups)]
a,b,c,e=st.columns(4)
a.metric('Delivered orders',f.order_id.nunique())
b.metric('GMV',f'₹{f.gmv.sum()/1e6:.2f}M')
c.metric('AOV',f'₹{f.gmv.mean():.0f}')
e.metric('Margin / order',f'₹{f.margin.mean():.2f}')
f['on_time']=f.delivered_minutes<=f.promised_minutes
f['repeat_customer']=f.groupby('customer_id').order_id.transform('count')>=2
st.dataframe(f.groupby(['city_clean','band']).agg(orders=('order_id','nunique'),gmv=('gmv','sum'),aov=('gmv','mean'),margin_per_order=('margin','mean'),on_time_pct=('on_time','mean'),repeat_rate=('repeat_customer','mean')).style.format({'gmv':'₹{:,.0f}','aov':'₹{:,.2f}','margin_per_order':'₹{:,.2f}','on_time_pct':'{:.1%}','repeat_rate':'{:.1%}'}),use_container_width=True)
st.subheader('Weekly orders and unit margin')
weekly=f.groupby(['week','band']).agg(orders=('order_id','nunique'),margin=('margin','mean')).reset_index()
st.line_chart(weekly,x='week',y='orders',color='band')
st.line_chart(weekly,x='week',y='margin',color='band')
st.subheader('Four-week night demand outlook')
with open(R/'results.json',encoding='utf-8') as fp: forecast=json.load(fp)['night_forecast_4w']
st.caption('Eight-week linear trend baseline; shaded uncertainty is a 95% prediction interval, not a commitment.')
forecast_frame=pd.DataFrame(forecast['forecast']).set_index('week')
st.line_chart(forecast_frame[['orders','lower95','upper95']])
st.dataframe(forecast_frame.style.format('{:,.0f}'),use_container_width=True)
st.subheader('Do night users also order by day?')
with open(R/'results.json',encoding='utf-8') as fp: cohorts=json.load(fp)['day_orders_by_night_cohort']
st.dataframe(pd.DataFrame(cohorts).T.rename_axis('customer cohort').reset_index().style.format({'mean_day_orders_per_customer':'{:.2f}','share_with_day_order':'{:.1%}'}),use_container_width=True)
st.subheader('Order detail')
st.dataframe(f[['order_id','ts_ist','city_clean','band','gmv','discount','net_revenue','rider_cost','packaging','store_cost','margin','experiment_group']].head(500),use_container_width=True)
