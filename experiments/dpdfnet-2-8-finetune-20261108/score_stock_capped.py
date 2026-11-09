"""Apply preregistered ceilings to an already-generated stock DPDF-2 baseline.
Requires previously generated matched inference WAVs; this does not train.
"""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
import soundfile as sf
from suppression_policy import ceiling_db, suppression_floor


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--stock-dir',type=Path,required=True)
    p.add_argument('--out-dir',type=Path,required=True)
    a=p.parse_args();rows=json.loads(a.manifest.read_text())['rows']
    a.out_dir.mkdir(parents=True,exist_ok=True)
    out=[]
    for index,row in enumerate(rows,1):
        raw,sr=sf.read(a.manifest.parent/row['input'],dtype='float32')
        stock,rate=sf.read(a.stock_dir/row['input'],dtype='float32')
        if sr!=rate or sr!=8000 or len(raw)!=len(stock):raise ValueError('Mismatched stock baseline audio')
        cap=ceiling_db(row['snr_db'])
        y=suppression_floor(raw,stock,cap)
        sf.write(a.out_dir/row['input'],y,sr,subtype='FLOAT')
        out.append({'name':row['name'],'speaker':row['speaker'],'snr_db':row['snr_db'],'cap_db':cap})
        print(index,len(rows),row['input'],cap,flush=True)
    (a.out_dir/'cap_manifest.json').write_text(json.dumps(out,indent=2))

if __name__=='__main__':main()