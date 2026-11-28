import sys; sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant')
from bot.features import *
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
df=gate_frame(H); print(df.shape); print(df[['solar_da','wind_da','load_da','solar_rev','wind_rev','load_rev','gas_px','coal_px','co2_px']].describe().T)
# check latest run equals outlook
print('l1 == outlook max abs diff', (df.wind_forecaster_1_l1-df.wind_forecaster_1).abs().max())
df.to_parquet('/tmp/sfd/gate.parquet')
