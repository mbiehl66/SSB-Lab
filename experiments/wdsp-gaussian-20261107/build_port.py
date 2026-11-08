from pathlib import Path
import re
base=Path('/mnt/data/wdsp_eval'); src=base/'src'; dest=base/'linux';dest.mkdir(exist_ok=True)
for name in ['nnet.c','nnet.h','nnio.c','nnio.h','nnet_profile.h']:
 (dest/name).write_bytes((src/name).read_bytes())
s=(src/'nnr.c').read_text(); cut=re.search(r'\nvoid\s+setNNRbypassRun\s*\(',s).start(); (dest/'nnr.c').write_text(s[:cut]+'\n')
(dest/'nnr.h').write_bytes((src/'nnr.h').read_bytes())
(dest/'model_stubs.c').write_text('''\nconst unsigned char nnr_model_0_data[]={0};const unsigned int nnr_model_0_size=0;\nconst unsigned char nnr_model_1_data[]={0};const unsigned int nnr_model_1_size=0;\nconst unsigned char nnr_model_2_data[]={0};const unsigned int nnr_model_2_size=0;\nconst unsigned char nnr_model_3_data[]={0};const unsigned int nnr_model_3_size=0;\n''')
(dest/'comm.h').write_text('''#ifndef COMM_PORT_H\n#define COMM_PORT_H\n#define _GNU_SOURCE\n#include <stddef.h>\n#include <stdint.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include <math.h>\n#include <time.h>\n#include <limits.h>\n#define PORT\n#define __declspec(X)\n#define _aligned_free(X) free(X)\n#define malloc0(X) calloc(1,(X))\n#define dprintf(...) fprintf(stderr,__VA_ARGS__)\ntypedef double complex[2];\ntypedef void* fftw_plan;\ntypedef double fftw_complex[2];\nextern fftw_plan fftw_plan_dft_r2c_1d(int n,double*,fftw_complex*,unsigned);\nextern fftw_plan fftw_plan_dft_c2r_1d(int n,fftw_complex*,double*,unsigned);\nextern void fftw_execute(fftw_plan);\nextern void fftw_destroy_plan(fftw_plan);\n#define FFTW_PATIENT 32\n#endif\n''')
# Output exact model binary as stored in source, to avoid compiling 50MB of C literal arrays.
for i in (0,1):
 path=src/f'nnr_model_{i}.c';txt=path.read_text(); m=re.search(r'const unsigned char nnr_model_\d_data\[\] = \{(.*?)\};',txt,re.S);assert m; vals=re.findall(r'0x([a-fA-F0-9]{2})',m.group(1));raw=bytes(int(a,16) for a in vals);out=dest/f'wdsp_nnr_{i}.bin';out.write_bytes(raw);print(i,len(raw),raw[:16],out)