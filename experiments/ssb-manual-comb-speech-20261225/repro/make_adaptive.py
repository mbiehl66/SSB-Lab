from pathlib import Path
import shutil,math
root=Path('work');base=root/'app'
bank=(base/'ssb/interference/receiver_notch_bank.js').read_text()
worklet=(base/'worklets/front_end_worklet.js').read_text()
assert bank.strip() in worklet
variants={'adapt25':(.25,1.5,20),'adapt50':(.5,1.5,20),'adapt10':(.1,1.5,20),
          'adaptfast':(.25,.6,12),'adaptslow':(.25,3,35),'adaptfurnace':(.25,1.5,20)}
for name,(floor,slow,fast) in variants.items():
 dest=root/name
 if dest.exists():shutil.rmtree(dest)
 shutil.copytree(base,dest)
 old="""      const filtered=n.tick(y);
      y+=(filtered-y)*strength*n.mixDepth;"""
 new="""      const filtered=n.tick(y);
      let gain=1;
      if(this.dualComb&&(n.kind==='furnace'||n.kind==='solar')){
        const rejected=y-filtered, power=rejected*rejected;
        if(n.combPower===undefined){n.combPower=power;n.combNoise=power;}
        n.combPower+=FAST*(power-n.combPower);
        const rate=n.combPower<n.combNoise?DOWN:SLOW;
        n.combNoise+=rate*(n.combPower-n.combNoise);
        const floor=FLOOR;
        gain=floor+(1-floor)*Math.min(1,n.combNoise/(n.combPower+1e-15));
      }
      y+=(filtered-y)*strength*n.mixDepth*gain;"""
 new=new.replace('FAST',str(1-math.exp(-1/(48000*fast/1000)))).replace('DOWN',str(1-math.exp(-1/(48000*.10)))).replace('SLOW',str(1-math.exp(-1/(48000*slow)))).replace('FLOOR',str(floor))
 if name=='adaptfurnace':
  new=new.replace("n.kind==='furnace'||n.kind==='solar'","n.kind==='furnace'")
 assert old in bank
 b=bank.replace(old,new).replace('    y=this.stage(y,this.groups.furnace,strength);','    this.dualComb=this.groups.furnace.some(n=>n.depth>0)&&this.groups.solar.some(n=>n.depth>0);\n    y=this.stage(y,this.groups.furnace,strength);')
 assert b!=bank
 (dest/'ssb/interference/receiver_notch_bank.js').write_text(b)
 (dest/'worklets/front_end_worklet.js').write_text(worklet.replace(bank.strip(),b.strip()))
