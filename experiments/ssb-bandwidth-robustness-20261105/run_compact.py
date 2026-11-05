#!/usr/bin/env python3
"""Constrained, predeclared conventional-filter sweep using run_dpdf_asr.py.

Develop at 2.7 kHz only; freeze before validation. The 5 retained profiles
include 0/0/0, low-mask/spectral variants, previous 5/15/25 and 5/30/65.
"""
import run_dpdf_asr as r
r.PROFILES = {k:v for k,v in r.PROFILES.items() if k in
 ['000','L00535','L01045','L51525','STRONG53065']}
r.main()
