"""Catalogue-only dependency for the navigation app: no station/site calibration data."""
import csv
from pathlib import Path
from functools import lru_cache
import numpy as np


@lru_cache(maxsize=1)
def load_catalogue():
    path=Path(__file__).resolve().parents[1]/'data/catalogs/hipparcos_full.tsv'
    with path.open(encoding='utf-8-sig') as f:lines=[r for r in f if r.strip() and not r.startswith('#')]
    stars=[]
    for row in csv.DictReader(lines,delimiter='\t'):
        try:
            v=[int(row['HIP'])]+[float(row[k]) for k in ['RAICRS','DEICRS','Vmag','pmRA','pmDE']]
            if all(np.isfinite(x) for x in v):stars.append(v)
        except (ValueError,KeyError):continue
    if len(stars)<100000:raise ValueError('Звёздный каталог неполон')
    return np.asarray(stars,float)
