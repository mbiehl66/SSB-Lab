const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const app=path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0');
const html=fs.readFileSync(path.join(app,'ssb/interface/interface.html'),'utf8');
function section(start,end){
 const a=html.indexOf(start),b=html.indexOf(end,a+start.length);
 assert.ok(a>=0&&b>a,start);return html.slice(a,b);
}
test('USB input prefers codec, preserves manual choice and falls back when absent',async()=>{
 class Option{constructor(text,value){this.text=text;this.value=value;}}
 const select={options:[],_value:'',set innerHTML(v){this.options=[];this._value='';},
  add(o){this.options.push(o);},set value(v){this._value=v;},get value(){return this._value;},
  get selectedOptions(){return this.options.filter(o=>o.value===this._value);}};
 const elements={'usb-monitor-device':select,'usb-auto-label':{},tabusb:{checked:false},'usb-monitor-status':{}};
 let devices=[{id:0,name:'Built-in microphone'},{id:2,name:'USB Audio CODEC'}];
 const ctx=vm.createContext({$:id=>elements[id],Option,Date,usbManualDevice:false,usbDevicesAt:0,
  live:{playing:false},api:async()=>({devices}),sourceLabel(){},inputDeviceLabel:x=>x});
 vm.runInContext(section('const USB_CODEC=','function usbManualChoice(')+section('async function usbDevices(','async function rescanAudioInputs('),ctx);
 await ctx.usbDevices(true);assert.equal(select.value,'2');
 select.value='0';ctx.usbManualDevice=true;await ctx.usbDevices(true);assert.equal(select.value,'0');
 devices=[{id:2,name:'USB Audio CODEC'}];await ctx.usbDevices(true);
 assert.equal(select.value,'2');assert.equal(ctx.usbManualDevice,false);
 devices=[{id:4,name:'Other microphone'}];await ctx.usbDevices(true);assert.equal(select.value,'');
});
test('live audio is the default source and USB codec names may vary',()=>{
 assert.match(html,/id="tabusb" value="usb" checked/);
 assert.doesNotMatch(html,/id="tabfile" value="file" checked/);
 assert.match(html,/<div id="pane-file" class="hidden">/);
 const ctx=vm.createContext({});
 vm.runInContext(section('const USB_CODEC=','function usbManualChoice(')+'this.re=USB_CODEC;',ctx);
 for(const name of ['USB Audio CODEC','USB AUDIO  CODEC','USB Audio CODEC '])assert.ok(ctx.re.test(name),name);
 assert.ok(!ctx.re.test('USB Audio Device'));
});
test('manual comb switches preserve independent full-depth requests when combined',()=>{
 const elements={solar_comb:{checked:true},furnace_comb:{checked:true},enable_notch:{checked:false},notch_manual:{checked:false}};
 const solar=Array.from({length:60},(_,i)=>({freq:300+i*40,width:8,depth:1}));
 const furnace=Array.from({length:48},(_,i)=>({freq:800+i*40,width:18,depth:1}));
 let captured;
 const ctx=vm.createContext({window:{__ssbLiveReady:true},$:id=>elements[id],live:{solarNotches:solar,furnaceNotches:furnace},
  autoNotches:[],setReceiverNotches:(list,on)=>{captured={list,on};}});
 vm.runInContext(section('function applyCombNotches(){','function syncFurnaceTimer()')+
  section('function mergeCombNotches(list){','function createAfMeterTap('),ctx);
 ctx.applyCombNotches();
 assert.equal(captured.list.filter(n=>n.kind==='solar').length,60);
 assert.equal(captured.list.filter(n=>n.kind==='furnace').length,48);
 assert.ok(captured.list.every(n=>n.depth===1));
 elements.solar_comb.checked=false;ctx.applyCombNotches();
 assert.equal(captured.list.length,48);assert.ok(captured.list.every(n=>n.kind==='furnace'));
 elements.furnace_comb.checked=false;ctx.applyCombNotches();assert.equal(captured.list.length,0);
});
