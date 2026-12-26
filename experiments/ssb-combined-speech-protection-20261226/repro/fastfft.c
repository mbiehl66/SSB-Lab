/* Minimal Node N-API bridge to the system FFTW real transform.
 * N-API and FFTW declarations are kept here to allow building without headers.
 */
#include <stddef.h>
#include <math.h>
#include <stdlib.h>
typedef void *napi_env;
typedef void *napi_value;
typedef void *napi_callback_info;
typedef void *fftw_plan;
extern int napi_get_cb_info(napi_env,napi_callback_info,size_t*,napi_value*,napi_value*,void**);
extern int napi_get_typedarray_info(napi_env,napi_value,int*,size_t*,void**,napi_value*,size_t*);
extern int napi_get_value_int32(napi_env,napi_value,int*);
extern int napi_get_undefined(napi_env,napi_value*);
extern int napi_create_function(napi_env,const char*,size_t,napi_value (*)(napi_env,napi_callback_info),void*,napi_value*);
extern int napi_set_named_property(napi_env,napi_value,const char*,napi_value);
extern fftw_plan fftw_plan_dft_r2c_1d(int,double*,double (*)[2],unsigned);
extern void fftw_execute(const fftw_plan);
static double *inputs[17],(*outputs[17])[2];
static fftw_plan plans[17];
static napi_value scan(napi_env env,napi_callback_info info) {
 size_t argc=4,len=0; napi_value a[4],ret,ab; void *ptr; int type,pos=0;
 double *ring,*win,*mag;
 napi_get_cb_info(env,info,&argc,a,NULL,NULL);
 napi_get_typedarray_info(env,a[0],&type,&len,&ptr,&ab,NULL);ring=ptr;
 napi_get_typedarray_info(env,a[1],&type,&len,&ptr,&ab,NULL);win=ptr;
 napi_get_typedarray_info(env,a[2],&type,&len,&ptr,&ab,NULL);mag=ptr;
 napi_get_value_int32(env,a[3],&pos);
 int n=(int)len*2;
 int slot=n==4096?0:n==8192?1:2;
 if(!plans[slot]) {
  extern void *fftw_malloc(size_t);
  inputs[slot]=fftw_malloc(sizeof(double)*n);
  outputs[slot]=fftw_malloc(sizeof(*outputs[slot])*(n/2+1));
  plans[slot]=fftw_plan_dft_r2c_1d(n,inputs[slot],outputs[slot],64);
 }
 double *in=inputs[slot],(*out)[2]=outputs[slot];fftw_plan plan=plans[slot];
 for(int i=0;i<n;i++)in[i]=ring[(pos+i)&(n-1)]*win[i];
 fftw_execute(plan);
 for(int i=0;i<n/2;i++)mag[i]=hypot(out[i][0],out[i][1])/n;
 napi_get_undefined(env,&ret);return ret;
}
napi_value napi_register_module_v1(napi_env env,napi_value exports) {
 napi_value fn;napi_create_function(env,"scan",4,scan,NULL,&fn);
 napi_set_named_property(env,exports,"scan",fn);return exports;
}


