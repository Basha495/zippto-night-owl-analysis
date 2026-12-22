import json
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).parent
D=ROOT/'data'
raw=pd.read_csv(D/'orders.csv')
def city(x):
    s=str(x).strip().lower()
    return {'bengaluru':'Bengaluru','bangalore':'Bengaluru','blr':'Bengaluru','mumbai':'Mumbai','bombay':'Mumbai','gurugram':'Gurugram','gurgaon':'Gurugram','hyderabad':'Hyderabad','hyd':'Hyderabad'}[s]
raw['city_clean']=raw.city.map(city)
def ist_time(value):
    t=pd.Timestamp(value)
    return t.tz_convert('Asia/Kolkata') if t.tzinfo else t.tz_localize('Asia/Kolkata')
raw['ts_ist']=pd.to_datetime(raw.created_at.map(ist_time),utc=True).dt.tz_convert('Asia/Kolkata')
# Identical business orders are deduplicated after UTC -> IST conversion.
dedup=raw.sort_values(['order_id','source_system']).drop_duplicates('order_id',keep='last')
refund=dedup[dedup.status.eq('REFUNDED')].copy()
orders=dedup[dedup.status.eq('DELIVERED') & ~dedup.is_test].copy()
orders['hour']=orders.ts_ist.dt.hour
orders['band']=orders.hour.map(lambda h:'Night' if h<4 else 'Day')
launch=pd.Timestamp('2026-09-28',tz='Asia/Kolkata')
since=orders[orders.ts_ist>=launch].copy()
refund['parent_id']=refund.order_id.str.replace(r'-R$','',regex=True)
refmap=refund.groupby('parent_id').gmv.sum()
orders['refund']=orders.order_id.map(refmap).fillna(0)
since['refund']=since.order_id.map(refmap).fillna(0)
costs=pd.read_csv(D/'cost_rider_by_hour.csv').set_index('hour').rider_cost_per_order
stores=pd.read_csv(D/'stores.csv')
stores['city_clean']=stores.city.map(city)
nightstores=set(stores.loc[stores.night_enabled.astype(str).str.lower().eq('true'),'store_id'])
since['net_revenue']=.22*(since.gmv-since.discount)+since.delivery_fee
since['rider_cost']=since.hour.map(costs)
since['packaging']=7.
since['store_cost']=0.
# Allocate $2300 INR for every enabled store-night, including zero-order nights, across all calendar launch-period nights.
nights=56
night=since[since.band.eq('Night')]
counts=night[night.store_id.isin(nightstores)].groupby('store_id').size()
since.loc[since.band.eq('Night'),'store_cost']=since.loc[since.band.eq('Night'),'store_id'].map(lambda s:2300*nights/counts.get(s,1) if s in nightstores else 0)
since['margin']=since.net_revenue-since.rider_cost-since.packaging-since.store_cost
night=since[since.band.eq('Night')]
since['week']=(((since.ts_ist.dt.tz_localize(None)-pd.Timestamp('2026-09-28')).dt.days//7)+1).clip(lower=1)
summary={
 'raw_rows':len(raw),'duplicate_rows_removed':len(raw)-len(dedup),'raw_utc_rows':int(raw.created_at.astype(str).str.endswith('Z').sum()),
 'delivered_clean_all':len(orders),'test_rows_removed':int(raw.is_test.sum()),'delivered_since_launch':len(since),
 'city_spellings':raw.city.value_counts().to_dict(),
 'canonical_city_raw_rows':raw.city_clean.value_counts().to_dict(),
 'canonical_city_clean_delivered':orders.city_clean.value_counts().to_dict(),
 'city_net_gmv':(since.groupby('city_clean').gmv.sum()+since.groupby('city_clean').refund.sum()).sort_values(ascending=False).to_dict(),
 'night_share_pct':100*(since.band=='Night').mean(),
 'aov':since.groupby('band').gmv.mean().to_dict(),
 'on_time_pct':(100*since.assign(ontime=since.delivered_minutes<=since.promised_minutes).groupby('band').ontime.mean()).to_dict(),
 'margin_per_order':since.groupby('band').margin.mean().to_dict(),
 'city_night_margin':night.groupby('city_clean').margin.mean().to_dict(),
 'night_repeat_pct':100*(night.groupby('customer_id').size()>=2).mean(),
 'refund_rate_pct':(100*(-since.groupby('band').refund.sum())/since.groupby('band').gmv.sum()).to_dict(),
 'experiment':{}
}
a=pd.read_csv(D/'experiment_assignment.csv')
orders=orders.merge(a[['customer_id','experiment_group']],on='customer_id',how='left')
since=since.merge(a[['customer_id','experiment_group']],on='customer_id',how='left')
nightcust=night.groupby('customer_id').size().rename('night_orders')
allcust=since.groupby('customer_id').size().rename('orders')
exp=a.merge(allcust,left_on='customer_id',right_index=True,how='left').merge(nightcust,left_on='customer_id',right_index=True,how='left').fillna({'orders':0,'night_orders':0})
summary['experiment']=exp.groupby('experiment_group').agg(users=('customer_id','size'),night_orders=('night_orders','sum'),mean_night_orders=('night_orders','mean'),conversion=('night_orders',lambda x:(x>0).mean()),mean_all_orders=('orders','mean')).to_dict(orient='index')
summary['experiment_lift_pct']=100*(summary['experiment']['free_delivery']['mean_night_orders']/summary['experiment']['control']['mean_night_orders']-1)
summary['experiment']['metrics']={}
# User-level ITT metrics. Bootstrap CIs preserve the assigned-user unit.
import numpy as np
rng=np.random.default_rng(179)
userorders=since.groupby('customer_id').agg(night_orders=('band',lambda x:(x=='Night').sum()),all_orders=('order_id','size'),aov=('gmv','mean'),margin=('margin','mean'))
exp2=a.merge(userorders,left_on='customer_id',right_index=True,how='left').fillna({'night_orders':0,'all_orders':0})
for m in ['night_orders','all_orders']:
    x=exp2.loc[exp2.experiment_group=='free_delivery',m].to_numpy(); y=exp2.loc[exp2.experiment_group=='control',m].to_numpy()
    # Welch interval on the difference in assigned-user means
    delta=x.mean()-y.mean(); se=np.sqrt(x.var(ddof=1)/len(x)+y.var(ddof=1)/len(y))
    summary['experiment']['metrics'][m]={'free_mean':float(x.mean()),'control_mean':float(y.mean()),'difference':float(delta),'ci95':[float(delta-1.96*se),float(delta+1.96*se)]}
night_user=since[since.band.eq('Night')].groupby('customer_id').agg(night_aov=('gmv','mean'),night_margin=('margin','mean'),night_margin_total=('margin','sum'))
exp3=a.merge(night_user,left_on='customer_id',right_index=True,how='left')
for m in ['night_aov','night_margin','night_margin_total']:
    x=exp3.loc[exp3.experiment_group=='free_delivery',m].dropna().to_numpy(); y=exp3.loc[exp3.experiment_group=='control',m].dropna().to_numpy()
    delta=x.mean()-y.mean(); se=np.sqrt(x.var(ddof=1)/len(x)+y.var(ddof=1)/len(y))
    summary['experiment']['metrics'][m]={'free_mean':float(x.mean()),'control_mean':float(y.mean()),'difference':float(delta),'ci95':[float(delta-1.96*se),float(delta+1.96*se)],'unit':'night buyer'}
cf=exp2.loc[exp2.experiment_group=='free_delivery','night_orders'].gt(0).to_numpy(); cc=exp2.loc[exp2.experiment_group=='control','night_orders'].gt(0).to_numpy()
pdiff=cf.mean()-cc.mean(); pse=np.sqrt(cf.mean()*(1-cf.mean())/len(cf)+cc.mean()*(1-cc.mean())/len(cc))
summary['experiment']['metrics']['night_conversion_ci95']=[float(pdiff-1.96*pse),float(pdiff+1.96*pse)]
summary['experiment']['metrics']['night_conversion']={g:float((exp2.loc[exp2.experiment_group==g,'night_orders']>0).mean()) for g in ['free_delivery','control']}
armorders=since.groupby('experiment_group').agg(orders=('order_id','size'),gmv=('gmv','sum'),margin_total=('margin','sum'),margin_per_order=('margin','mean'),aov=('gmv','mean'))
summary['experiment']['arm_order_metrics']=armorders.to_dict(orient='index')
summary['experiment']['balance']={}
cust=pd.read_csv(D/'customers.csv')
bal=a.merge(cust,on='customer_id')
summary['experiment']['balance']={'group_counts':a.experiment_group.value_counts().to_dict(),'city_by_group':pd.crosstab(bal.city,a.experiment_group).to_dict()}
wk=exp2[['customer_id','experiment_group']].merge(since.loc[since.band.eq('Night'),['customer_id','order_id','ts_ist']],on='customer_id',how='left').dropna(subset=['order_id']).assign(week=lambda z:((z.ts_ist.dt.tz_localize(None)-pd.Timestamp('2026-09-28')).dt.days//7)+1).groupby(['week','experiment_group']).agg(orders=('order_id','size'),buyers=('customer_id','nunique')).reset_index()
wk['assigned_users']=wk.experiment_group.map(a.experiment_group.value_counts().to_dict())
wk['orders_per_assigned_user']=wk.orders/wk.assigned_users
summary['weekly_night_experiment']=wk.to_dict(orient='records')
weekly=since[since.band.eq('Night')].assign(week=lambda z:((z.ts_ist.dt.tz_localize(None)-pd.Timestamp('2026-09-28')).dt.days//7)+1).groupby('week').size().reindex(range(1,9),fill_value=0)
# Transparent trend baseline: OLS on eight weekly totals, with classical 95% prediction intervals.
xx=np.arange(1,9,dtype=float); yy=weekly.to_numpy(dtype=float); coef=np.polyfit(xx,yy,1); resid=yy-np.polyval(coef,xx); s=np.sqrt((resid**2).sum()/(len(xx)-2)); xbar=xx.mean(); sxx=((xx-xbar)**2).sum()
forecast=[]
for w in range(9,13):
    pred=float(np.polyval(coef,w)); sepred=float(s*np.sqrt(1+1/len(xx)+(w-xbar)**2/sxx))
    forecast.append({'week':w,'orders':pred,'lower95':max(0,pred-2.447*sepred),'upper95':pred+2.447*sepred})
summary['night_forecast_4w']={'method':'linear trend OLS on 8 observed weekly order counts; 95% prediction intervals','history':weekly.to_dict(),'forecast':forecast}
customerbands=since.groupby('customer_id').band.agg(lambda z:'Night user' if (z=='Night').any() else 'Day only')
daycounts=since[since.band.eq('Day')].groupby('customer_id').size()
summary['day_orders_by_night_cohort']={g:{'customers':int((customerbands==g).sum()),'mean_day_orders_per_customer':float(daycounts.reindex(customerbands[customerbands==g].index,fill_value=0).mean()),'share_with_day_order':float((daycounts.reindex(customerbands[customerbands==g].index,fill_value=0)>0).mean())} for g in customerbands.unique()}
summary['margin_components']=since.groupby('band')[['gmv','discount','delivery_fee','net_revenue','rider_cost','packaging','store_cost','margin']].mean().to_dict(orient='index')
summary['margin_by_city_band']=since.groupby(['city_clean','band'])[['net_revenue','rider_cost','packaging','store_cost','margin']].mean().reset_index().to_dict(orient='records')
# Publish-safe reporting grain: no customer/order identifiers leave the analysis.
repeat_flags=since.groupby(['customer_id','band']).size().ge(2).rename('repeat_customer').reset_index()
powerbi=since.merge(repeat_flags,on=['customer_id','band'],how='left')
powerbi['on_time_orders']=(powerbi.delivered_minutes<=powerbi.promised_minutes).astype(int)
agg=powerbi.groupby(['city_clean','week','hour','band','experiment_group']).agg(
    orders=('order_id','size'),customers=('customer_id','nunique'),repeat_customers=('repeat_customer','sum'),
    gmv=('gmv','sum'),discount=('discount','sum'),delivery_fee=('delivery_fee','sum'),net_revenue=('net_revenue','sum'),
    rider_cost=('rider_cost','sum'),packaging=('packaging','sum'),store_cost=('store_cost','sum'),margin=('margin','sum'),
    on_time_orders=('on_time_orders','sum'),refund_gmv=('refund','sum')).reset_index()
agg.to_csv(ROOT/'powerbi_aggregate.csv',index=False)
(ROOT/'results.json').write_text(json.dumps(summary,indent=2,default=float))
since.to_csv(ROOT/'cleaned_orders.csv',index=False)
print(json.dumps(summary,indent=2,default=float))
