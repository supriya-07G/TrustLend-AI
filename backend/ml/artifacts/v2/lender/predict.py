import numpy as np
import pandas as pd
import json, hashlib
from scipy.special import logit
from pathlib import Path

def transform(frame):
    x=frame.apply(pd.to_numeric,errors='coerce').copy()
    if 'AMT_INCOME_TOTAL' in x:
        x['DAYS_EMPLOYED']=x.DAYS_EMPLOYED.where(x.DAYS_EMPLOYED<=0)
        for c in ['AMT_INCOME_TOTAL','AMT_CREDIT','AMT_ANNUITY','AMT_GOODS_PRICE']:
            x[c]=x[c].where(x[c]>0)
        x['credit_income']=x.AMT_CREDIT/x.AMT_INCOME_TOTAL
        x['annuity_income']=x.AMT_ANNUITY/x.AMT_INCOME_TOTAL
        x['credit_goods']=x.AMT_CREDIT/x.AMT_GOODS_PRICE
    else:
        a=x.ASSET.where(x.ASSET>0)
        x=pd.DataFrame({'log_assets':np.log(a),'equity_assets':x.EQTOT/a,'liabilities_assets':x.LIAB/a,'deposits_assets':x.DEP/a,'income_assets':x.NETINC/a*4/x.report_quarter,'cash_assets':x.CHBAL/a,'loans_deposits':x.LNLSNET/x.DEP.where(x.DEP>0),'noncurrent_assets':x.NAASSET/a,'core_deposits':x.COREDEP/x.DEP.where(x.DEP>0),'roa':x.ROA,'roe':x.ROE,'nim':x.NIMY,'asset_growth_yoy':x.asset_growth_yoy,'deposit_growth_yoy':x.deposit_growth_yoy})
    if 'ASSET' in frame:
        for k in ['equity_ratio_change','cash_ratio_change','roa_change','deposit_growth_qoq']:
            x[k]=pd.to_numeric(frame[k],errors='coerce')
    return x.replace([np.inf,-np.inf],np.nan)

def probability(bundle, x):
    if 'portable' in bundle:
        a=x[bundle['features']].to_numpy(dtype=float); a=np.where(np.isnan(a),bundle['median'],a); a=(a-bundle['mean'])/bundle['scale']
        if bundle['name']=='LightGBM': p=bundle['native'].predict(a)
        elif bundle['name']=='XGBoost':
            import xgboost as xgb
            p=bundle['native'].predict(xgb.DMatrix(a))
        else: p=1/(1+np.exp(-np.clip(a@np.asarray(bundle['coef'])+bundle['intercept'],-700,700)))
        if bundle['calibrator'] is not None:
            z=logit(np.clip(p,1e-6,1-1e-6))*bundle['calibrator'][0]+bundle['calibrator'][1]; p=1/(1+np.exp(-np.clip(z,-700,700)))
        return p
    p=bundle['model'].predict_proba(x[bundle['features']])[:,1]
    if bundle['calibrator'] is not None:
        p=bundle['calibrator'].predict_proba(logit(np.clip(p,1e-6,1-1e-6)).reshape(-1,1))[:,1]
    return p

def predict(data, bundle):
    data=dict(data)
    optional=['equity_ratio_change','cash_ratio_change','roa_change','deposit_growth_qoq']
    for k in optional: data.setdefault(k,None)
    missing=[k for k in bundle['raw_fields'] if k not in data]
    if missing: raise ValueError('Missing fields: '+', '.join(missing))
    for k in bundle['raw_fields']:
        v=data[k]
        if v is not None and (isinstance(v,bool) or not isinstance(v,(int,float)) or not np.isfinite(v)): raise ValueError('Invalid numeric field: '+k)
    required=['AMT_INCOME_TOTAL','AMT_CREDIT','AMT_ANNUITY'] if bundle['kind']=='borrower' else ['ASSET','LIAB','DEP','EQTOT','NETINC']
    if any(data[k] is None for k in required): raise ValueError('Required financial values missing')
    if bundle['kind']=='borrower' and any(data[k]<=0 for k in required): raise ValueError('Amounts must be positive')
    if bundle['kind']=='lender' and (data['ASSET']<=0 or data['DEP']<0 or data['LIAB']<0): raise ValueError('Invalid balance sheet amounts')
    for k in ['late_payment_ratio','bureau_delinquent_month_ratio','previous_refusal_ratio']:
        if data.get(k) is not None and not 0<=data[k]<=1: raise ValueError('Invalid ratio: '+k)
    for k in ['prior_credit_count','paid_installment_count','active_credit_count','max_overdue_days','mean_payment_delay']:
        if data.get(k) is not None and data[k]<0: raise ValueError('Negative history: '+k)
    if data['report_quarter'] not in [1,2,3,4]: raise ValueError('Invalid reporting quarter')
    for k in ['CHBAL','LNLSNET','NAASSET','COREDEP']:
        if data.get(k) is not None and data[k]<0: raise ValueError('Negative balance: '+k)
    x=transform(pd.DataFrame([{k:data[k] for k in bundle['raw_fields']}]))
    p=float(probability(bundle,x)[0]); lo,hi=bundle['thresholds']
    # Baseline replacement sensitivity, not SHAP or causal attribution.
    factors=[]
    for k in bundle['features']:
        if bundle['baseline'][k] is None: continue
        alt=x.copy(); alt[k]=bundle['baseline'][k]
        delta=p-float(probability(bundle,alt)[0]); factors.append({'feature':k,'contribution':delta,'direction':'increases' if delta>0 else 'decreases' if delta<0 else 'neutral'})
    factors.sort(key=lambda z:abs(z['contribution']),reverse=True)
    return {'assessment_type':bundle['kind'],'risk_score':p,'risk_category':'HIGH' if p>=hi else 'MEDIUM' if p>=lo else 'LOW','model_name':bundle['name'],'model_version':'2.0','review_threshold':bundle.get('review_threshold'),'review_flag':p>=bundle.get('review_threshold',lo),'calibrated':bundle['calibrator'] is not None,'top_factors':factors[:5],'explanation':'Baseline replacement sensitivity; not causal or SHAP.','human_review_required':True,'disclaimer':'Hackathon demo only; not validated for Indian lending or official credit score.'}

def load_model(path):
    path=Path(path)
    if path.suffix=='.json':
        b=json.loads(path.read_text()); native=path.parent/b.get('native_file','unused')
        if b['name']!='LogisticRegression':
            if hashlib.sha256(native.read_bytes()).hexdigest()!=b['native_sha256']: raise ValueError('Native checksum mismatch')
            if b['name']=='LightGBM':
                import lightgbm as lgb
                b['native']=lgb.Booster(model_file=str(native))
            else:
                import xgboost as xgb
                b['native']=xgb.Booster(params={'nthread':2}); b['native'].load_model(str(native))
        return b
    import joblib
    return joblib.load(path)
