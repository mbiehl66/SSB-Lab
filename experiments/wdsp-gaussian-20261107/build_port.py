from pathlib import Path
import re
base=Path(__file__).resolve().parent
src=base/'src'; dest=base/'linux'; dest.mkdir(exist_ok=True)
# Locate the exact user-supplied WDSP archive. Extract only required files,
# avoiding huge irrelevant Windows binaries and build products.
archive=next((p for p in (base/'OpenHPSDR-wdsp-master.zip',base.parent/'OpenHPSDR-wdsp-master.zip') if p.exists()),None)
if archive is not None:
 from zipfile import ZipFile
 src.mkdir(exist_ok=True)
 with ZipFile(archive) as z:
  for name in ('nnet.c','nnet.h','nnio.c','nnio.h','nnr.c','nnr.h','nnet_profile.h','nnr_model_0.c','nnr_model_1.c'):
   target=src/name
   if not target.exists():
    payload=z.read('OpenHPSDR-wdsp-master/wdsp 2.11/Source/'+name)
    target.write_bytes(payload)
assert (src/'nnr_model_0.c').exists() and (src/'nnr_model_1.c').exists(), 'WDSP model source unavailable; supply OpenHPSDR-wdsp-master.zip'

for name in ['nnet.c','nnet.h','nnio.c','nnio.h','nnet_profile.h']:
 (dest/name).write_bytes((src/name).read_bytes())
s=(src/'nnr.c').read_text(); cut=re.search(r'\nvoid\s+setNNRbypassRun\s*\(',s).start(); (dest/'nnr.c').write_text(s[:cut]+'\n'+'''\n/* Test-only identity-mode adapter; never enabled during WER processing. */\nvoid wdsp_set_identity_nnr(NNR a, int enabled) {\n  for (int k=0;k<NNET_NSLOTS;k++) if(a->nets[k]) setMode_nnet(a->nets[k],enabled?NNET_MODE_IDENTITY:NNET_MODE_NETWORK);\n  nnr_reset_state(a);\n}\n/* Test-only parameter adapter. Mirrors WDSP's own setter functions on the same\n   NNET objects; never modifies trained weights. Negative sentinels skip an axis. */\nvoid wdsp_set_params_nnr(NNR a, double floor_db, double att_ms, double rel_ms,\n                         double tau, double alpha, double knee_db) {\n  for (int k=0;k<NNET_NSLOTS;k++) if(a->nets[k]) {\n    if (floor_db > -900.0) setFloor_nnet(a->nets[k], floor_db);\n    if (att_ms >= 0.0 && rel_ms >= 0.0) setSmooth_nnet(a->nets[k], att_ms, rel_ms);\n    if (tau > 0.0) setTau_nnet(a->nets[k], tau);\n    if (alpha >= 0.0) setAlpha_nnet(a->nets[k], alpha);\n    if (knee_db >= 0.0) setKnee_nnet(a->nets[k], knee_db);\n  }\n  if (floor_db > -900.0) a->mask_floor = floor_db;\n}\n''')
(dest/'nnr.h').write_bytes((src/'nnr.h').read_bytes())
(dest/'model_stubs.c').write_text('''\nconst unsigned char nnr_model_0_data[]={0};const unsigned int nnr_model_0_size=0;\nconst unsigned char nnr_model_1_data[]={0};const unsigned int nnr_model_1_size=0;\nconst unsigned char nnr_model_2_data[]={0};const unsigned int nnr_model_2_size=0;\nconst unsigned char nnr_model_3_data[]={0};const unsigned int nnr_model_3_size=0;\n''')
(dest/'comm.h').write_text('''#ifndef COMM_PORT_H\n#define COMM_PORT_H\n#define _GNU_SOURCE\n#include <stddef.h>\n#include <stdint.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include <math.h>\n#include <time.h>\n#include <limits.h>\n#define PORT\n#define __declspec(X)\n#define _aligned_free(X) free(X)\n#define malloc0(X) calloc(1,(X))\n#define dprintf(...) fprintf(stderr,__VA_ARGS__)\ntypedef double complex[2];\ntypedef void* fftw_plan;\ntypedef double fftw_complex[2];\nextern fftw_plan fftw_plan_dft_r2c_1d(int n,double*,fftw_complex*,unsigned);\nextern fftw_plan fftw_plan_dft_c2r_1d(int n,fftw_complex*,double*,unsigned);\nextern void fftw_execute(fftw_plan);\nextern void fftw_destroy_plan(fftw_plan);\n#define FFTW_PATIENT 32\nstruct _nnr;\nextern int setModel_nnr(struct _nnr*, int);\n#endif\n''')
# Output exact model binary as stored in source, to avoid compiling 50MB of C literal arrays.
for i in (0,1):
 path=src/f'nnr_model_{i}.c';txt=path.read_text(); m=re.search(r'const unsigned char nnr_model_\d_data\[\] = \{(.*?)\};',txt,re.S);assert m; vals=re.findall(r'0x([a-fA-F0-9]{2})',m.group(1));raw=bytes(int(a,16) for a in vals);out=dest/f'wdsp_nnr_{i}.bin';out.write_bytes(raw);print(i,len(raw),raw[:16],out)