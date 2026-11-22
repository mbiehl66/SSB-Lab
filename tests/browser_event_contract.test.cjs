// Browser event-boundary tests use Node VM; no browser implementation needed.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const base = path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0/ssb/interface');
const html = fs.readFileSync(path.join(base,'interface.html'),'utf8');
const src = fs.readFileSync(path.join(base,'js/dom_events.js'),'utf8');

test('declarative event bindings register once for each original event',()=>{
  const calls = [];
  const elements = new Map();
  const doc = {
    querySelector(selector){
      assert.match(selector, /^\[data-ssb-handler="e\d+"\]$/);
      const id = selector.match(/"([^"]+)"/)[1];
      if(!elements.has(id))elements.set(id,{
        addEventListener(event, fn){calls.push({id,event,fn});}
      });
      return elements.get(id);
    }
  };
  vm.runInNewContext(src,{document:doc});
  assert.equal(calls.length,117);
  assert.equal(elements.size,115);
  assert.equal([...html.matchAll(/data-ssb-handler="e\d+"/g)].length,115);
  assert.ok(calls.some(x=>x.event==='click'));
  assert.ok(calls.some(x=>x.event==='pointerdown'));
  assert.ok(calls.some(x=>x.event==='keydown'));
});
