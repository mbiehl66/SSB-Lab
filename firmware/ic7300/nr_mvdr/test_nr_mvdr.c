#include "nr_mvdr.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
int main(void){
    nr_mvdr_state s,copy; nr_complex in[NR_BINS],out[NR_BINS];
    nr_mvdr_init(&s);
    const float expected[15]={.280f,.494f,.694f,.873f,1.037f,1.195f,1.350f,1.500f,1.639f,1.772f,1.903f,2.030f,2.149f,2.258f,2.360f};
    for(unsigned l=1;l<=15;l++)assert(nr_mvdr_exponent(l)==expected[l-1]);
    assert(nr_mvdr_exponent(0)==0.f && nr_mvdr_exponent(16)==0.f);
    for(unsigned l=2;l<=15;l++)assert(nr_mvdr_exponent(l)>nr_mvdr_exponent(l-1));
    for(unsigned t=0;t<1000;t++){
        for(unsigned k=0;k<NR_BINS;k++){in[k].r=.002f*sinf(.12f*k+.09f*t);in[k].i=.001f*cosf(.17f*k-.08f*t);}
        unsigned level=t%16;copy=s;assert(nr_mvdr_frame(&s,in,out,level)==0);
        if(!level)assert(memcmp(in,out,sizeof(in))==0);
        for(unsigned k=0;k<NR_BINS;k++)assert(isfinite(out[k].r)&&isfinite(out[k].i));
        assert(nr_mvdr_frame(&copy,in,in,level)==0);assert(memcmp(in,out,sizeof(in))==0);
    }
    copy=s;assert(nr_mvdr_frame(&s,in,out,16)==-1);assert(memcmp(&s,&copy,sizeof(s))==0);
    nr_mvdr_init(&s);memset(in,0,sizeof(in));
    for(unsigned t=0;t<800;t++){assert(nr_mvdr_frame(&s,in,out,15)==0);assert(memcmp(in,out,sizeof(in))==0);}
    printf("PASS: dial, in-place, off, invalid level and silence; state bytes=%zu\n",sizeof(s));return 0;
}
