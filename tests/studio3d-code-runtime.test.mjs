import test from 'node:test';
import assert from 'node:assert/strict';
import {buildScene} from '../app/static/studio3d-code-runtime.mjs';

for(const [name,code] of [
 ['direct bindings','const g=new THREE.Group();scene.add(g);api.bounds([0,0,0],2);return p=>g.x=p;'],
 ['destructured context','const {THREE,scene,api}=arguments[0];const g=new THREE.Group();scene.add(g);api.bounds([0,0,0],2);return p=>g.x=p;'],
 ['positional namespace','const T=arguments[0],s=arguments[1],a=arguments[2];const g=new T.Group();s.add(g);a.bounds([0,0,0],2);return p=>g.x=p;'],
 ['locally declared aliases','const THREE=arguments[0].THREE;let scene=arguments[1];const api=arguments[2];const g=new THREE.Group();scene.add(g);api.bounds([0,0,0],2);return p=>g.x=p;'],
 ['explicit context','const {THREE:T,scene:s,api:a}=context;const g=new T.Group();s.add(g);a.bounds([0,0,0],2);return p=>g.x=p;']
]){
 test(name,()=>{
  const THREE={Group:class {x=0;}},objects=[],bounds=[];
  const update=buildScene(code,THREE,{add:g=>objects.push(g)},{bounds:(...a)=>bounds.push(a)});
  assert.equal(objects.length,1);assert.equal(bounds.length,1);
  for(const p of [.2,.8,.1]){update(p);assert.equal(objects[0].x,p);}
 });
}
test('invalid code raises instead of reporting success',()=>{
 assert.throws(()=>buildScene('const x=;',{}, {}, {}),SyntaxError);
});
test('strict mode remains active',()=>{
 assert.throws(()=>buildScene('unexpectedGlobal=1;',{}, {}, {}),ReferenceError);
});

for(const [name,code] of [
 ['anonymous builder function','function(p){const {THREE,scene,api}=arguments[0];const g=new THREE.Group();scene.add(g);api.bounds([0,0,0],2);return p=>g.x=p;}'],
 ['named builder function','function make(THREE,scene,api){const g=new THREE.Group();scene.add(g);api.bounds([0,0,0],2);return p=>g.x=p;};'],
 ['destructuring arrow builder','({THREE,scene,api})=>{const g=new THREE.Group();scene.add(g);api.bounds([0,0,0],2);return p=>g.x=p;}'],
 ['positional arrow builder','(THREE,scene,api)=>{const g=new THREE.Group();scene.add(g);api.bounds([0,0,0],2);return p=>g.x=p;};'],
 ['parenthesized builder','(function(){const g=new THREE.Group();scene.add(g);api.bounds([0,0,0],2);return p=>g.x=p;})'],
 ['builder with comments','/* builder */ function(){const g=new THREE.Group();scene.add(g);api.bounds([0,0,0],2);return p=>g.x=p;} /* end */']
]){
 test(name,()=>{
  const THREE={Group:class {x=0;}},objects=[],bounds=[];
  const update=buildScene(code,THREE,{add:g=>objects.push(g)},{bounds:(...a)=>bounds.push(a)});
  assert.equal(objects.length,1);assert.equal(bounds.length,1);
  for(const p of [.2,.8,.1]){update(p);assert.equal(objects[0].x,p);}
 });
}
test('a runtime error does not cause a second execution',()=>{
 let calls=0;
 assert.throws(()=>buildScene('function(){scene.add({});throw new Error("failed");}',{},{add:()=>calls++},{}),/failed/);
 assert.equal(calls,1);
});
test('ordinary single-expression bodies still execute once',()=>{
 let calls=0;
 buildScene('scene.add({});',{}, {add:()=>calls++},{});
 assert.equal(calls,1);
});
