import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {assembleGraph} from '../app/static/studio3d-graph.mjs';
import {spatialTools} from '../app/static/studio3d-spatial.mjs';
const root='ai-declic-proof/';
const contracts=JSON.parse(fs.readFileSync(root+'expected-contracts.json','utf8'));
const report=[];
const near=(a,b)=>Math.abs(a-b)<1e-7;
for(const [name,rows] of Object.entries(contracts)){
 test('source motion contract: '+name,()=>{
  const result=JSON.parse(fs.readFileSync(root+name+'.json','utf8'));
  const code=result.lesson.world_code;
  const prefix='return api.assembleGraph(';
  assert.ok(code.startsWith(prefix)&&code.endsWith(');'));
  const data=JSON.parse(code.slice(prefix.length,-2));
  const graph=assembleGraph(T,new T.Scene(),{...spatialTools(T),bounds:()=>{},label:()=>{}},data);
  for(const p of [0,.125,.25,.5,.75,.875,1]){
   graph.update(p);
   for(const row of rows){
    const object=graph.parts[row.id];
    assert.ok(object);
    const axis='xyz'.indexOf(row.axis),position=[...row.offset];
    const magnitude=row.unit==='degrees'?row.amplitude*Math.PI/180:row.amplitude;
    let angle=0;
    if(row.motion==='slide')position[axis]+=magnitude*Math.sin(2*Math.PI*p);
    else if(row.motion==='spin')angle=magnitude*p;
    else if(row.motion==='oscillate')angle=magnitude*Math.sin(2*Math.PI*p);
    const v=new T.Vector3();v.setComponent(axis,1);
    const expected=new T.Quaternion().setFromAxisAngle(v,angle);
    assert.ok(object.position.toArray().every((x,i)=>near(x,position[i])),name+' '+row.id+' position '+p);
    assert.ok(near(Math.abs(object.quaternion.dot(expected)),1),name+' '+row.id+' angle '+p);
    assert.ok(object.scale.toArray().every(x=>near(x,1)),name+' '+row.id+' scale');
    report.push({case:name,id:row.id,phase:p,position:object.position.toArray(),quaternion:object.quaternion.toArray(),expected_position:position,expected_quaternion:expected.toArray()});
   }
  }
 });
}
test.after(()=>fs.writeFileSync(root+'numeric-motion-report.json',JSON.stringify({checks:report.length,observations:report,scope:'local transforms, not full scientific dynamics'},null,2)));
