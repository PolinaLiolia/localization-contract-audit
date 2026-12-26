import { readFileSync, statSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
// Parse the intentionally flat JSON grammar without silently dropping duplicate keys.
export function parseCatalog(text) {
  const out = Object.create(null);
  let i = 0;
  const skip = () => { while (i < text.length && /[ \t\r\n]/.test(text[i])) i++; };
  const take = c => { skip(); if (text[i++] !== c) throw Error('invalid flat string catalog'); };
  const stringToken = /"(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9A-Fa-f]{4}))*"/y;
  const string = () => {
    skip(); stringToken.lastIndex = i;
    const m = stringToken.exec(text);
    if (!m) throw Error('expected JSON string');
    i = stringToken.lastIndex;
    return JSON.parse(m[0]);
  };
  take('{'); skip();
  if (text[i] === '}') i++;
  else for (;;) {
    const key = string();
    if (Object.hasOwn(out, key)) throw Error('duplicate catalog key');
    take(':'); out[key] = string(); skip();
    if (text[i] === '}') { i++; break; }
    take(',');
  }
  skip(); if (i !== text.length) throw Error('invalid trailing JSON');
  return out;
}
function readCatalog(path) {
  const info = statSync(path);
  if (!info.isFile() || info.size > 2 * 1024 * 1024) throw Error('expected a regular catalog file up to 2 MiB');
  return parseCatalog(new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(readFileSync(path)));
}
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
  try{const [a,b]=process.argv.slice(2);const r=audit(readCatalog(a),readCatalog(b));console.log(JSON.stringify(r,null,2));process.exitCode=r.findings.length?1:0}catch(e){console.error(e.message);process.exitCode=2}
}
