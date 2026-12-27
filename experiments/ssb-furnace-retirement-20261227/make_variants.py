from pathlib import Path
import shutil
root=Path('validation')
for variant in ['fast','soft','both','gated']:
 dst=root/('furnace_'+variant)
 shutil.copytree(root/'app',dst,dirs_exist_ok=True)
 if variant in ['fast','both']:
  p=dst/'ssb/interference/receiver_notch_bank.js'
  s=p.read_text();old='n.mixDepth+=this.alpha*(n.depth-n.mixDepth);'
  assert s.count(old)==1
  p.write_text(s.replace(old,"const alpha=n.kind==='furnace'&&n.depth===0?1-Math.exp(-1/(this.fs*.010)):this.alpha;\n      n.mixDepth+=alpha*(n.depth-n.mixDepth);"))
 if variant in ['soft','both']:
  p=dst/'ssb/interference/furnace_comb.js';s=p.read_text()
  old='depth:Math.max(.35,Math.min(1,p.score/8))'
  assert s.count(old)==1
  p.write_text(s.replace(old,'depth:Math.max(.15,Math.min(1,Math.pow(p.score/8,2)))'))
 if variant=='gated':
  shutil.copyfile(root/'furnace_exp/old_furnace.js',dst/'ssb/interference/furnace_comb.js')
import subprocess
for variant in ['fast','both']:
 subprocess.run(['python3',str(root/('furnace_'+variant)/'build_worklets.py')],check=True)
 subprocess.run(['python3',str(root/('furnace_'+variant)/'build_worklets.py'),'--check'],check=True)
