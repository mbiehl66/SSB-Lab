from pathlib import Path
import shutil,math
root=Path('exp');base=root/'app'
bank=(base/'ssb/interference/receiver_notch_bank.js').read_text()
worklet=(base/'worklets/front_end_worklet.js').read_text()
assert bank.strip() in worklet
# The frequency response of a partially mixed RBJ notch, at a given frequency.
response="""
  static attenuation(fs, n, f, depth) {
    const w=2*Math.PI*f/fs, w0=2*Math.PI*n.freq/fs;
    const a=Math.sin(w0)*(Number(n.width)||8)/(2*n.freq);
    const c=Math.cos(w)-Math.cos(w0), b=a*Math.sin(w);
    const ratio=(c*c+(1-depth)*(1-depth)*b*b)/(c*c+b*b+1e-24);
    return -10*Math.log10(Math.max(1e-12,Math.min(1,ratio)));
  }
"""
cap="""
    if(incoming.furnace.length && incoming.solar.length) {
      const all=[...incoming.furnace,...incoming.solar].map(v=>({...v,depth:Math.max(0,Math.min(1,Number(v.depth??1)))}));
      const points=all.flatMap(n=>[Number(n.freq),Number(n.freq)-(Number(n.width)||8)*.25,Number(n.freq)+(Number(n.width)||8)*.25]);
      const limit=Math.pow(10,-CAP/10);
      for(let pass=0;pass<2;pass++)for(const f of points) {
        const contributions=[];
        let power=1;
        for(const n of all) {
          const u=2*(f-n.freq)/(Number(n.width)||8);
          if(Math.abs(u)>8)continue;
          const q=u*u, d=1-n.depth;
          const ratio=(q+d*d)/(q+1);
          power*=ratio;
          contributions.push(n);
        }
        if(power<limit) {
          const ratio=Math.log(limit)/Math.log(Math.max(1e-12,power));
          for(const n of contributions)n.depth*=ratio;
        }
      }
      incoming.furnace=all.slice(0,incoming.furnace.length);
      incoming.solar=all.slice(incoming.furnace.length);
    }
"""
overlap="""
    if(incoming.furnace.length && incoming.solar.length) {
      incoming.furnace=incoming.furnace.map(v=>{
        let overlap=0;
        for(const s of incoming.solar) {
          const radius=((Number(v.width)||8)+(Number(s.width)||8))/2;
          overlap=Math.max(overlap,Math.max(0,1-Math.abs(v.freq-s.freq)/radius));
        }
        return {...v,depth:(v.depth??1)*(1-OVER*overlap)};
      });
    }
"""
speech="""
  // Estimate voiced harmonic locations from the input spectrum. This is a
  // heuristic, and may also respond to tonal interference.
  observeSpectrum(db,hz) {
    const both=this.groups.furnace.some(n=>n.depth>0)&&this.groups.solar.some(n=>n.depth>0);
    let pitch=0, confidence=0;
    if(both) {
      const white=new Float64Array(Math.ceil(3100/hz)+4);
      for(let k=Math.ceil(300/hz);k<white.length-3;k++) {
        const v=db[k]-(db[k-3]+db[k+3])*.5;
        white[k]=Number.isFinite(v)?Math.max(-8,Math.min(12,v)):0;
      }
      const at=f=>{const p=f/hz,k=Math.floor(p),t=p-k;return (white[k]||0)*(1-t)+(white[k+1]||0)*t;};
      let best=-Infinity,sum=0,count=0;
      for(let f0=75;f0<=300;f0+=3) {
        let score=0,n=0;
        for(let f=Math.ceil(400/f0)*f0;f<2800;f+=f0) {
          score+=at(f)-.5*(at(f-f0*.5)+at(f+f0*.5));n++;
        }
        score/=Math.max(1,n);sum+=score;count++;
        if(score>best){best=score;pitch=f0;}
      }
      confidence=Math.max(0,Math.min(1,(best-sum/count-1)/4));
      if(best<1.5)confidence=0;
    }
    for(const kind of ['furnace','solar'])for(const n of this.groups[kind]) {
      let protect=0;
      if(pitch&&confidence) {
        const dist=Math.abs(n.freq-Math.round(n.freq/pitch)*pitch);
        const radius=15+(n.width||8)*.5;
        protect=AMOUNT*confidence*Math.max(0,1-dist/radius);
      }
      n.protect=(n.protect||0)+.4*(protect-(n.protect||0));
    }
  }
"""
variants={
 'cap18':{'cap':18},'cap24':{'cap':24},'cap30':{'cap':30},
 'overlap':{'over':.85},'cap6':{'cap':6},'cap10':{'cap':10},'cap14':{'cap':14},
 'speech30':{'speech':.3},'speech60':{'speech':.6},
 'cap10speech60':{'cap':10,'speech':.6},'overlapspeech60':{'over':.85,'speech':.6}}
for name,cfg in variants.items():
 dest=root/name
 if dest.exists():shutil.rmtree(dest)
 shutil.copytree(base,dest)
 b=bank
 code=''
 if 'over' in cfg:code+=overlap.replace('OVER',str(cfg['over']))
 if 'cap' in cfg:
  b=b.replace('  constructor(fs){',response+'  constructor(fs){',1)
  code+=cap.replace('CAP',str(cfg['cap']))
 if code:b=b.replace('    for(const kind of Object.keys(this.groups)){',code+'    for(const kind of Object.keys(this.groups)){',1)
 if 'speech' in cfg:
  b=b.replace('  stage(y,group,strength){',speech.replace('AMOUNT',str(cfg['speech']))+'  stage(y,group,strength){')
  b=b.replace('y+=(filtered-y)*strength*n.mixDepth;','y+=(filtered-y)*strength*n.mixDepth*(1-(n.protect||0));')
 w=worklet.replace(bank.strip(),b.strip())
 if 'speech' in cfg:
  old="if(this.furnaceSpectrum?.push(x))this.port.postMessage({type:'furnaceSpectrum',db:this.furnaceSpectrum.db,hz:12000/1024});"
  assert old in w
  w=w.replace(old,"if(this.furnaceSpectrum?.push(x)){this.bank.observeSpectrum(this.furnaceSpectrum.db,12000/1024);this.port.postMessage({type:'furnaceSpectrum',db:this.furnaceSpectrum.db,hz:12000/1024});}")
 (dest/'ssb/interference/receiver_notch_bank.js').write_text(b)
 (dest/'worklets/front_end_worklet.js').write_text(w)
