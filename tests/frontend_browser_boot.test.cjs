/* Run the real HTML and bundled browser scripts with a DOM, not syntax-only
   checks. Any synchronous initialization error prevents declarative controls
   from registering and leaves the entire interface unresponsive. */
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {JSDOM,VirtualConsole}=require('jsdom');
const base=path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0');
const read=p=>fs.readFileSync(path.join(base,p),'utf8');

test('the full browser UI initializes and mode buttons respond to clicks',async()=>{
 const virtualConsole=new VirtualConsole();
 const consoleErrors=[];
 virtualConsole.on('jsdomError',e=>consoleErrors.push(String(e)));
 const dom=new JSDOM(read('ssb/interface/interface.html'),{
  url:'http://127.0.0.1:50029/',runScripts:'dangerously',
  pretendToBeVisual:true,virtualConsole
 });
 const w=dom.window;
 try{
  const canvasCtx=new Proxy({},{
   get(_target,k){
    if(k==='createImageData')return (width,height)=>({data:new Uint8ClampedArray(width*height*4)});
    if(k==='measureText')return text=>({width:String(text).length*8});
    if(k==='getImageData')return (_x,_y,width,height)=>({data:new Uint8ClampedArray(width*height*4)});
    return ()=>{};
   },
   set(){return true;}
  });
  w.HTMLCanvasElement.prototype.getContext=()=>canvasCtx;
  w.SolarCombTracker=class{reset(){} update(){return {notches:[],status:'idle'};}};
  w.FurnaceCombTracker=class{reset(){} update(){return {notches:[],status:'idle'};}};
  w.fetch=async()=>({ok:false,status:503,json:async()=>({error:'fixture offline'}),text:async()=>''});
  w.scrollTo=()=>{};
  w.ResizeObserver=undefined;
  w.matchMedia=()=>({matches:false,addListener(){},removeListener(){}});
  // The server loads digital_ui.js as its own classic script before app_ui.js.
  for(const script of ['ssb/digital/digital_ui.js','ssb/interface/app_ui.js']){
   // Real classic <script> tags share a global lexical environment; separate
   // eval() calls do not, causing artificial undefined appMode errors.
   const tag=w.document.createElement('script');
   tag.textContent=read(script);
   w.document.body.append(tag);
   assert.equal(consoleErrors.length,0,
     script+' failed during page startup: '+consoleErrors.join(' | '));
  }
  const digital=w.document.getElementById('mode-digital');
  assert.ok(digital,'Digital control missing');
  const waterfall=w.document.getElementById('wf-audio-block');
  const middle=w.document.getElementById('display-middle');
  const nodes=[...middle.children];
  assert.ok(nodes.indexOf(w.document.getElementById('rig-band-track'))>
            nodes.indexOf(waterfall),
            'The rig tuning slider must be BELOW the visible waterfall');
  w.document.getElementById('wf-band').click();
  assert.equal(waterfall.hidden,true,'Band scope selection did not take effect');
  digital.click();
  assert.equal(w.document.body.classList.contains('digital-mode'),true,
   'Digital button is inert; event handlers were never installed');
  assert.equal(waterfall.hidden,true,
   'Entering Digital must NOT forcibly switch the band scope to Audio');
  w.document.getElementById('wf-audio').click();
  assert.equal(waterfall.hidden,false);
  w.document.getElementById('mode-ssb').click();
  assert.equal(waterfall.hidden,false,
   'Switching back to SSB must preserve the chosen waterfall view');
  w.document.getElementById('if-sideband').value='auto';
  w.eval('live.rigHz=7100000');
  assert.equal(w.eval('effectiveIfSide()'),'lsb',
   'SSB on 40 metres must select the IF BELOW the carrier');
  digital.click();
  assert.equal(w.eval('effectiveIfSide()'),'usb',
   'Digital mode must select IF ABOVE the carrier');
  w.document.getElementById('mode-ssb').click();
  assert.equal(w.eval('effectiveIfSide()'),'lsb',
   'Returning to SSB must restore lower-sideband IF reception');
  // Startup launches async probes and the Digital button triggers async
  // mode discovery. Let their offline-fixture errors be handled BEFORE the
  // JSDOM document is destroyed; otherwise they access a closed document.
  await new Promise(resolve=>setTimeout(resolve,120));
  assert.equal(consoleErrors.length,0,'unexpected browser errors: '+consoleErrors.join(' | '));
 }finally{
  dom.window.close();
 }
});
