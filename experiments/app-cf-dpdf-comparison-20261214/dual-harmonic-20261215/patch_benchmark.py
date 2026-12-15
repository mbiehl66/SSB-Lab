from pathlib import Path
p=Path(__file__).parent
s=(p/'gate_benchmark.py').read_text()
s=s.replace('if len(clips)==20:break','if len(clips)==28:break')
s=s.replace("'sample','clip','utterance'","'sample','channel','clip','utterance'")
s=s.replace("(r['clip'],float(r['snr']),r['method'])","(r['channel'],r['clip'],float(r['snr']),r['method'])")
s=s.replace("methods=os.environ.get('METHODS','harmonic g1.5 g3 g4.5 g6 g9 guard6 slow6 adaptive').split();levels={-15:9,-12.5:9,-10:9,-7.5:9,-5:8}","methods=os.environ.get('METHODS','harmonic guard6 dual8 dual2').split();levels={-15:9,-12.5:9,-10:9,-7.5:9,-5:8,0:9,5:4,10:2};channel=os.environ.get('CHANNEL','stationary')")
a=s.index('   level=levels[snr];');b=s.index('\n   if not todo',a)
s=s[:a]+"   level=levels[snr];todo=[m for m in methods if (channel,cid,snr,m) not in existing]"+s[b:]
s=s.replace("clean*=.035/np.sqrt(p(clean[start:end]));rng=np.random.default_rng(91251+ci);", "if channel=='qsb':\n    phase=int(hashlib.sha256((uid+':qsb').encode()).hexdigest()[:8],16)/2**32*2*np.pi\n    clean*=10**((-10+10*np.cos(2*np.pi*np.arange(len(clean))/64000+phase))/20)\n   clean*=.035/np.sqrt(p(clean[start:end]));rng=np.random.default_rng(101251+ci);")
a=s.index("   y48=sig.resample_poly");b=s.index('    target=y[start:end]',a)
s=s[:a]+'''   y48=sig.resample_poly(mix,3,1).astype('f4');y48.tofile('in.f32');variants=['harmonic']+[m for m in ['dual8','dual2'] if m in todo];subprocess.check_output(['node',str(ROOT/'dual_trace.cjs'),'in.f32','cf_',str(level),*variants],text=True)
   yy={m:sig.resample_poly(np.fromfile('cf_'+m+'.f32',dtype='f4'),1,3)[:len(mix)] for m in variants}
   for m in todo:
    d=0
    if m=='NR off':y=mix
    elif m=='harmonic':y=yy[m]
    else:
     source=m if m.startswith('dual') else 'harmonic';trace=np.array(json.loads(Path('cf_'+source+'.json').read_text()));v,q=evidence(trace);y,d=gate(yy[source],trace,'guard6',v,q)
'''+s[b:]
s=s.replace("sample=os.environ['PHASE'],clip=cid","sample=os.environ['PHASE'],channel=channel,clip=cid")
(p/'dual_benchmark.py').write_text(s)
