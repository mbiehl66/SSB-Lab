from pathlib import Path
p=Path(__file__).parent
s=(p/'gate_trace.cjs').read_text()
s=s.replace("const warm=['warm','dd','harmonic','dd_harmonic'].includes(variant);", "const dual=variant==='dual8'||variant==='dual2';\n const warm=dual||['warm','dd','harmonic','dd_harmonic'].includes(variant);")
s=s.replace("const harmonic=['harmonic','dd_harmonic'].includes(variant);", "const harmonic=dual||['harmonic','dd_harmonic'].includes(variant);")
needle=' vm.runInThisContext(source);'
patch=r''' if(dual){
 patch('ctx.mask=ctx.N-1;', 'ctx.mask=ctx.N*2-1;');
 patch('ctx.ring=new Float64Array(ctx.N);','ctx.ring=new Float64Array(ctx.N*2);');
 patch('for(let k=0;k<=N/2;k++){\n            const from=Math.max(0,k-radius)',`// Right-aligned long FFT, no additional lookahead.
          const L=2*N;
          if(!state.long){state.long={re:new Float64Array(L),im:new Float64Array(L),win:Float64Array.from({length:L},(_,i)=>.5-.5*Math.cos(2*Math.PI*i/L)),sm:new Float64Array(L/2+1),noise:new Float64Array(L/2+1),hist:[],qhist:[],q:0};}
          const a=state.long;
          for(let i=0;i<L;i++){a.re[i]=this.ring[(this.samples-L+i)&this.mask]*a.win[i];a.im[i]=0;}
          RealFFT.transform(a.re,a.im);
          for(let j=0;j<=L/2;j++){
            const p=a.re[j]*a.re[j]+a.im[j]*a.im[j]+1e-13;
            if(state.count===0){a.sm[j]=a.noise[j]=p;}
            else {const ps=a.sm[j]=.85*a.sm[j]+.15*p,old=a.noise[j],r=ps/Math.max(old,1e-12);
              const speed=state.count<40?.12:r<1?.035:r<1.6?.014:r<2.5?.003:.0003;
              a.noise[j]=Math.max(1e-12,old+speed*(ps-old));}
          }
          const quant=(v,q)=>{const t=v.slice().sort((x,y)=>x-y);return t[Math.floor(q*(t.length-1))];};
          const smstep=(x,l,h)=>{const t=Math.max(0,Math.min(1,(x-l)/(h-l)));return t*t*(3-2*t);};
          const pair=globalThis.trace[globalThis.trace.length-1];a.hist.push(pair.slice(1,3));if(a.hist.length>188)a.hist.shift();
          const v=10*Math.log10(Math.max(pair[1]/Math.max(1,quant(a.hist.map(x=>x[0]),.2)),pair[2]/Math.max(1,quant(a.hist.map(x=>x[1]),.2)),1e-6));
          a.qhist.push(v);if(a.qhist.length>${variant==='dual2'?188:750})a.qhist.shift();
          if(state.count%12===0)a.q=quant(a.qhist,.9);
          const w=.5*(1-smstep(v,5,11))*(1-smstep(a.q,9,13));
          for(let k=0;k<=N/2;k++){
            const from=Math.max(0,k-radius)`);
 patch('const snrDb=10*Math.log10(Math.max(energy/bins,1e-12)/Math.max(noisePower/bins,1e-12));',`let snrDb=10*Math.log10(Math.max(energy/bins,1e-12)/Math.max(noisePower/bins,1e-12));
            let lp=0,ln=0;for(let j=Math.max(0,2*k-1);j<=Math.min(L/2,2*k+1);j++){lp+=a.sm[j];ln+=a.noise[j];}
            const longDb=10*Math.log10(Math.max(lp,1e-12)/Math.max(ln,1e-12));
            snrDb+=w*(longDb-snrDb);`);
 }
'''
assert needle in s
s=s.replace(needle,patch+needle)
(p/'dual_trace.cjs').write_text(s)
