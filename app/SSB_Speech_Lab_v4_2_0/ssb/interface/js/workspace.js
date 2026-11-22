function setupWorkspace(){
 const old=document.querySelector('main > .layout');
 const cols=old.querySelectorAll(':scope > .stack');
 const source=cols[0].querySelector('.source-compact'), liveSection=$('live-section');
 const voice=document.createElement('section');voice.className='panel voice-panel';voice.id='voice-panel';
 voice.innerHTML=`<div class="rowjust"><h2>Voice transmit</h2><small id="voice-status">Ready</small></div>
 <div class="voice-line"><button type="button" id="voice-ptt" class="voice-ptt" onpointerdown="voicePttDown(event)" onpointerup="voicePttUp(event)" onpointercancel="voicePttUp(event)" onlostpointercapture="voicePttUp(event)" title="Push to talk through the radio">PTT</button><select id="voice-input" onchange="voiceInputChanged()" title="Microphone input"></select></div>
 <div class="voice-line"><span class="swr-label">SWR</span><div class="swr-meter"><div class="swr-track" id="swr-track"><div id="swr-bar"></div></div><div class="swr-scale"><span style="left:0">1</span><span style="left:40%">2</span><span style="left:60%">3</span><span style="left:80%">5</span><span style="left:100%">∞</span></div></div><output id="swr-text">1.0</output><button type="button" id="tuner-btn" onclick="toggleTuner()" aria-pressed="false" title="Start the ATU tune cycle or turn the tuner off">Tune</button></div>
 <div class="voice-line voice-dual"><button type="button" id="voice-vox" onclick="voiceVoxToggle()" title="Voice-operated transmit">VOX</button><span class="voice-slider"><input id="voice-vox-sensitivity" type="range" min="-60" max="-10" step="1" value="-38" oninput="voiceSensitivity(this.value)" aria-label="VOX sensitivity"><output id="voice-vox-sensitivity-out">−38 dBFS</output></span><span class="voice-slider"><label for="voice-power" class="fine">Power</label><input id="voice-power" type="range" min="0" max="100" step="1" value="100" oninput="powerChanged(this.value)" aria-label="Transmit RF power"><output id="voice-power-out">100%</output></span></div>`;
 const digitalTx=document.createElement('section');digitalTx.className='panel voice-panel';digitalTx.id='digital-tx-panel';
 digitalTx.innerHTML=`<div class="rowjust"><h2>Data transmit</h2><small id="digital-tx-status">Ready</small></div>
 <div class="voice-line"><button type="button" id="digital-tx-button" class="digital-tx-btn" onclick="digitalPttToggle()" title="Key PTT for data transmit">TX</button><span class="fine" id="digital-tx-note">PTT via CI-V / flrig / Hamlib</span></div>
 <div class="voice-line"><label for="digital-tx-volume" class="fine">Output</label><input id="digital-tx-volume" type="range" min="0.2" max="4" step="0.1" value="1.5" oninput="digitalVolumeChanged(this.value)" aria-label="Data output volume"><output id="digital-tx-volume-out">1.5×</output></div>`;
 const receiver=$('front-end-control'), filterArea=receiver.querySelector('.control-area');
 const bandpass=$('bandpass-group'),conventional=$('conventional-control');
 const neural=$('neural-control'),finalOutput=$('final-output-control');
 const helpNotice=cols[1].querySelector('.notice');
 const top=document.createElement('div');top.id='workspace-top';top.className='workspace-top';
 const left=document.createElement('div');left.className='workspace-column';left.id='core-controls';
 const right=document.createElement('div');right.className='workspace-column';right.id='display-column';
 const display=document.createElement('section');display.className='panel display-desk';display.id='display-desk';
 // Display box: three inner boxes — graph + bandpass, band scope, indicators.
 const bandSpectrum=bandpass.querySelector('.spectrum-wrap');
 display.append(bandSpectrum);
 const upper=document.createElement('div');upper.className='display-part display-part-upper';upper.id='display-upper';
 const middle=document.createElement('div');middle.className='display-part display-part-middle';middle.id='display-middle';
 const lower=document.createElement('div');lower.className='display-part display-part-lower';lower.id='display-lower';
 const graphTitle=bandSpectrum.querySelector(':scope > .rowjust');
 // Query inside the detached wrap: getElementById cannot see it before the
 // display panel is attached to the document.
 for(const el of [graphTitle,bandSpectrum.querySelector('#spectrum'),bandSpectrum.querySelector('.spectrum-legend')])if(el)upper.append(el);
 const metersRow=bandSpectrum.querySelector('.meters-row');
 for(const row of Array.from(liveSection.querySelectorAll('.rms-meters .rms-row'))){row.classList.add('meter-cell');metersRow.append(row);}
 const rmsWrap=liveSection.querySelector('.rms-meters');if(rmsWrap)rmsWrap.remove();
 lower.append(metersRow);
 const activity=liveSection.querySelector('#rms-activity');if(activity)lower.append(activity);
 // Put the rig-frequency tuning slider BELOW whichever waterfall is visible.
 // Previously it sat above the audio waterfall when Digital mode was selected.
 for(const sel of ['.scope-bar','#scope-wrap','#scope-axis','#wf-audio-block','#rig-band-track','#rig-band'])middle.append(bandSpectrum.querySelector(sel));
 // Bandpass box: sliders first, no heading or on/off switch. The bandpass is
 // always applied; the checkbox remains in the DOM for settings serialization.
 const bandPanel=document.createElement('section');bandPanel.className='bandpass-field';bandPanel.id='bandpass-panel';
 bandPanel.append(bandpass);
 // Band centre and the two cutoffs are used while watching the spectrum, so
 // they sit directly under the graph; the preset row follows them.
 const bandPresetRow=bandpass.querySelector('.bandpass-row');
 if(bandPresetRow)bandpass.append(bandPresetRow);
 // Interference switches stay in the left control column.
 const switches=document.createElement('section');switches.className='panel';switches.id='receiver-switches';
 switches.innerHTML=`<h2>Interference suppression</h2><div class="switch-row">
  <button type="button" class="switch" id="quick-blanker" aria-pressed="true" onclick="quickToggle('enable_blanker')"><span>Impulse blanking</span><span class="switch-state">On</span></button>
  <div class="switch-cluster" id="interference-cluster">
   <button type="button" class="switch" id="quick-notch" aria-pressed="true" onclick="quickToggle('enable_notch')"><span>Interference suppression</span><span class="switch-state">On</span></button>
   <div class="switch-checks" role="group" aria-label="Comb filters">
    <button type="button" class="switch-check" id="quick-general" aria-pressed="true" onclick="quickToggle('enable_notch')" title="Toggle general interference suppression"><span class="check-mark">✓</span><span>General</span></button>
    <button type="button" class="switch-check" id="quick-solar" aria-pressed="false" onclick="quickToggle('solar_comb')"><span class="check-mark">✓</span><span>Solar comb</span></button>
    <button type="button" class="switch-check" id="quick-furnace" aria-pressed="false" onclick="quickToggle('furnace_comb')"><span class="check-mark">✓</span><span>Furnace comb</span></button>
   </div>
  </div>
 </div><div class="selected" id="suppression-summary">All off</div>`;
 left.append(source,voice,digitalTx,switches,liveSection);
 upper.append(bandPanel);
 bandSpectrum.append(upper,middle,lower);
 display.append(bandSpectrum);
 right.append(display);
 top.append(left,right);
 const flow=document.createElement('section');flow.id='signal-path';flow.className='signal-path';
 const name='Signal chain · advanced settings';flow.innerHTML=`<h2>${name}</h2>
 <nav class="stage-buttons" aria-label="Signal chain stages">
  <button type="button" id="stage-button-interference" onclick="toggleControlPanel('interference')" aria-expanded="false" aria-controls="stage-panel-interference"><span>Interference suppression</span><small>Blanker · tracking · adjacent reject</small></button>
  <span class="stage-arrow" aria-hidden="true">→</span>
  <button type="button" id="stage-button-noise" onclick="toggleControlPanel('noise')" aria-expanded="false" aria-controls="stage-panel-noise"><span>Noise filtering</span><small>Conventional / neural engines</small></button>
  <span class="stage-arrow" aria-hidden="true">→</span>
  <button type="button" id="stage-button-output" onclick="toggleControlPanel('output')" aria-expanded="false" aria-controls="stage-panel-output"><span>Output adjustments</span><small>RMS restoration · gain</small></button>
 </nav>`;
 const panelHost=document.createElement('div');panelHost.id='stage-panels';
 for(const id of ['interference','noise','output']){
  const el=document.createElement('div');el.id='stage-panel-'+id;el.className='expanded-stage';el.hidden=true;panelHost.append(el);
 }
 const interference=panelHost.querySelector('#stage-panel-interference');
 for(const g of Array.from(filterArea.querySelectorAll(':scope > section.controlgroup')))interference.append(g);
 panelHost.querySelector('#stage-panel-noise').append(conventional,neural);
 panelHost.querySelector('#stage-panel-output').append(finalOutput);
 old.replaceWith(top,flow,panelHost);
 if(helpNotice){document.querySelector('main').append(helpNotice);}
 // Do not alter the processing stages; only the location and verbosity of their UI.
 compactHelp();
 // Dense text from earlier versions is replaced with actionable one-line guidance.
 const brief=(parent,selector,content)=>{const el=parent.querySelector(selector);if(el)el.textContent=content;};
 brief(liveSection,':scope > p.fine:first-of-type','Play a file or monitor live audio. Receiver filters remain active during suppression on / off A/B.');





 simplifyInterference();syncBandButtons();syncEngineButtons();syncNeuralButtons();syncQuickSwitches();

 brief(neural,'#neural-perf','Performance: idle.');
 bandBarsInit();
 drawSpectrum();
}
setupWorkspace();
// The display column is fluid: size the canvases before the first draw and on
// every container change, so nothing depends on a hardcoded remote resolution.
fitDisplayCanvases();
if(window.ResizeObserver)new ResizeObserver(()=>fitDisplayCanvases()).observe($('display-middle'));
window.addEventListener('resize',()=>fitDisplayCanvases());
setInterval(poll,800);poll();checkNeural();checkVersion();syncAutoOff();drawSpectrum();usbDevices();voiceDevices();voicePoll();setInterval(voicePoll,500);

// Live Preview uses browser AudioWorklet DSP: settings are changed in-place.
// State-preserving neural backend streams run alongside conventional live DSP.
const live = {
  ctx:null, buffer:null, loaded:false,fileDuration:0,pendingSeekRatio:null,dspDelayMs:null,neuralDelayMs:null,delaySmoothedMs:null,delayTick:null,inputTrack:null,node:null, frontNode:null, frontMeter:null, source:null, analyser:null,combAnalyser:null,furnaceAnalyser:null,procAnalyser:null,
  silent:null, playing:false, position:0, started:0, requestedStop:false,
  timer:null, scanTimer:null, tracks:[], solarTracker:new SolarCombTracker(),furnaceTracker:new FurnaceCombTracker(),solarLog:[],solarLastLog:-1,preserveSolarRestart:false,restartIfMode:null,tick:0, info:'', sourceId:0,
  outputNode:null,outputMeter:null,outputBoostGain:null,finalAnalyser:null,outputBoostCurrent:1.5,outputBoostNotice:'',outputBoostNoticeTimer:null,boostCutAt:0,vadSession:null,vadStarting:false,vadGeneration:0,vadError:false,neuralNode:null, neuralStream:null, neuralDiagnostics:[], neuralModuleLoaded:false, fileRec:null, furnaceTimer:null, furnaceNotches:[], solarNotches:[], furnaceStatus:'Furnace comb off', solarStatus:'Solar off', furnaceUiTick:0, usbSource:null, usbStream:null, pcmQueued:null, ifNode:null, ifMode:null, sourceMode:null,
  // Band slider, remote bridge and remote-microphone state.
  rigBand:null,rigBandView:null,rigBandName:'',rigHz:null,rigDragging:false,
  delayDisplay:null,wfPrev:null,wfDrawn:null,
  remoteMic:{stream:null,ctx:null,source:null,node:null,gain:null,on:false,keyed:false,busySend:false,levelDb:-120,deviceId:'',labelled:false,vox:false,voxTimer:null,voxHoldUntil:0},
};
window.__ssbLiveReady=true;
