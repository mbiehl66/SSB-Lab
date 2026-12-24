// Regression coverage for the radio RF gain slider.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, '../ssb/interface/interface.html'), 'utf8');
const start = html.indexOf('let rxControlBusy=');
const end = html.indexOf('let txControlBusy=', start);
const bindStart = html.indexOf("$('rig-rf-gain').addEventListener('input'");
const bindEnd = html.indexOf('pollRigRxControls();setInterval', bindStart);
assert.ok(start >= 0 && end > start && bindStart > end && bindEnd > bindStart);
assert.ok(!html.includes('id="rig-rf-sql"'));
const elements = {};
for (const id of ['rig-rf-gain','rig-rf-gain-out','rig-rx-gain']) {
  elements[id] = {value:'', disabled:false, textContent:'', listeners:{}, attrs:{},
    classList:{toggle(){}}, setAttribute(k,v){this.attrs[k]=v;},
    addEventListener(type, fn){this.listeners[type]=fn;}};
}
const calls = [];
const state = {rf_gain:255,preamp:0,att:false};
const context = vm.createContext({
  $: id => elements[id],
  api: async (url, method, body) => {
    if (method === 'POST') {
      calls.push(body);
      if (body.name === 'rf_gain') state.rf_gain=body.value;
    }
    return {...state};
  },
  msg: message => {throw Error(message);}
});
vm.runInContext(html.slice(start,end)+html.slice(bindStart,bindEnd), context);
const run = code => vm.runInContext(code, context);
(async () => {
  run('paintRigRxControls({rf_gain:255,preamp:0,att:false})');
  assert.equal(elements['rig-rf-gain'].value,'255');
  assert.equal(elements['rig-rf-gain-out'].textContent,'100%');
  elements['rig-rf-gain'].listeners.input();
  elements['rig-rf-gain'].value='127';
  run('paintRigRxControls({rf_gain:255,preamp:0,att:false})');
  assert.equal(elements['rig-rf-gain'].value,'127','poll must not overwrite editing');
  await run("setRigRxControl('rf_gain',127)");
  assert.equal(calls.length,1);
  assert.equal(calls[0].name,'rf_gain');
  assert.equal(calls[0].value,127);
  assert.equal(elements['rig-rf-gain-out'].textContent,'50%');
  run('paintRigRxControls({rf_gain:null,preamp:null,att:null})');
  assert.equal(elements['rig-rf-gain'].disabled,true);
  assert.equal(elements['rig-rf-gain-out'].textContent,'—');
  console.log('RF gain UI checks passed.');
})().catch(error => {console.error(error);process.exitCode=1;});
