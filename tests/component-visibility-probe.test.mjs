import test from 'node:test';import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {componentVisibility,selectCoverageView} from '../app/static/component-visibility-probe.mjs';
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
