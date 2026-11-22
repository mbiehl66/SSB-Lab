function logSolarDiagnostics(result,notches){
 const now=Date.now();const signature=result.mode+'|'+result.lines+'|'+(result.held||0);
 if(now-live.solarLastLog<950 && live.solarLastSignature===signature)return;
 live.solarLastLog=now;live.solarLastSignature=signature;
 live.solarLog.push({t:new Date(now).toISOString(),mode:result.mode||'unknown',spacing:result.spacing,
  active:result.active??0,held:result.held||0,notches:(notches||[]).map(n=>({freq:+n.freq.toFixed(2),width:+n.width.toFixed(2),depth:+n.depth.toFixed(3)})),
  events:result.events||{}});
 if(live.solarLog.length>6000)live.solarLog.splice(0,1000);
}
function saveSolarDiagnostics(){
 const quote=x=>'"'+String(x??'').replace(/"/g,'""')+'"';
 const rows=['time_utc,mode,spacing_hz,observed,held,frequencies_hz,widths_hz,depths,locks,reacquisitions,expirations'];
 for(const r of live.solarLog)rows.push([r.t,r.mode,r.spacing??'',r.active,r.held,
  r.notches.map(n=>n.freq).join(';'),r.notches.map(n=>n.width).join(';'),r.notches.map(n=>n.depth).join(';'),
  r.events.locks||0,r.events.reacquired||0,r.events.expired||0].map(quote).join(','));
 const url=URL.createObjectURL(new Blob([rows.join('\n')+'\n'],{type:'text/csv'}));
 const a=document.createElement('a');a.href=url;a.download='SSB_solar_diagnostics_'+new Date().toISOString().replace(/[:.]/g,'-')+'.csv';
 document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function renderSnr(value,label){
 const txt=$('snr-text'),bar=$('snr-bar'),track=$('snr-track');
 if(!txt||!bar||!track)return;
 const clamped=Math.max(-30,Math.min(30,value));
 if(live.snrShown!=null&&Math.abs(clamped-live.snrShown)<0.1)return;
 live.snrShown=clamped;
 const shown=Math.abs(clamped)<0.05?0:clamped;
 txt.textContent=(shown>0?'+':'')+shown.toFixed(1)+' dB';
 bar.style.width=(((clamped+30)/60)*100).toFixed(1)+'%';
 bar.dataset.level=shown<-6?'low':(shown<10?'mid':'high');
 track.setAttribute('aria-valuenow',clamped.toFixed(1));
 const el=$('snr-label');if(el&&el.textContent!==label)el.textContent=label;
}
function clearSnrMeter(){
 live.snrHist=null;live.snrValue=null;live.snrShown=null;live.snrLastAt=null;
 const txt=$('snr-text'),bar=$('snr-bar'),track=$('snr-track'),el=$('snr-label');
 if(txt)txt.textContent='— dB';
 if(bar){bar.style.width='0%';bar.dataset.level='idle';}
 if(track)track.setAttribute('aria-valuenow','-30');
 if(el)el.textContent='In-band S/N (no signal)';
}
function updateSnrMeter(d,bins,fftHz){
 if(!d){clearSnrMeter();return;}
 const low=Math.max(120,Number($('band_low').value)),high=processingHighHz();
 const k0=Math.max(1,Math.ceil(low/fftHz)),k1=Math.min(bins-2,Math.floor(high/fftHz));
 if(k1<=k0){clearSnrMeter();return;}
 const bandKey=low+'|'+high;
 if(live.snrBandKey!==bandKey){
  live.snrBandKey=bandKey;live.snrHist=null;live.snrValue=null;
  live.snrShown=null;live.snrLastAt=null;
  const txt=$('snr-text');if(txt)txt.textContent='— dB';
 }
 // In-band bin powers from the processed analyser, so the estimate follows
 // the signal after blanking, bandpass, notches and enhancement.
 const powers=[];
 let P=0;
 for(let k=k0;k<=k1;k++){
  const v=d[k];
  if(!Number.isFinite(v))continue;
  const p=Math.pow(10,v/10);
  powers.push(p);P+=p;
 }
 if(powers.length<8||!(P>0)){clearSnrMeter();return;}
 const meanDb=10*Math.log10(P/powers.length);
 if(meanDb<-100){clearSnrMeter();return;}
 // Noise density from the lower quartile. Speech and tones occupy a minority
 // of the passband, so the lower quartile stays on the noise distribution even
 // when the total in-band level is high. 4.4 is the measured mean/quartile
 // ratio of the analyser's smoothed 16384-point periodogram for broadband
 // noise. Clamping to the mean prevents a rising signal from inflating the
 // noise estimate, so noise-only audio sits at the -30 dB floor while a
 // genuine -5 dB S/N still reads about -5.
 powers.sort((a,b)=>a-b);
 const quartile=powers[Math.floor((powers.length-1)*0.25)];
 const mean=P/powers.length;
 const nf=Math.min(mean,quartile*4.4);
 if(!(nf>0)){clearSnrMeter();return;}
 const noise=nf*powers.length;
 const ratio=P/Math.max(noise,1e-30);
 const frameSnr=Math.max(-30,10*Math.log10(Math.max(ratio-1,0.001)));
 live.snrHist=live.snrHist||[];
 live.snrHist.push(frameSnr);
 if(live.snrHist.length>3)live.snrHist.shift();
 if(live.snrHist.length<2)return;
 const sorted=live.snrHist.slice().sort((a,b)=>a-b);
 const smoothSnr=sorted[Math.floor((sorted.length-1)*0.5)];
 // Fast time-based smoothing: about a 0.22 s time constant at the 100 ms scan.
 // Three-frame median rejects a single bad FFT frame without adding lag.
 const now=performance.now();
 const dt=live.snrLastAt==null?.1:Math.max(.02,Math.min(.3,(now-live.snrLastAt)/1000));
 live.snrLastAt=now;
 const alpha=1-Math.exp(-dt/0.22);
 live.snrValue=live.snrValue==null?smoothSnr:live.snrValue+(smoothSnr-live.snrValue)*alpha;
 renderSnr(live.snrValue,'In-band S/N after filtering (est., 0.3 s, 0 dB centre)');
}
