// Returns interface.html joined with its page/ sources, as the server serves it.
const fs=require('node:fs'),path=require('node:path');
const folder=path.join(__dirname,'../ssb/interface');
module.exports=()=>fs.readFileSync(path.join(folder,'interface.html'),'utf8')
 .replace(/^\/\* @include (page\/[\w-]+\.(?:js|css)) \*\/\n/gm,(_,name)=>fs.readFileSync(path.join(folder,name),'utf8'));
