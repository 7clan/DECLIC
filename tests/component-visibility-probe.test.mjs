import test from 'node:test';import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {componentVisibility,selectCoverageView,selectCoverageViews,eventViewCoverage,legibilityCandidates} from '../app/static/component-visibility-probe.mjs';
test('visible and hidden parts distinguished; choose camera without changing geometry',()=>{
 const scene=new T.Scene(),target=new T.Group();target.name='internal';scene.add(target);
 target.add(new T.Mesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial()));
 const wall=new T.Mesh(new T.BoxGeometry(3,3,.1),new T.MeshBasicMaterial());wall.position.z=2;wall.name='opaque wall';scene.add(wall);
 const camera=new T.PerspectiveCamera(45,1,.1,50);
 function view(id,z){camera.position.set(0,0,z);camera.lookAt(0,0,0);camera.updateProjectionMatrix();return {id,coverage:componentVisibility(T,scene,camera,{target})}}
 const front=view('front',6),back=view('back',-6);
 assert.equal(front.coverage.components[0].visible_fraction,0);
 assert.ok(back.coverage.components[0].visible_fraction>0);
 assert.equal(selectCoverageView([front,back]).id,'back');
 assert.equal(wall.visible,true);assert.equal(wall.material.opacity,1);
});

test('nested parts are not credited to parent and hidden targets stay in coverage',()=>{
 const scene=new T.Scene(),outer=new T.Group(),inner=new T.Group();scene.add(outer);outer.add(inner);
 inner.add(new T.Mesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial()));
 const camera=new T.PerspectiveCamera(45,1,.1,50);camera.position.set(0,0,6);camera.lookAt(0,0,0);
 let r=componentVisibility(T,scene,camera,{outer,inner});
 assert.equal(r.components[0].owned_meshes,0);
 assert.equal(r.components[0].status,'no_owned_geometry');
 assert.equal(r.components[1].owned_meshes,1);
 inner.visible=false;r=componentVisibility(T,scene,camera,{outer,inner});
 assert.equal(r.components[1].status,'hidden_or_material_disabled');
 assert.equal(r.components[1].tested,0);
});
test('limited sampling is disclosed rather than pretending every mesh was inspected',()=>{
 const scene=new T.Scene(),root=new T.Group();scene.add(root);
 for(let i=0;i<5;i++){const o=new T.Mesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial());o.position.x=i;root.add(o)}
 const camera=new T.PerspectiveCamera(45,1,.1,50);camera.position.set(0,0,8);camera.lookAt(0,0,0);
 const r=componentVisibility(T,scene,camera,{root},{sampleLimit:2}).components[0];
 assert.equal(r.status,'partially_sampled');assert.equal(r.unsampled_meshes,3);
});

test('complementary views expose distinct parts and unresolved parts remain explicit',()=>{
 const v=(id,visible)=>({id,coverage:{components:['a','b','c'].map(k=>({id:k,tested:8,status:'sampled',visible_fraction:visible.includes(k)?0.5:0}))}});
 const r=selectCoverageViews([v('front',['a']),v('rear',['b'])],['a','b','c']);
 assert.deepEqual(r.selected.map(x=>x.id),['front','rear']);assert.deepEqual(r.uncovered,['c']);
 assert.deepEqual(selectCoverageViews([v('front',['a']),v('rear',['b'])],['a','b'],{maxViews:1}).uncovered,['b']);
});

test('visible at rest is not evidence of visibility during a required event',()=>{
 const row=(id,f)=>({id,tested:8,status:'sampled',visible_fraction:f});
 const front={id:'front',samples:[{phase:0,coverage:{components:[row('a',.8)]}},{phase:40,coverage:{components:[row('a',0)]}}]};
 const rear={id:'rear',samples:[{phase:40,coverage:{components:[row('a',.8)]}}]};
 const r=eventViewCoverage([front,rear],[{id:'a',phases:[0,40,80]}]);
 assert.deepEqual(r.selected.map(v=>v.id),['front','rear']);
 assert.deepEqual(r.uncovered,[{component:'a',phase:80}]);
});

test('small visible components are distinguished from legible-size candidates',()=>{
 const rows=legibilityCandidates({components:[{id:'tiny',visible:5,visible_sample_viewport_extent:[.005,.006]},{id:'large',visible:7,visible_sample_viewport_extent:[.1,.2]},{id:'sparse',visible:1,visible_sample_viewport_extent:[0,0]}]});
 assert.deepEqual(rows.map(r=>r.status),['small_sampled_extent','sampled_extent_above_threshold','unverified']);
});

test('orthographic camera measures off-axis occlusion along parallel rays',()=>{
 const scene=new T.Scene(),target=new T.Group();scene.add(target);target.position.x=2;
 target.add(new T.Mesh(new T.BoxGeometry(.4,.4,.4),new T.MeshBasicMaterial()));
 const wall=new T.Mesh(new T.BoxGeometry(.8,.8,.1),new T.MeshBasicMaterial());wall.position.set(2,0,3);scene.add(wall);
 const cam=new T.OrthographicCamera(-4,4,4,-4,.1,20);cam.position.set(0,0,8);cam.lookAt(0,0,0);cam.updateProjectionMatrix();
 assert.equal(componentVisibility(T,scene,cam,{target}).components[0].visible_fraction,0);
 wall.visible=false;assert.ok(componentVisibility(T,scene,cam,{target}).components[0].visible_fraction>0);
});

test('camera layers and per-face invisible materials do not create false occlusion',()=>{
 const scene=new T.Scene(),target=new T.Group();scene.add(target);target.add(new T.Mesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial()));
 const wall=new T.Mesh(new T.BoxGeometry(3,3,.1),new T.MeshBasicMaterial());wall.position.z=2;wall.layers.set(1);scene.add(wall);
 const cam=new T.PerspectiveCamera(45,1,.1,50);cam.position.z=6;cam.lookAt(0,0,0);cam.updateProjectionMatrix();
 assert.ok(componentVisibility(T,scene,cam,{target}).components[0].visible_fraction>0);
 cam.layers.enable(1);
 assert.equal(componentVisibility(T,scene,cam,{target}).components[0].visible_fraction,0);
 wall.material.visible=false;
 assert.ok(componentVisibility(T,scene,cam,{target}).components[0].visible_fraction>0);
});

test('duplicate event evidence cannot mask a missing phase',()=>{
 const c={id:'a',tested:8,status:'sampled',visible_fraction:.8};
 const v={id:'v',samples:[{phase:0,coverage:{components:[c]}},{phase:0,coverage:{components:[c]}}]};
 assert.throws(()=>eventViewCoverage([v],[{id:'a',phases:[0,40]}]),/duplicate/);
});


test('bounded camera combination improves on greedy coverage without geometry edits',()=>{
 const v=(id,ids)=>({id,coverage:{components:ids.map(k=>({id:k,tested:8,status:'sampled',visible_fraction:.8}))}});
 const r=selectCoverageViews([v('a',['1','2','3','4']),v('b',['1','2','5']),v('c',['3','4','6'])],['1','2','3','4','5','6'],{maxViews:2});
 assert.deepEqual(r.uncovered,[]);assert.equal(r.method,'bounded_exact_coverage');assert.deepEqual(r.selected.map(v=>v.id),['b','c']);
});


test('view selection can require measured readable component extent',()=>{
 const v=(id,extent)=>({id,coverage:{components:[{id:'part',tested:8,visible:6,status:'sampled',visible_fraction:.75,visible_sample_viewport_extent:[extent,extent]}]}});
 const r=selectCoverageViews([v('a-tiny',.005),v('b-readable',.08)],['part'],{maxViews:1,minExtent:.02});
 assert.deepEqual(r.selected.map(x=>x.id),['b-readable']);assert.deepEqual(r.uncovered,[]);
 assert.deepEqual(selectCoverageViews([v('a-tiny',.005)],['part'],{minExtent:.02}).uncovered,['part']);
});


test('an exposed silhouette does not credit an occluded mesh belonging to the same component',()=>{
 const scene=new T.Scene(),root=new T.Group();scene.add(root);
 const outer=new T.Mesh(new T.BoxGeometry(3,3,3),new T.MeshBasicMaterial()),inner=new T.Mesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial());root.add(outer,inner);
 const cam=new T.PerspectiveCamera(45,1,.1,30);cam.position.z=8;cam.lookAt(0,0,0);
 const coverage=componentVisibility(T,scene,cam,{root},{sampleLimit:24});const c=coverage.components[0];
 assert.equal(c.ray_hit_meshes,1);assert.equal(c.meshes_without_ray_hit,1);assert.ok(c.visible_fraction>0);
 assert.deepEqual(selectCoverageViews([{id:'front',coverage}],['root'],{requireAllMeshes:true}).uncovered,['root']);
});


test('zero draw range does not create measured surface samples',()=>{
 const scene=new T.Scene(),root=new T.Group();scene.add(root);
 const mesh=new T.Mesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial());root.add(mesh);mesh.geometry.setDrawRange(0,0);
 const cam=new T.PerspectiveCamera(45,1,.1,30);cam.position.z=5;cam.lookAt(0,0,0);
 const c=componentVisibility(T,scene,cam,{root}).components[0];assert.equal(c.tested,0);assert.equal(c.status,'unmeasured');
});


test('visible sample extent converts to viewport pixels without changing ray evidence',()=>{
 const scene=new T.Scene(),root=new T.Group();scene.add(root);root.add(new T.Mesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial()));
 const cam=new T.PerspectiveCamera(45,1,.1,30);cam.position.z=5;cam.lookAt(0,0,0);
 const r=componentVisibility(T,scene,cam,{root},{viewport:[800,600]}).components[0];assert.ok(r.visible_sample_extent_pixels[0]>0);assert.equal(r.visible_sample_extent_pixels[0],r.visible_sample_viewport_extent[0]*800);
});


test('screen legibility distinguishes small, unmeasured and large sampled extents',async()=>{
 const {screenLegibility}=await import('../app/static/component-visibility-probe.mjs');
 const rows=screenLegibility({components:[{id:'a',visible:4,visible_sample_extent_pixels:[3,30],owned_meshes:1,ray_hit_meshes:1},{id:'b',visible:0,visible_sample_extent_pixels:null,owned_meshes:1,ray_hit_meshes:0},{id:'c',visible:4,visible_sample_extent_pixels:[20,30],owned_meshes:2,ray_hit_meshes:1}]});
 assert.deepEqual(rows.map(r=>r.status),['small_sampled_extent','unmeasured','sampled_extent_meets_threshold']);assert.equal(rows[2].mesh_coverage_complete,false);
});


test('local clipping can expose an otherwise hidden inner mesh without changing the original geometry',()=>{
 const scene=new T.Scene(),outer=new T.Group(),inner=new T.Group();scene.add(outer,inner);
 const material=new T.MeshBasicMaterial({clippingPlanes:[new T.Plane(new T.Vector3(0,0,-1),0)]});outer.add(new T.Mesh(new T.BoxGeometry(3,3,3),material));inner.add(new T.Mesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial()));
 const cam=new T.PerspectiveCamera(45,1,.1,30);cam.position.z=8;cam.lookAt(0,0,0);
 const a=componentVisibility(T,scene,cam,{inner},{sampleLimit:12}).components[0],b=componentVisibility(T,scene,cam,{inner},{sampleLimit:12,respectLocalClipping:true}).components[0];
 assert.equal(a.ray_hit_meshes,0);assert.equal(b.ray_hit_meshes,1);
});


test('visual owner inventory includes geometry owned by nonphysical assembly',async()=>{
 const {visualOwnerInventory}=await import('../app/static/component-visibility-probe.mjs');
 const a=new T.Group(),b=new T.Group();b.add(new T.Mesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial()));
 const r=visualOwnerInventory({a,b},['a']);assert.deepEqual(r.excluded_visual_ids,['b']);assert.equal(r.rows[0].visual_participation,false);
});


test('audit distinguishes unmeasured visual owners from sampled meshes',async()=>{const {missingVisualCoverage}=await import('../app/static/component-visibility-probe.mjs');const r=missingVisualCoverage({rows:[{id:'a',meshes:2,declared_physical:false,visual_participation:true},{id:'b',meshes:1,declared_physical:true,visual_participation:true}]},{components:[{id:'b',tested:5,ray_hit_meshes:1}]});assert.deepEqual(r.map(x=>x.status),['not_evaluated','sampled_meshes_hit']);});


test('small sample budget is distributed across the mesh inventory',()=>{
 const scene=new T.Scene(),root=new T.Group();scene.add(root);
 for(let i=0;i<8;i++){const m=new T.Mesh(new T.BoxGeometry(.2,.2,.2),new T.MeshBasicMaterial());m.position.x=(i-3.5)*.4;root.add(m);}
 const cam=new T.PerspectiveCamera(45,1,.1,30);cam.position.z=8;cam.lookAt(0,0,0);
 const r=componentVisibility(T,scene,cam,{root},{sampleLimit:2}).components[0];assert.equal(r.sampled_meshes,2);assert.equal(r.unsampled_meshes,6);assert.equal(r.status,'partially_sampled');
});
