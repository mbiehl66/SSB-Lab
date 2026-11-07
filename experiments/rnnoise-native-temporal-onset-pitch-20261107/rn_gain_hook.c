/* Experimental Xiph RNNoise native per-band gain interposition.
   Calls the original pretrained network unchanged via RTLD_NEXT.
   This is NOT retraining, and does not change app defaults.
   Build: cc -shared -fPIC -O2 -o librn_gain_hook.so rn_gain_hook.c -ldl -lm
   Preload: LD_PRELOAD=.../librn_gain_hook.so python ...
*/
#define _GNU_SOURCE
#include <dlfcn.h>
#include <math.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <stdint.h>

#define RN_BANDS 32
typedef void (*compute_t)(const void*, void*, float*, float*, const float*, int);
static compute_t original;
static float gain_power=1.f, always_floor=0.f, voice_floor=0.f, onset_floor=0.f;
static float voice_threshold=0.6f, onset_threshold=0.5f;
static int onset_frames=0;
static float pitch_strength=1.f;
/* Supplemental causal smoothing of neural gains, applied prior to pitch and
   stock fixed 0.6 release cap. 0 disables this additional smoother. */
static float temporal_release=0.f, prev_g[RN_BANDS];
static unsigned long smoothed_frames=0, onset_frames_affected=0;
static int onset_band_lo=3,onset_band_hi=17;
/* A causal-onset schedule supplied by a separate stock RNNoise diagnostic pass.
   The detector only uses past noisy-audio energy and native RNNoise VAD.
   The full two-pass benchmark is offline; production requires implementing
   that same causal detector within the native streaming process. */
static int schedule_mode=0, scheduled[16384], n_scheduled=0, next_scheduled=0;
static int frame_index=0;
static float prev_vad=0;
static int countdown=0;
static float last_max_floor=0;
static unsigned long modified_frames=0, triggered=0;

void rn_gain_set(float power,float floor_all,float floor_voice,float floor_onset,
                 float vad_limit,float onset_limit,int onset_duration){
  gain_power=power; always_floor=floor_all; voice_floor=floor_voice;
  onset_floor=floor_onset; voice_threshold=vad_limit; onset_threshold=onset_limit;
  onset_frames=onset_duration;
  prev_vad=0; countdown=0; last_max_floor=0;modified_frames=0;triggered=0;frame_index=0;next_scheduled=0;
  memset(prev_g,0,sizeof(prev_g)); smoothed_frames=0;onset_frames_affected=0;
}
void rn_pitch_set(float strength){pitch_strength=strength;}
void rn_schedule_set(const int *frames, int count){
  if(count<0 || count>16384)abort();
  n_scheduled=count;
  if(count>0 && frames)memcpy(scheduled,frames,count*sizeof(int));
  next_scheduled=0;frame_index=0;schedule_mode=1;
}
void rn_schedule_clear(void){schedule_mode=0;n_scheduled=0;next_scheduled=0;frame_index=0;}
void rn_temporal_set(float release){temporal_release=release;memset(prev_g,0,sizeof(prev_g));smoothed_frames=0;onset_frames_affected=0;}
void rn_temporal_stats(unsigned long *smoothed,unsigned long *onset){
  if(smoothed)*smoothed=smoothed_frames;if(onset)*onset=onset_frames_affected;
}
void rn_gain_stats(unsigned long *frames,unsigned long *onsets){
  if(frames)*frames=modified_frames;
  if(onsets)*onsets=triggered;
}
void compute_rnn(const void *model,void *rnn,float *gains,float *vad,const float *input,int arch){
  if(!original) {
    const char *libpath=getenv("RNNOISE_NATIVE_LIB");
    if (!libpath) libpath="/mnt/data/rnnoise_threeway/native/librnnoise.so";
    void *handle=dlopen(libpath,RTLD_NOW|RTLD_NOLOAD);
    if(handle) original=(compute_t)dlsym(handle,"compute_rnn");
    if(!original) original=(compute_t)dlsym(RTLD_NEXT,"compute_rnn");
  }
  if(!original){fprintf(stderr,"RN gain interposer failed to find compute_rnn\n");abort();}
  original(model,rnn,gains,vad,input,arch);
  float p=*vad;
  int hit=0;
  if(schedule_mode){
    if(next_scheduled<n_scheduled && scheduled[next_scheduled]==frame_index){
      hit=1;next_scheduled++;
    }
  }else if(p>=onset_threshold && prev_vad<onset_threshold){hit=1;}
  if(onset_floor>0 && hit){countdown=onset_frames;triggered++;}
  frame_index++;
  prev_vad=p;
  float floorval=fmaxf(always_floor,p>=voice_threshold?voice_floor:0.f);
  int onset_active=countdown>0;
  if(onset_active){
    floorval=fmaxf(floorval,onset_floor);
    countdown--;
  }
  /* All manipulations are native neural-band gains before pitch enhancement.
     First apply supplemental slow decay for gain reduction; gain rise is
     immediate (rather than slowed), so speech is not delayed by smoother. */
  int did=0, did_smooth=0, did_onset=0;
  for(int i=0;i<RN_BANDS;i++){
    float g=fminf(1.f,fmaxf(0.f,gains[i]));
    float proposed=fminf(1.f,powf(g,gain_power));
    if(temporal_release>0.f){
      float s=fmaxf(proposed,temporal_release*prev_g[i]);
      if(s>proposed+1.e-5) did_smooth=1;
      proposed=s;
    }
    prev_g[i]=proposed;
    float f= floorval;
    if(onset_active && onset_floor>0.f && (i<onset_band_lo || i>onset_band_hi))
       f=fmaxf(always_floor,p>=voice_threshold?voice_floor:0.f);
    if(proposed<f-1.e-5 && onset_active && i>=onset_band_lo && i<=onset_band_hi)did_onset=1;
    proposed=fmaxf(proposed,f);
    if(fabsf(proposed-g)>1.e-5)did=1;
    gains[i]=fminf(1.f,proposed);
  }
  if(did)modified_frames++;
  if(did_smooth)smoothed_frames++;
  if(did_onset)onset_frames_affected++;
}

/* RNNoise's pitch-enhancement step is separated from neural band masking.
   Strength 0: skip pitch enhancement, 1: unmodified stock (identity). */
typedef struct {float r,i;} complexf;
typedef void (*pitch_t)(complexf*,const complexf*,const float*,const float*,const float*,const float*);
static pitch_t real_pitch;
void rnn_pitch_filter(complexf *X,const complexf *P,const float *Ex,const float *Ep,const float *Exp,const float *g){
  if(pitch_strength==0.f)return;
  if(!real_pitch){
    const char* path=getenv("RNNOISE_NATIVE_LIB");
    if(!path)path="/mnt/data/rnnoise_threeway/native/librnnoise.so";
    void* handle=dlopen(path,RTLD_NOW|RTLD_NOLOAD);
    if(handle)real_pitch=(pitch_t)dlsym(handle,"rnn_pitch_filter");
    if(!real_pitch)real_pitch=(pitch_t)dlsym(RTLD_NEXT,"rnn_pitch_filter");
  }
  if(!real_pitch){fprintf(stderr,"RN pitch interposer failed\n");abort();}
  if(pitch_strength==1.f){real_pitch(X,P,Ex,Ep,Exp,g);return;}
  complexf orig[481];
  memcpy(orig,X,sizeof(orig));
  real_pitch(X,P,Ex,Ep,Exp,g);
  for(int i=0;i<481;i++){
    X[i].r=orig[i].r+pitch_strength*(X[i].r-orig[i].r);
    X[i].i=orig[i].i+pitch_strength*(X[i].i-orig[i].i);
  }
}