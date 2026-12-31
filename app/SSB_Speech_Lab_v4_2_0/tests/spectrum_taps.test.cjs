/* Regression: the blue trace must never follow the post-front-end reference. */
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'../ssb/interface/interface.html'),'utf8');
const extract=(name,next)=>html.slice(html.indexOf('function '+name+'('),html.indexOf('function '+next+'('));
test('raw AF and pre-gain output stay independent for every engine and comb state',()=>{
 const analyser=(db)=>({fftSize:48000,frequencyBinCount:3501,getFloatFrequencyData:out=>out.set(db)});
 const raw=Float32Array.from({length:3501},(_,i)=>i===1200?-15:-65);
 const notched=Float32Array.from(raw,(v,i)=>i===1200?-65:v);
 const dpdf=Float32Array.from(raw,v=>v-20);
 const live={playing:true,frontNode:{},analyser:analyser(raw),inputCurveAnalyser:analyser(notched),preGainAnalyser:analyser(notched),ctx:{sampleRate:48000}};
 const elements={solar_comb:{checked:false},furnace_comb:{checked:false},'live-engine':{selectedOptions:[{text:'CF'}]},'spectrum-kind':{}};
 const c=vm.createContext({live,performance,SPECTRUM_MAX_HZ:3500,$:id=>elements[id],checkOutputBoost(){},showAfMeterPair(){},drawSpectrum(){},setText(id,text){elements[id].textContent=text;},fixedSsbOutput:()=>true,txDisplayActive:()=>false,clearSnrMeter(){}});
 vm.runInContext('let liveSpectrum,liveProcessedSpectrum,wfSource;'+extract('displaySpectrum','liveScan')+extract('liveScan','runAutoNotchScan').split(" const solarOn=")[0]+'}\nfunction scan(){liveScan();return [liveSpectrum,liveProcessedSpectrum]}',c);
 for(const [engine,output] of [['CF',raw],['CF solar',notched],['DPDF only',dpdf],['DPDF + solar',Float32Array.from(notched,v=>v-15)]]){
  elements['live-engine'].selectedOptions[0].text=engine;
  live.preGainAnalyser=analyser(output);
  const [blue,green]=vm.runInContext('scan()',c);
  assert.equal(blue[600],-15,engine+' input solar tooth');
  assert.equal(green[600],output[1200],engine+' measured output tooth');
  assert.equal(blue[601],-65);
  assert.equal(green[601],output[1202]);
 }
});
test('file and AF/IF paths connect source directly to raw analyser; output is pre-gain port 1',()=>{
 const attach=extract('attachProcessingSource','switchLiveEnhancement').replace(/async\s*$/, '');
 const connections=[],residuals=[];
 const source={connect:node=>connections.push(node)};
 const live={neuralNode:{},analyser:{},notchAnalyser:{},combAnalyser:{},furnaceAnalyser:{}};
 const c=vm.createContext({live,source,bindInputCurve(){},bindResidualAnalysers:n=>residuals.push(n),linkConventionalBranch(){connections.push('CF')}});
 vm.runInContext(attach+';attachProcessingSource(source)',c);
 assert.ok(connections.includes(live.analyser));
 assert.equal(residuals[0],live.neuralNode);
 connections.length=0;live.neuralNode=null;vm.runInContext('attachProcessingSource(source)',c);
 assert.ok(connections.includes(live.analyser));
 assert.match(html,/live\.outputNode\.connect\(live\.preGainAnalyser,1,0\)/);
 assert.match(html,/attachProcessingSource\(live\.ifNode\)/);
 assert.match(html,/attachProcessingSource\(live\.source\)/);
});
