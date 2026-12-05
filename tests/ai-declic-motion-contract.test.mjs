import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {assembleGraph} from '../app/static/studio3d-graph.mjs';
import {spatialTools} from '../app/static/studio3d-spatial.mjs';
const root=(process.env.DECLIC_LOCAL_PROOF_DIR||'ai-declic-proof')+'/';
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
  for(const p of Array.from({length:81},(_,i)=>i/80)){
   graph.update(p);
   const expectedWorld=new Map();
   const byId=new Map(result.graph.parts.map(r=>[r.id,r]));
   const expectedLocal=new Map();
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
    expectedLocal.set(row.id,new T.Matrix4().compose(new T.Vector3(...position),expected,new T.Vector3(1,1,1)));
    report.push({case:name,id:row.id,phase:p,position:object.position.toArray(),quaternion:object.quaternion.toArray(),expected_position:position,expected_quaternion:expected.toArray()});
   }
   // Independently compose parent-local expected transforms from the source
   // contract, rather than comparing a child to a position it authored itself.
   function world(id){
     if(expectedWorld.has(id))return expectedWorld.get(id);
     const local=expectedLocal.get(id),parent=byId.get(id).parent_id;
     const value=parent?world(parent).clone().multiply(local):local.clone();
     expectedWorld.set(id,value);return value;
   }
   for(const row of rows){
     const object=graph.parts[row.id];object.updateWorldMatrix(true,false);
     const actual=object.matrixWorld.elements,expected=world(row.id).elements;
     assert.ok(actual.every((x,i)=>near(x,expected[i])),name+' '+row.id+' world transform '+p);
   }
  }
 });
}
test.after(()=>fs.writeFileSync(root+'numeric-motion-report.json',JSON.stringify({checks:report.length,observations:report,scope:'81-phase local and independent hierarchical world transforms; controlled source contracts, not arbitrary scientific dynamics'},null,2)));
