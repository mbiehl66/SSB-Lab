/* Input/processed spectrum comparisons must be pre-output-makeup, same dBFS.
 * The output worklet may restore RMS and LUFS; never tap its output here. */
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const base=path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0');
const graph=fs.readFileSync(path.join(base,'ssb/interface/js/live_audio_graph.js'),'utf8');
const scan=fs.readFileSync(path.join(base,'ssb/interface/js/comb_scan_bootstrap.js'),'utf8');
const html=fs.readFileSync(path.join(base,'ssb/interface/interface.html'),'utf8');
test('processed spectrum is tapped on the suppressor channel-0 before RMS/LUFS',()=>{
 assert.match(graph,/live\.digitalNoiseSplitter\.connect\(live\.procAnalyser,0\)/);
 assert.match(graph,/live\.procAnalyser\.connect\(live\.silent\)/);
 assert.doesNotMatch(graph,/live\.outputNode\.connect\(live\.procAnalyser\)/);
 assert.doesNotMatch(scan,/live\.finalAnalyser:live\.procAnalyser/);
 assert.match(html,/Processed · before output gain/);
});
test('Digital suppression-off curve measures actual bandpass and notch signal',()=>{
 assert.match(graph,/live\.frontNode\.connect\(live\.dryAnalyser\)/);
 assert.match(scan,/live\.digitalMonitorActive&&!live\.digitalMonitorSuppressed\s*\?\s*live\.dryAnalyser:live\.procAnalyser/);
});
test('both curves retain identical absolute dBFS calibration',()=>{
 const spec=fs.readFileSync(path.join(base,'ssb/interface/js/spectrum_filters.js'),'utf8');
 assert.match(spec,/const ymin=-120, ymax=-20/);
 assert.match(spec,/const db=proc\[i\],freq=i\*procStep/);
 assert.doesNotMatch(scan,/autoGain|normalizeSpectrum|spectrumOffset/);
});
