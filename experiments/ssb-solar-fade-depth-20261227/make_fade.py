from pathlib import Path
import shutil
src=Path('validation/app')
dst=Path('validation/fade_app')
shutil.copytree(src,dst,dirs_exist_ok=True)
p=dst/'ssb/interference/solar_comb.js'
s=p.read_text()
old='width:Math.max(8,8+this.marginHz),\n        depth:1'
new='width:Math.max(8,8+this.marginHz),\n        depth:Math.exp(-Math.max(0,t.missed-1)/3)'
assert s.count(old)==1
p.write_text(s.replace(old,new))
