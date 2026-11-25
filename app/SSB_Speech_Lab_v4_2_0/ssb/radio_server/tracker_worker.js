/* Independent tracking process: no audio processing or playback. */
'use strict';
const readline=require('node:readline');
const TrackingBank=require('./tracking_bank.js');
let bank, config;
function handle(m){
 if(m.op==='init'){config=m.config;bank=new TrackingBank(config);return {ok:true};}
 if(!bank)throw Error('Tracker not initialized');
 if(m.op==='reset'){bank=new TrackingBank(config);return {ok:true};}
 if(m.op!=='scans')throw Error('Unknown operation');
 let result=null;
 for(const [kind,db] of m.scans)result=bank.scan(kind,db);
 return {ok:true,tracker:result};
}
readline.createInterface({input:process.stdin,crlfDelay:Infinity}).on('line',line=>{
 try{process.stdout.write(JSON.stringify(handle(JSON.parse(line)))+'\n');}
 catch(e){process.stdout.write(JSON.stringify({ok:false,error:String(e)})+'\n');}
});
