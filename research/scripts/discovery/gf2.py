import sys; sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant')
import pandas as pd, numpy as np
from bot.features import *
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
df=gate_frame(H); old=pd.read_parquet('/tmp/sfd/gate3.parquet') if False else None
g2=pd.read_parquet('/tmp/sfd/gate2.parquet')
x=df.returning_outage_mw.reindex(g2.index)
print(df.returning_outage_mw.describe()); print('corr with post_gate', np.corrcoef(x,g2.post_gate_notices)[0,1])
df.to_parquet('/tmp/sfd/gate.parquet')
