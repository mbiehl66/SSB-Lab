#include "nr_mvdr.h"
void batch(const nr_complex *in,nr_complex *out,unsigned frames,unsigned level){nr_mvdr_state s;nr_mvdr_init(&s);for(unsigned i=0;i<frames;i++)nr_mvdr_frame(&s,in+i*NR_BINS,out+i*NR_BINS,level);}
