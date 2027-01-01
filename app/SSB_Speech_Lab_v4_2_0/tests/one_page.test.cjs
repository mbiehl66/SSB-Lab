// Runs the page's own keepOnePage() for several tabs that share one channel.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../ssb/interface/interface.html'),'utf8');
const code=html.slice(html.indexOf('let pageChannel=null;'),html.indexOf('keepOnePage();\nlet'));
assert.ok(code.includes('function keepOnePage()'));
function browser(){
 const channels=[];
 class BroadcastChannel{
  constructor(){channels.push(this);}
  postMessage(data){for(const c of [...channels])if(c!==this)c.onmessage?.({data});}
 }
 return (at,type='navigate',local=true)=>{
  const tab={left:null};
  tab.channel=new Function('window','BroadcastChannel','performance','isLocalHost','leavePage',code+'keepOnePage();return pageChannel;')(
   {BroadcastChannel},BroadcastChannel,{timeOrigin:at,getEntriesByType:()=>[{type}]},()=>local,
   text=>{tab.left=text;channels.splice(channels.indexOf(tab.channel),1);});
  return tab;
 };
}
test('a new page replaces an older one',()=>{const open=browser(),a=open(1),b=open(2);assert.match(a.left,/another tab/);assert.equal(b.left,null);});
test('an old page that reloads itself gives way to the current page',()=>{const open=browser(),a=open(1),b=open(2,'reload');assert.equal(a.left,null);assert.match(b.left,/another tab/);});
test('reloading the only page keeps it',()=>assert.equal(browser()(1,'reload').left,null));
test('restored tabs that announce themselves out of order leave one page',()=>{const open=browser(),b=open(2),a=open(1);assert.equal(b.left,null);assert.match(a.left,/another tab/);});
test('Quit stops the other local pages',()=>{const open=browser(),a=open(1);a.channel.onmessage({data:{type:'quit'}});assert.match(a.left,/has quit/);});
test('pages on other devices take no part',()=>{const open=browser(),a=open(1),b=open(2,'navigate',false);assert.equal(b.channel,null);assert.equal(a.left,null);});
