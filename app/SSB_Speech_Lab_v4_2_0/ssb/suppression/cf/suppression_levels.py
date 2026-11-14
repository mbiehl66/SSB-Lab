"""Experimental ten-step HF voice suppression presets, v3.14.
Old v3.13 levels 1–2 removed, original 10/25/50 retained at level 4.
No objective intelligibility optimum is asserted. Time gate remains independent.
"""
from __future__ import annotations
ORDER=('multi','mask','spectral')
LEVELS={
 1:dict(multi=0.02,mask=0.18,spectral=0.28),
 2:dict(multi=0.04,mask=0.20,spectral=0.34),
 3:dict(multi=0.06,mask=0.22,spectral=0.39),
 4:dict(multi=0.10,mask=0.25,spectral=0.50),
 5:dict(multi=0.10,mask=0.30,spectral=0.54),
 6:dict(multi=0.10,mask=0.34,spectral=0.58),
 7:dict(multi=0.10,mask=0.42,spectral=0.67),
 8:dict(multi=0.13,mask=0.51,spectral=0.77),
 9:dict(multi=0.16,mask=0.60,spectral=0.87),
 10:dict(multi=0.28,mask=0.60,spectral=0.95),
}
def get_level(n):
 if type(n) is not int or n not in LEVELS:
  raise ValueError('Suppression level must be an integer from 1 to 10')
 return dict(LEVELS[n])
