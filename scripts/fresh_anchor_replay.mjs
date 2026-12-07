import fs from 'node:fs';
import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {assembleGraph} from '../app/static/studio3d-graph.mjs';
import {spatialTools} from '../app/static/studio3d-spatial.mjs';
const root=process.argv[2],variant=process.argv[3];
const code=JSON.parse(fs.readFileSync(root+'/actual-arm.json')).lesson.world_code;
const prefix='return api.assembleGraph(';
assert.ok(code.startsWith(prefix)&&code.endsWith(');'));
const data=JSON.parse(code.slice(prefix.length,-2));
const api={...spatialTools(T),bounds:()=>{},label:()=>{}};
const model=assembleGraph(T,new T.Scene(),api,data);
const pairs=data.parts.filter(p=>p.attachment?.face==='anchor');
assert.ok(pairs.length>0);
const rows=[];
for(let i=0;i<=80;i++){
 model.update(i/80);
 for(const p of pairs){
  const a=p.attachment, child=model.parts[p.id],target=model.parts[a.target_id];
  const e=child.localToWorld(new T.Vector3(...a.child_anchor)).distanceTo(target.localToWorld(new T.Vector3(...a.target_anchor)));
  rows.push({phase:i,child:p.id,target:a.target_id,error:e});
 }
}
const max=Math.max(...rows.map(x=>x.error));
fs.writeFileSync(root+'/anchor-measurements.json',JSON.stringify({variant,pairs:pairs.length,phases:81,observations:rows.length,maximum_anchor_error:max,rows,attachment_receipts:model.inspect().attachment_receipts},null,2));
console.log({variant,max,observations:rows.length});
if(variant==='before')assert.ok(max>1);
else assert.ok(max<1e-7);
