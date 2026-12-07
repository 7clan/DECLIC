import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {assembleGraph,bounds} from '../app/static/studio3d-graph.mjs';
import {spatialTools} from '../app/static/studio3d-spatial.mjs';
const shape=(kind,size=[1,1,1])=>({kind,size,radius:.5,height:1,inner_radius:.25,tube_radius:.1,color:'#4488cc',opacity:1,offset:[0,0,0],rotation:[0,0,0]});
const part=(id,parent_id,more={})=>({id,parent_id,local_offset:[0,0,0],rotation:[0,0,0],shapes:[shape('box')],module_code:'',physical:true,attachment:null,label:'',expose:false,...more});
test('relative attachment, declared hierarchy and deterministic motion',()=>{
 const scene=new T.Scene();let framing;
 const api={...spatialTools(T),bounds:(c,r)=>framing=[c,r],label:()=>{}};
 const a=assembleGraph(T,scene,api,{parts:[part('support',null,{rotation:[0,0,.3],shapes:[shape('box',[4,1,3])]}),part('moving','support',{attachment:{target_id:'support',face:'top',gap:.1}})],motion_code:'parts.moving.position.x+=2*p;'});
 const child=a.parts.moving;
 assert.equal(child.parent,a.parts.support);
 const boxA=bounds(T,a.parts.support.getObjectByName('geometry')),boxB=bounds(T,child.getObjectByName('geometry'));
 assert.ok(Math.abs(boxB.min.y-boxA.max.y-.1)<1e-6);
 a.update(.5);const x=child.position.x;a.update(1);a.update(.5);assert.equal(child.position.x,x);
 assert.ok(framing[1]>1);assert.equal(a.inspect().parts.length,2);
});
test('custom geometry and disconnected assembly are retained',()=>{
 const scene=new T.Scene(),api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const a=assembleGraph(T,scene,api,{parts:[part('first',null,{shapes:[],module_code:'return new THREE.Mesh(new THREE.TorusGeometry(1,.2),new THREE.MeshBasicMaterial());'}),part('second',null,{local_offset:[10,0,0],shapes:[shape('sphere')]})],motion_code:''});
 assert.deepEqual(a.inspect().isolated_ids,['first','second']);
 assert.equal(a.parts.second.position.x,10);
});
test('empty physical module is reported',()=>{
 const scene=new T.Scene(),api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 assert.throws(()=>assembleGraph(T,scene,api,{parts:[part('empty',null,{shapes:[],module_code:'const x=1;'})],motion_code:''}),/No geometry/);
});


test('inventory counts constructed geometry even when hidden',()=>{
 const scene=new T.Scene(),api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const a=assembleGraph(T,scene,api,{parts:[part('base',null),part('hidden',null,{shapes:[shape('sphere'),shape('box')]})],motion_code:'parts.hidden.visible=false;'});
 const inventory=a.inspect().inventory;
 assert.equal(inventory.find(x=>x.id==='hidden').meshes,2);
 assert.equal(inventory.find(x=>x.id==='base').geometry_objects,1);
});


test('compiled behavior drives assembled graph instead of free motion code',()=>{
 const scene=new T.Scene();let framing;
 const api={...spatialTools(T),bounds:(c,r)=>framing=[c,r],label:()=>{}};
 const data={parts:[part('marker',null)],motion_code:'throw new Error("legacy code must not execute")',behavior:{state_variables:[{id:'t',domain:[0,1],unit:'s'}],anchors:[],constraints:[{id:'move',type:'custom_expression',target_component_id:'marker',params:{target_property:'position.x',ir:['bin','*',['num',3],['var','t']]}}],events:[],execution_order:['t','move']}};
 const a=assembleGraph(T,scene,api,data);
 a.update(.5);assert.equal(a.parts.marker.position.x,1.5);
 assert.equal(a.inspect().behavior.states.t,.5);
 assert.equal(a.inspect().transforms[0].position[0],1.5);
});

test('rest frames use assembled attachment pose and local bounds',()=>{
 const scene=new T.Scene(),api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const a=assembleGraph(T,scene,api,{parts:[part('base',null,{rotation:[0,0,.4]}),part('child','base',{attachment:{target_id:'base',face:'top',gap:.3}})],motion_code:'parts.child.position.x+=3*p;'});
 const rest=a.inspect().rest_frames.find(x=>x.id==='child');
 const world=a.parts.child.localToWorld(new T.Vector3(0,0,0));
 assert.deepEqual(rest.matrix_world.slice(12,15),world.toArray());
 assert.ok(Math.abs(rest.local_bounds.min[0]+.5)<1e-8);
 a.update(1);
 assert.deepEqual(a.inspect().rest_frames.find(x=>x.id==='child'),rest);
 assert.notDeepEqual(a.parts.child.getWorldPosition(new T.Vector3()).toArray(),world.toArray());
});

import {applyInspectionCutaway,restoreInspectionCutaway,fitPhysicalDistance,layoutMarginLabels} from '../app/static/studio3d-inspection.mjs';
test('moving core in static enclosure is detected, shared material stays immutable',()=>{
 const scene=new T.Scene(),api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const a=assembleGraph(T,scene,api,{parts:[part('outer',null,{shapes:[shape('box',[5,5,5])]}),part('inner',null),part('outside',null,{local_offset:[10,0,0]})],motion_code:'parts.inner.position.y=p;'});
 assert.deepEqual(a.inspectionShells.map(x=>x.id),['outer']);
 const mesh=a.inspectionMeshes[0],core=a.parts.inner.getObjectByName('geometry').children[0];
 core.material=mesh.material;const original=mesh.material;
 const saved=applyInspectionCutaway(a.inspectionMeshes);
 assert.equal(mesh.material.opacity,.2);assert.equal(mesh.material.depthWrite,false);assert.equal(core.material,original);assert.equal(original.opacity,1);
 restoreInspectionCutaway(saved);assert.equal(mesh.material,original);
});
test('moving outer assembly is not treated as a static shell',()=>{
 const scene=new T.Scene(),api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const a=assembleGraph(T,scene,api,{parts:[part('outer',null,{shapes:[shape('box',[5,5,5])]}),part('inner','outer')],motion_code:'parts.outer.position.x=p;parts.inner.position.y=p;'});
 assert.deepEqual(a.inspectionShells,[]);
});
test('camera fit includes all corners and margin labels stay outside projected content',()=>{
 const b=new T.Box3(new T.Vector3(-1,-2,-1),new T.Vector3(1,2,1));
 const d=fitPhysicalDistance(T,b,new T.Vector3(),new T.Vector3(0,0,1),42,1.4,true);
 assert.ok(d>2/Math.tan(21*Math.PI/180)+1);
 const r=layoutMarginLabels([{id:1,x:300,y:80,w:100,h:20},{id:2,x:300,y:80,w:100,h:20},{id:3,x:700,y:90,w:100,h:20}],{left:250,right:750},1000,500);
 assert.equal(r.length,3);assert.ok(r.every(x=>x.left+x.w<250||x.left>750));
 assert.ok(r[0].top+20<r[1].top);
});

test('missing physical labels get stable fallback and crowded margins keep priority',()=>{
 const scene=new T.Scene(),labels=[];
 const api={...spatialTools(T),bounds:()=>{},label:(...args)=>labels.push(args)};
 assembleGraph(T,scene,api,{parts:[part('root',null),part('inner_piece','root'),part('helper','root',{physical:false,shapes:[]})],motion_code:''});
 assert.deepEqual(labels.map(x=>x[0]),['root','inner piece']);
 assert.ok(labels[0][4].priority>labels[1][4].priority);
 const items=Array.from({length:20},(_,id)=>({id,x:250,y:80,w:160,h:20,priority:id}));
 const rows=layoutMarginLabels(items,{left:200,right:500},700,150);
 assert.ok(rows.length>0&&rows.length<=8&&rows.some(r=>r.id===19));
 const fallback=layoutMarginLabels(items,{left:10,right:190},200,120);
 assert.equal(fallback.length,1);assert.equal(fallback[0].id,19);assert.equal(fallback[0].edge_fallback,true);
});

test('margin labels remain on-screen for off-screen projected bounds and extreme viewports',()=>{
 const items=[{id:1,x:-300,y:-200,w:180,h:25,priority:2},{id:2,x:1600,y:1600,w:180,h:25}];
 for(const width of [80,90,200,320,1280])for(const height of [60,120,500])for(const rect of [{left:-500,right:0},{left:width+100,right:width+800},{left:-100,right:width+100},{left:20,right:width-20}]){
  for(const r of layoutMarginLabels(items,rect,width,height)){
   assert.ok(r.left>=8&&r.left+r.w<=width-8+1e-9);
   assert.ok(r.top>=8&&r.top+r.h<=height-8+1e-9);
  }
 }
});


test('procedural geometry uses stable independent component-local random streams',()=>{
 const originalRandom=Math.random;
 const code='for(let i=0;i<12;i++){const m=new THREE.Mesh(new THREE.SphereGeometry(.06,8,8),new THREE.MeshBasicMaterial());m.position.set(Math.random(),Math.sin(Math.PI/2)*Math.random(),Math.random());group.add(m);}';
 const randomPart=id=>part(id,null,{shapes:[],module_code:code});
 const build=ids=>assembleGraph(T,new T.Scene(),{...spatialTools(T),bounds:()=>{},label:()=>{}},{parts:ids.map(randomPart),motion_code:''});
 const a=build(['particles_a','particles_b']);
 // An extra unrelated component and reordering must not perturb either stream.
 const b=build(['unrelated','particles_b','particles_a']);
 const positions=(scene,id)=>scene.parts[id].getObjectByName('geometry').children.map(m=>m.position.toArray());
 const rest=(scene,id)=>scene.inspect().rest_frames.find(f=>f.id===id);
 for(const id of ['particles_a','particles_b']){
  assert.deepEqual(positions(a,id),positions(b,id));
  assert.deepEqual(rest(a,id),rest(b,id));
  assert.equal(positions(a,id).length,12);
  assert.ok(positions(a,id).flat().every(v=>v>=0&&v<1));
  assert.ok(new Set(positions(a,id).map(p=>p.join(','))).size>1);
 }
 assert.notDeepEqual(positions(a,'particles_a'),positions(a,'particles_b'));
 assert.equal(Math.random,originalRandom);
});

test('geometry capability receipts record real calls, not declarations or unused helpers',()=>{
 const a=assembleGraph(T,new T.Scene(),{...spatialTools(T),bounds:()=>{},label:()=>{}},{parts:[part('profile',null,{shapes:[],module_code:'group.add(api.revolve([[0,0],[.5,0],[.5,1],[0,1]],new THREE.MeshBasicMaterial()));'}),part('primitive',null)],motion_code:''});
 assert.deepEqual(a.inspect().geometry_capabilities,[{id:'profile',calls:{revolve:1}},{id:'primitive',calls:{}}]);
 assert.deepEqual(a.inspect().geometry_capabilities,a.inspect().geometry_capabilities);
});

test('actual helper failure identifies component and exact input contract',()=>{
 const api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 assert.throws(()=>assembleGraph(T,new T.Scene(),api,{parts:[part('curve',null,{shapes:[],module_code:'group.add(api.sweep([new THREE.Vector2(0,0),new THREE.Vector2(1,0)],.1,new THREE.MeshBasicMaterial()));'})],motion_code:''}),/Geometry component curve helper sweep: Point dimension at index 0/);
});

test('hybrid AI motion uses disposable poses and preserves actual geometry across seeks',()=>{
 const scene=new T.Scene(),api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const a=assembleGraph(T,scene,api,{parts:[part('base',null),part('arm','base',{local_offset:[2,0,0]})],motion_mode:'ai_authored_transform_only',motion_code:'parts.base.rotation.z=p; parts.arm.position.x += p; parts.arm.add(new THREE.Group());'});
 const inventory=a.inspect().inventory;const rest=a.inspect().rest_frames;
 a.update(.5);const first=a.inspect();
 assert.equal(first.motion_mode,'ai_authored_transform_only');
 assert.equal(first.behavior,null);
 assert.ok(Math.abs(first.transforms.find(x=>x.id==='arm').position[0]-2.5*Math.cos(.5))<1e-9);
 assert.equal(a.parts.arm.children.length,1);
 a.update(1);a.update(.5);
 assert.deepEqual(a.inspect().transforms,first.transforms);
 assert.deepEqual(a.inspect().inventory,inventory);assert.deepEqual(a.inspect().rest_frames,rest);
});

test('enclosure metadata never registers local clipping or alters materials on solids',()=>{
 const registered=[],scene=new T.Scene(),api={...spatialTools(T,{onExpose:e=>registered.push(e)}),bounds:()=>{},label:()=>{}};
 const model=assembleGraph(T,scene,api,{parts:[part('support',null,{expose:true}),part('driven','support',{local_offset:[2,0,0],expose:true,shapes:[],module_code:'group.add(api.extrude([[0,0],[1,0],[1,1]],.2,"#cbd5e1"));'})],motion_code:'parts.driven.rotation.z=6*p;'});
 assert.equal(registered.length,0);
 assert.deepEqual(model.inspectionShells.map(x=>x.id),['support','driven']);
 for(let i=0;i<=80;i++){
  model.update(i/80);
  for(const o of Object.values(model.parts))o.getObjectByName('geometry').traverse(m=>{if(m.isMesh){assert.ok(!m.material.clippingPlanes?.length);assert.equal(m.material.opacity,1);}});
 }
 const saved=applyInspectionCutaway(model.inspectionMeshes);assert.equal(saved.length,2);
 restoreInspectionCutaway(saved);
 for(const o of Object.values(model.parts))o.getObjectByName('geometry').traverse(m=>{if(m.isMesh){assert.ok(!m.material.clippingPlanes?.length);assert.equal(m.material.opacity,1);}});
});
test('deliberate module-local exposure still registers its own clipping plane',()=>{
 const registered=[],api={...spatialTools(T,{onExpose:e=>registered.push(e)}),bounds:()=>{},label:()=>{}};
 const model=assembleGraph(T,new T.Scene(),api,{parts:[part('outer',null,{shapes:[],module_code:'const m=new THREE.Mesh(new THREE.BoxGeometry(4,4,4),new THREE.MeshStandardMaterial());group.add(m);api.expose(m,[0,0,0]);'})],motion_code:''});
 assert.equal(registered.length,1);
 assert.equal(model.parts.outer.getObjectByName('geometry').children[0].material.clippingPlanes.length,1);
});

test('compatibility compiles body and explicit synchronous wrappers in the real graph',()=>{
 const build=(module_code,motion_code)=>assembleGraph(T,new T.Scene(),{...spatialTools(T),bounds:()=>{},label:()=>{}},{parts:[part('body',null,{shapes:[],module_code})],motion_mode:'ai_authored_transform_only',motion_code});
 const code='group.add(new THREE.Mesh(new THREE.BoxGeometry(1,1,1),new THREE.MeshStandardMaterial()));';
 const a=build(code,'parts.body.position.x=p;');
 const b=build('function(THREE, group, api) { '+code+' }','(THREE,parts,api,p)=>{parts.get("body").position.x=p;}');
 a.update(.75);b.update(.75);
 assert.deepEqual(a.inspect().inventory,b.inspect().inventory);
 assert.deepEqual(a.inspect().transforms,b.inspect().transforms);
 assert.equal(b.inspect().compatibility.geometry[0].form,'explicit_wrapper');
 assert.equal(b.inspect().compatibility.motion_form,'explicit_wrapper');
 assert.throws(()=>build('function(THREE, group, api) { invalid # }',''),/Geometry component body module:/);
 assert.throws(()=>build(code,'function(THREE,parts,api,p) { invalid # }'),/Motion compile:/);
 assert.throws(()=>build(code,'parts.no_such_body.position.x=p;'),/Motion execution/);
});


test('redundant direct-parent offset and explicit anchor are applied only once across 81 poses',()=>{
 const api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const a=assembleGraph(T,new T.Scene(),api,{parts:[
 part('mount',null,{rotation:[.1,0,.3]}),
 part('member','mount',{local_offset:[0,1.2,0],rotation:[0,0,.4],attachment:{target_id:'mount',face:'top',gap:0,child_anchor:[0,0,0],target_anchor:[0,1.2,0]}}),
 part('tip','member',{local_offset:[0,2,0],attachment:{target_id:'member',face:'top',gap:0,child_anchor:[0,0,0],target_anchor:[0,2,0]}})
 ],motion_mode:'ai_authored_transform_only',motion_code:'parts.member.rotation.z=.4+p;parts.tip.rotation.z=p;'});
 assert.equal(a.inspect().attachment_receipts.length,2);
 for(let i=0;i<=80;i++){
  a.update(i/80);
  for(const [child,parent,anchor] of [['member','mount',[0,1.2,0]],['tip','member',[0,2,0]]]){
   const c=a.parts[child].getWorldPosition(new T.Vector3());
   const t=a.parts[parent].localToWorld(new T.Vector3(...anchor));
   assert.ok(c.distanceTo(t)<1e-7);
  }
 }
});
test('a different intentional offset remains a post-snap displacement',()=>{
 const api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const a=assembleGraph(T,new T.Scene(),api,{parts:[part('mount',null),part('member','mount',{local_offset:[.2,0,0],attachment:{target_id:'mount',face:'top',gap:0,child_anchor:[0,0,0],target_anchor:[0,.5,0]}})],motion_code:''});
 assert.equal(a.inspect().attachment_receipts.length,0);
 assert.ok(Math.abs(a.parts.member.position.x-.2)<1e-7);
});

test('explicit anchor with repeated parent offset is applied once across 81 poses',()=>{
 const api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const a=assembleGraph(T,new T.Scene(),api,{parts:[
 part('mount',null,{rotation:[.1,0,.3]}),
 part('member','mount',{local_offset:[2,0,0],rotation:[0,0,.4],attachment:{target_id:'mount',face:'anchor',gap:0,child_anchor:[0,0,0],target_anchor:[2,0,0]}}),
 part('tip','member',{local_offset:[1.5,0,0],attachment:{target_id:'member',face:'anchor',gap:0,child_anchor:[0,0,0],target_anchor:[1.5,0,0]}})
 ],motion_mode:'ai_authored_transform_only',motion_code:'parts.member.rotation.z=.4+p;parts.tip.rotation.z=p;'});
 assert.equal(a.inspect().attachment_receipts.length,2);
 for(let i=0;i<=80;i++){
  a.update(i/80);
  for(const [child,parent,anchor] of [['member','mount',[2,0,0]],['tip','member',[1.5,0,0]]]){
   const c=a.parts[child].getWorldPosition(new T.Vector3());
   const q=a.parts[parent].localToWorld(new T.Vector3(...anchor));
   assert.ok(c.distanceTo(q)<1e-7,'explicit duplicate anchor separation at phase '+i);
  }
 }
});
test('nonduplicate explicit-anchor offset remains intentional',()=>{
 const api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const a=assembleGraph(T,new T.Scene(),api,{parts:[part('mount',null),part('member','mount',{local_offset:[.2,0,0],attachment:{target_id:'mount',face:'anchor',gap:0,child_anchor:[0,0,0],target_anchor:[1,0,0]}})],motion_code:''});
 assert.equal(a.inspect().attachment_receipts.length,0);
 assert.ok(Math.abs(a.parts.member.position.x-1.2)<1e-7);
});

test('single-owner placement is independent of duplicate offsets and arbitrary rotated coordinate frames',()=>{
 const api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 let seed=731;
 const random=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
 const vec=()=>Array.from({length:3},()=>random()*8-4);
 for(let n=0;n<64;n++){
  const anchor=vec(),childAnchor=vec(),offset=vec();
  const m=assembleGraph(T,new T.Scene(),api,{placement_contract:'single_owner_v1',parts:[
   part('root',null,{local_offset:vec(),rotation:vec()}),
   part('target','root',{local_offset:vec(),rotation:vec(),shapes:[shape(n%2?'sphere':'box')]}),
   part('child','root',{local_offset:offset,rotation:vec(),attachment:{target_id:'target',face:'anchor',gap:0,child_anchor:childAnchor,target_anchor:anchor}}),
   part('free','root',{local_offset:offset})
  ],motion_code:''});
  assert.ok(m.parts.child.localToWorld(new T.Vector3(...childAnchor)).distanceTo(m.parts.target.localToWorld(new T.Vector3(...anchor)))<1e-7);
  assert.deepEqual(m.parts.free.position.toArray(),offset);
 }
});
test('single-owner face placement retains explicit gap without adding redundant offsets',()=>{
 const api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const m=assembleGraph(T,new T.Scene(),api,{placement_contract:'single_owner_v1',parts:[part('root',null),part('child','root',{local_offset:[2,3,4],attachment:{target_id:'root',face:'top',gap:.25}})],motion_code:''});
 assert.ok(Math.abs(m.parts.child.position.y-1.25)<1e-7);
 assert.equal(m.parts.child.position.x,0);
});
