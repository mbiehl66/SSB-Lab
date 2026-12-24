// Regression coverage for the combined radio RF/SQL slider.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, '../ssb/interface/interface.html'), 'utf8');
const start = html.indexOf('let rxControlBusy=');
const end = html.indexOf('let txControlBusy=', start);
const bindStart = html.indexOf("$('rig-rf-sql').addEventListener('input'");
const bindEnd = html.indexOf('pollRigRxControls();setInterval', bindStart);
assert.ok(start >= 0 && end > start && bindStart > end && bindEnd > bindStart);
const elements = {};
for (const id of ['rig-rf-sql','rig-rf-sql-out','rig-rx-gain']) {
  elements[id] = {value:'', disabled:false, textContent:'', listeners:{}, attrs:{},
    classList:{toggle(){}}, setAttribute(k,v){this.attrs[k]=v;},
    addEventListener(type, fn){this.listeners[type]=fn;}};
}
const calls = [];
const state = {rf_gain:255,squelch:0,preamp:0,att:false};
const context = vm.createContext({
  $: id => elements[id],
  api: async (url, method, body) => {
    if (method === 'POST') {
      calls.push(body);
      if (body.name === 'rf_sql') {
        state.rf_gain=255+Math.min(0,body.value);
        state.squelch=Math.max(0,body.value);
      }
    }
    return {...state};
  },
  msg: message => {throw Error(message);}
});
vm.runInContext(html.slice(start,end)+html.slice(bindStart,bindEnd), context);
const run = code => vm.runInContext(code, context);
(async () => {
  run('paintRigRxControls({rf_gain:255,squelch:0,preamp:0,att:false})');
  assert.equal(elements['rig-rf-sql'].value,'0');
  assert.equal(elements['rig-rf-sql-out'].textContent,'RF 100% · SQL open');
  run('showRigRfSql(-128)');
  assert.equal(elements['rig-rf-sql-out'].textContent,'RF 50%');
  run('showRigRfSql(128)');
  assert.equal(elements['rig-rf-sql-out'].textContent,'SQL 50%');
  elements['rig-rf-sql'].listeners.input();
  elements['rig-rf-sql'].value='-128';
  run('paintRigRxControls({rf_gain:255,squelch:0,preamp:0,att:false})');
  assert.equal(elements['rig-rf-sql'].value,'-128','poll must not overwrite editing');
  await run("setRigRxControl('rf_sql',-128)");
  assert.equal(calls[0].name,'rf_sql');
  assert.equal(elements['rig-rf-sql'].value,'-128');
  await run("setRigRxControl('rf_sql',128)");
  assert.equal(elements['rig-rf-sql'].value,'128');
  await run("setRigRxControl('rf_sql',0)");
  assert.equal(elements['rig-rf-sql'].value,'0');
  run('paintRigRxControls({rf_gain:100,squelch:80,preamp:0,att:false})');
  assert.match(elements['rig-rf-sql-out'].textContent,/RF 39% · SQL 31%/);
  run('paintRigRxControls({rf_gain:null,squelch:0,preamp:null,att:null})');
  assert.equal(elements['rig-rf-sql'].disabled,true);
  console.log('Combined RF/SQL UI checks passed.');
})().catch(error => {console.error(error);process.exitCode=1;});
