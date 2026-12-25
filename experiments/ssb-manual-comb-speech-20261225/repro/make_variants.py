from pathlib import Path
import shutil
root=Path('work')
base=root/'app'
bank=(base/'ssb/interference/receiver_notch_bank.js').read_text()
worklet=(base/'worklets/front_end_worklet.js').read_text()
assert bank.strip() in worklet
# Only modify the comb groups when both have selected teeth.
variants={
 'overlap':(1,1,1,1,True),'f50':(.5,1,1,1,False),
 'f50narrow':(.5,1,.65,1,True),'f25narrow':(.25,1,.65,1,True),
 'both65':(.65,.65,.8,1,True),'f75':(.75,1,.8,1,True),
 'f10narrow':(.1,1,.5,1,True),'f25thin':(.25,1,.35,1,True),
 'f15s75':(.15,.75,.4,1,True),'f25s65':(.25,.65,.5,1,True),
 'f10s85':(.1,.85,.65,1,True),'f25s90':(.25,.9,.5,1,True),
 'both25thin':(.25,.25,.35,.5,True),'both50thin':(.5,.5,.5,.5,True),
 'f10s50':(.1,.5,.35,.7,True),'f25s50':(.25,.5,.35,.7,True),
 'f10s25':(.1,.25,.35,.7,True),'f10s65':(.1,.65,.35,.7,True),
 'f50s25':(.5,.25,.5,.7,True)}
for name,(fd,sd,fw,sw,fuse) in variants.items():
 dest=root/name
 if dest.exists():shutil.rmtree(dest)
 shutil.copytree(base,dest)
 code="""
    if(incoming.furnace.length&&incoming.solar.length){
      incoming.furnace=incoming.furnace.map(v=>{
        let overlap=0;
        for(const s of incoming.solar){
          const radius=(Number(v.width)||8)/2+(Number(s.width)||8)/2;
          const distance=Math.abs(Number(v.freq)-Number(s.freq));
          overlap=Math.max(overlap,Math.max(0,1-distance/Math.max(1,radius)));
        }
        return {...v,depth:(v.depth??1)*FD*(FUSE ? 1-.85*overlap : 1),
          width:Math.max(2,(Number(v.width)||8)*FW)};
      });
      incoming.solar=incoming.solar.map(v=>({...v,depth:(v.depth??1)*SD,width:Math.max(2,(Number(v.width)||8)*SW)}));
    }
""".replace('FD',str(fd)).replace('SD',str(sd)).replace('FW',str(fw)).replace('SW',str(sw)).replace('FUSE',str(fuse).lower())
 b=bank.replace('    for(const kind of Object.keys(this.groups)){',code+'    for(const kind of Object.keys(this.groups)){',1)
 (dest/'ssb/interference/receiver_notch_bank.js').write_text(b)
 (dest/'worklets/front_end_worklet.js').write_text(worklet.replace(bank.strip(),b.strip()))
