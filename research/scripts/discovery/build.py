import sys; sys.path.insert(0,'/tmp/sfd'); from load import *
import pandas as pd, numpy as np
c=load('day_ahead_curves')
g=c.groupby('delivery_utc')
def at(mask,col):
    return c[mask].groupby('delivery_utc')[col].max()
f=pd.DataFrame({
 'sup_le0': c[c.price_eur_mwh<=0].groupby('delivery_utc').cumulative_supply_mw.max(),
 'sup_le20': c[c.price_eur_mwh<=20].groupby('delivery_utc').cumulative_supply_mw.max(),
 'sup_max': g.cumulative_supply_mw.max(),
 'dem_max': g.cumulative_demand_mw.max(),
 'dem_min': g.cumulative_demand_mw.min(),
 'pmin': g.price_eur_mwh.min(),'pmax': g.price_eur_mwh.max(),'nrows':g.size()})
f.to_parquet('/tmp/sfd/curvefeat.parquet')
print(f.describe().T)
