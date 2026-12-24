// Regression coverage for the radio RF gain and squelch controls.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, '../ssb/interface/interface.html'), 'utf8');
const start = html.indexOf('let rxControlBusy=');
const end = html.indexOf('let txControlBusy=', start);
const bindStart = html.indexOf("for(const id of ['rig-rf-gain','rig-sql']){");
const bindEnd = html.indexOf('pollRigRxControls();setInterval', bindStart);
assert.ok(start >= 0 && end > start && bindStart > end && bindEnd > bindStart);
const elements = {};
for (const id of ['rig-rf-gain','rig-rf-gain-out','rig-sql','rig-sql-out','rig-rx-gain']) {
  elements[id] = {value:'', disabled:false, textContent:'', listeners:{},
    classList:{toggle(){}}, setAttribute(){},
    addEventListener(type, fn){this.listeners[type]=fn;}};
}
const calls = [];
const state = {rf_gain:210,squelch:32,preamp:0,att:false};
const context = vm.createContext({
  $: id => elements[id],
  api: async (url, method, body) => {
    if (method === 'POST') {
      calls.push(body);
      if (body.name === 'rf_gain' || body.name === 'squelch') state[body.name]=body.value;
    }
    return {...state};
  },
  msg: message => {throw Error(message);}
});
vm.runInContext(html.slice(start,end)+html.slice(bindStart,bindEnd), context);
const run = code => vm.runInContext(code, context);
(async () => {
  run('paintRigRxControls({rf_gain:210,squelch:32,preamp:0,att:false})');
  assert.equal(elements['rig-rf-gain'].value,'210');
  assert.equal(elements['rig-rf-gain-out'].textContent,'82%');
  assert.equal(elements['rig-sql'].value,'32');
  assert.equal(elements['rig-rf-gain'].disabled,false);
  elements['rig-rf-gain'].listeners.input();
  elements['rig-rf-gain'].value='150';
  run('paintRigRxControls({rf_gain:210,squelch:40,preamp:0,att:false})');
  assert.equal(elements['rig-rf-gain'].value,'150','poll must not overwrite editing');
  assert.equal(elements['rig-sql'].value,'40');
  await run("setRigRxControl('rf_gain',150)");
  assert.equal(calls[0].name,'rf_gain');
  assert.equal(calls[0].value,150);
  assert.equal(elements['rig-rf-gain'].value,'150');
  assert.equal(elements['rig-sql'].value,'32','RF gain leaves squelch unchanged');
  await run("setRigRxControl('squelch',80)");
  assert.equal(calls[1].name,'squelch');
  assert.equal(elements['rig-rf-gain'].value,'150');
  run('paintRigRxControls({rf_gain:null,squelch:0,preamp:null,att:null})');
  assert.equal(elements['rig-rf-gain'].disabled,true);
  assert.equal(elements['rig-sql'].disabled,false);
  assert.equal(elements['rig-rf-gain-out'].textContent,'—');
  console.log('Radio RF gain UI checks passed.');
})().catch(error => {console.error(error);process.exitCode=1;});
