import pandas as pd, glob, os
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
def load(cat):
    fs=sorted(glob.glob(f'{H}/{cat}/*.parquet'))
    return pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
