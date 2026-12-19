#include "nr_mvdr.h"
#include <math.h>
#include <string.h>
/* Manual NR 1..15: target SNR +14 to -14 dB in 2 dB steps.
   NR8 = 0 dB. Targets are calibration labels, not switching thresholds. */
static const float exponents[15]={0.280f,0.494f,0.694f,0.873f,1.037f,1.195f,1.350f,1.500f,1.639f,1.772f,1.903f,2.030f,2.149f,2.258f,2.360f};
static float clamp(float x,float l,float h){return fminf(fmaxf(x,l),h);}
static nr_complex mul(nr_complex a,nr_complex b){return (nr_complex){a.r*b.r-a.i*b.i,a.r*b.i+a.i*b.r};}
static nr_complex cconj(nr_complex a){return (nr_complex){a.r,-a.i};}
static nr_complex scale(nr_complex a,float v){return (nr_complex){a.r*v,a.i*v};}
static nr_complex add(nr_complex a,nr_complex b){return (nr_complex){a.r+b.r,a.i+b.i};}
static float power(nr_complex a){return a.r*a.r+a.i*a.i;}
static float magnitude(nr_complex a){return sqrtf(power(a));}
static float dot(nr_complex a,nr_complex b){return a.r*b.r+a.i*b.i;}
static float mean3(const float *p,unsigned k){unsigned lo=k?k-1:0,hi=k+1<NR_BINS?k+1:NR_BINS-1;return (p[lo]+p[k]+p[hi])/3.f;}
void nr_mvdr_init(nr_mvdr_state *s){memset(s,0,sizeof(*s));}
float nr_mvdr_exponent(unsigned level){return level>=1&&level<=15?exponents[level-1]:0.f;}
int nr_mvdr_frame(nr_mvdr_state *s,const nr_complex in[NR_BINS],nr_complex out[NR_BINS],unsigned level){
    if(level>15)return -1;
    const float alpha=.7165313106f; /* exp(-8/24) */
    const unsigned t=s->frames,slot=t%NR_HISTORY,slot2=(t+2)%NR_HISTORY;
    /* Six trailing one-second block means, minimum PSD, exactly as reconstructed reference. */
    if(s->in_block==NR_BLOCK){
        for(unsigned k=0;k<NR_BINS;k++)s->blocks[s->block_pos][k]=s->block[k]/NR_BLOCK;
        s->block_pos=(s->block_pos+1)%NR_BLOCKS;if(s->block_used<NR_BLOCKS)s->block_used++;
        memset(s->block,0,sizeof(s->block));s->in_block=0;
    }
    for(unsigned k=0;k<NR_BINS;k++){
        float p=power(in[k]);if(!t)s->initial[k]=p;s->block[k]+=p;
        s->power[k]=.85f*s->power[k]+.15f*p;
        float d=s->block_used?s->blocks[0][k]:s->initial[k];
        for(unsigned j=1;j<s->block_used;j++){d=fminf(d,s->blocks[j][k]);}s->floor[k]=fmaxf(d,1e-12f);
    }
    for(unsigned k=0;k<NR_BINS;k++){
        const nr_complex y=in[k], y1=t>=2?s->history[slot2][k]:(nr_complex){0,0},y2=t>=4?s->history[slot][k]:(nr_complex){0,0};
        s->history[slot][k]=y;
        s->c0[k]=alpha*s->c0[k]+(1-alpha)*power(y);
        s->c1[k]=add(scale(s->c1[k],alpha),scale(mul(y1,cconj(y)),1-alpha));
        s->c2[k]=add(scale(s->c2[k],alpha),scale(mul(y2,cconj(y)),1-alpha));
        float d=mean3(s->floor,k), p=mean3(s->power,k);
        float ev=1.f/(1.f+expf(-((10.f*log10f(fmaxf(p/d,1e-15f))-4.f)/2.f)));
        float target=level?fmaxf(.1f,powf(ev,exponents[level-1])):1.f;
        float g=s->gain[k]=.4f*s->gain[k]+.6f*target;
        if(!level){out[k]=y;continue;}
        if(t<4 || k<10 || k>99){out[k]=scale(y,g);continue;}
        float sign=(k&1)?-1.f:1.f, rho=sign/6.f;
        float sp=fmaxf(s->c0[k]-d,1e-12f),conf=clamp(sp/(d+1e-12f),0.f,1.f);
        nr_complex a=scale(add(s->c1[k],(nr_complex){-d*rho,0}),1.f/sp), b=scale(s->c2[k],1.f/sp);
        a=scale(a,conf*fminf(1.f,1.1f/fmaxf(magnitude(a),1e-12f)));b=scale(b,conf*fminf(1.f,1.1f/fmaxf(magnitude(b),1e-12f)));
        /* inverse of [[1.35,rho,0],[rho,1.35,rho],[0,rho,1.35]].
           Noise scale d cancels in normalized MVDR weights. */
        const float diag0=0.752385776753f, diag1=0.764030812765f, off=-0.094324791699f*sign, cross=0.011645036012f;
        nr_complex u0=add((nr_complex){diag0,0},add(scale(a,off),scale(b,cross)));
        nr_complex u1=add((nr_complex){off,0},add(scale(a,diag1),scale(b,off)));
        nr_complex u2=add((nr_complex){cross,0},add(scale(a,off),scale(b,diag0)));
        float den=fmaxf(u0.r+dot(a,u1)+dot(b,u2),1e-12f);
        nr_complex w0=scale(u0,g/den),w1=scale(u1,g/den),w2=scale(u2,g/den);
        w0.r=clamp(w0.r,0.f,1.5f);w0.i=clamp(w0.i,-.15f,.15f);
        float cap=fminf(1.f,.50f/fmaxf(magnitude(w1)+magnitude(w2),1e-12f));w1=scale(w1,cap);w2=scale(w2,cap);
        out[k]=scale(add(scale(y,g),add(mul(cconj(w0),y),add(mul(cconj(w1),y1),mul(cconj(w2),y2)))),.5f);
    }
    s->frames++;s->in_block++;return 0;
}
