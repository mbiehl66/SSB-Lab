// Independent selection and retirement budgets for each detector. Taps expose
// the actual causal audio after the furnace and solar stages for analysis.
class ReceiverNotchBank {
  constructor(fs){
    this.fs=fs;this.alpha=1-Math.exp(-1/(fs*.03));
    this.groups={furnace:[],solar:[],tone:[],manual:[],adjacent:[]};
    this.limits={furnace:48,solar:60,tone:8,manual:1,adjacent:1};
    this.all=[];this.afterFurnace=0;this.afterSolar=0;
  }
  set(items){
    const incoming={furnace:[],solar:[],tone:[],manual:[],adjacent:[]};
    for(const item of items||[]){
      const v=typeof item==='number'?{freq:item}:item;
      if(!v||!Number.isFinite(Number(v.freq)))continue;
      const kind=Object.hasOwn(incoming,v.kind)?v.kind:'tone';
      if(incoming[kind].length<this.limits[kind])incoming[kind].push(v);
    }
    for(const kind of Object.keys(this.groups)){
      const old=this.groups[kind],claimed=new Set(),next=[];
      for(const v of incoming[kind]){
        const freq=Number(v.freq),width=Number(v.width)||8;
        let n=old.find(x=>!claimed.has(x)&&Math.abs(x.freq-freq)<Math.max(16,Math.min(x.width||width,width)*.25));
        if(!n){n=new CommonNotch(this.fs);n.mixDepth=0;}
        claimed.add(n);n.set(freq,width);n.kind=kind;
        n.depth=Math.max(0,Math.min(1,Number(v.depth??1)));next.push(n);
      }
      // Retiring states cannot evict newly selected teeth or another stage.
      const retireBelow=kind==='furnace'?.05:.002;
      for(const n of old)if(!claimed.has(n)&&n.mixDepth>retireBelow&&next.length<2*this.limits[kind]){
        n.depth=0;next.push(n);
      }
      this.groups[kind]=next;
    }
    this.all=Object.values(this.groups).flat();
  }
  stage(y,group,strength){
    for(const n of group){
      n.mixDepth+=this.alpha*(n.depth-n.mixDepth);
      const filtered=n.tick(y);
      y+=(filtered-y)*strength*n.mixDepth;
    }
    return y;
  }
  tick(y,strength){
    y=this.stage(y,this.groups.furnace,strength);this.afterFurnace=y;
    y=this.stage(y,this.groups.solar,strength);this.afterSolar=y;
    y=this.stage(y,this.groups.tone,strength);
    y=this.stage(y,this.groups.manual,strength);
    return this.stage(y,this.groups.adjacent,strength);
  }
}
