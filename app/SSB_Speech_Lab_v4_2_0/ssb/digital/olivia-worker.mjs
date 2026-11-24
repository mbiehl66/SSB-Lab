// SPDX-License-Identifier: GPL-3.0-or-later
import { OliviaDecoder } from './olivia.mjs';
let decoder;
self.onmessage = ({data}) => {
 try {
  if(data.type==='start'){
   decoder=new OliviaDecoder(data.options);
   self.postMessage({type:'ready'});
  }else if(data.type==='audio'&&decoder){
   const text=decoder.process(data.samples);
   self.postMessage({type:'result',text,offset:decoder.freqOffsetHz,snr:decoder.snr});
  }
 }catch(error){self.postMessage({type:'error',message:String(error.message||error)});}
};
