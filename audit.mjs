import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
export function slots(s) {
  const count = Object.create(null);
  for (let i=0;i<s.length;) {
    const pair=s.slice(i,i+2);
    if(pair==='{{'||pair==='}}'){i+=2;continue}
    if(s[i]==='}') throw Error('unmatched closing brace');
    if(s[i]!=='{'){i++;continue}
    const m=/^\{([A-Za-z_][A-Za-z0-9_]*)\}/.exec(s.slice(i));
    if(!m) throw Error('unsupported or malformed placeholder');
    count[m[1]]=(count[m[1]]||0)+1; i+=m[0].length;
  }
  return count;
}
export function audit(source,target){
  for(const x of [source,target]) if(!x||typeof x!=='object'||Array.isArray(x)||Object.values(x).some(v=>typeof v!=='string')) throw Error('expected flat string catalog');
  const findings=[], accepted=[];
  const add=(id,rule)=>findings.push({id,rule});
  for(const id of Object.keys(source).sort()){
    if(!Object.hasOwn(target,id)){add(id,'missing-key');continue}
    const s=source[id],t=target[id];
    let a,b;
    try{a=slots(s);b=slots(t)}catch{add(id,'malformed-template');continue}
    if(s.trim()&&!t.trim()){add(id,'blank-translation');continue}
    const sig=x=>JSON.stringify(Object.entries(x).sort(([a],[b])=>a<b?-1:a>b?1:0));
    if(sig(a)!==sig(b)){add(id,'placeholder-contract');continue}
    accepted.push({id,rule:'reordered-placeholder',status:'structural-pass'});
  }
  for(const id of Object.keys(target).sort())if(!Object.hasOwn(source,id))add(id,'extra-key');
  return {findings,accepted,scope:'flat string catalogs; named placeholders only; linguistic quality not assessed'};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  try{const [a,b]=process.argv.slice(2);const r=audit(JSON.parse(readFileSync(a,'utf8')),JSON.parse(readFileSync(b,'utf8')));console.log(JSON.stringify(r,null,2));process.exitCode=r.findings.length?1:0}catch(e){console.error(e.message);process.exitCode=2}
}
