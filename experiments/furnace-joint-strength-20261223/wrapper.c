#include "nr_mvdr.h"
void frames(const nr_complex *input,nr_complex *output,unsigned n,unsigned level){nr_mvdr_state s; nr_mvdr_init(&s); for(unsigned i=0;i<n;i++) nr_mvdr_frame(&s,input+i*NR_BINS,output+i*NR_BINS,level);}
