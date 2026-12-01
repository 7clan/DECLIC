import test from 'node:test';
import assert from 'node:assert/strict';
import {fitDistance,placeCallouts} from '../app/static/studio3d-layout.mjs';
test('camera fits arbitrary projected geometry in portrait and landscape',()=>{
 for(const points of [[[2,3,1],[-4,-2,-1]],[[.1,.2,0],[.4,-.3,.5]],[[20,1,2],[-20,-1,-2]]]){
  for(const aspect of [.6,1,1.8]){
   const ty=.39,d=fitDistance(points,ty,aspect);
   for(const [x,y,z] of points){assert.ok(d>z);assert.ok(Math.abs(x)/(d-z)<=ty*aspect);assert.ok(Math.abs(y)/(d-z)<=ty);}
  }
 }
});
test('callouts stay in frame and do not overlap for clustered anchors',()=>{
 for(const [width,height] of [[650,350],[320,380]]){
  const result=placeCallouts(Array.from({length:6},(_,i)=>({id:i,x:width/2+i,y:height/2,w:90,h:24})),width,height);
  assert.equal(result.length,6);
  for(const a of result){assert.ok(a.x>=0&&a.y>=0&&a.x+a.w<=width&&a.y+a.h<=height);
   for(const b of result.filter(b=>b.id!==a.id))assert.ok(a.x+a.w<=b.x||b.x+b.w<=a.x||a.y+a.h<=b.y||b.y+b.h<=a.y);}
 }
});
test('invalid or oversized labels are skipped without disrupting valid labels',()=>{
 assert.deepEqual(placeCallouts([{id:0,x:NaN,y:4,w:30,h:30},{id:1,x:40,y:40,w:1000,h:20},{id:2,x:80,y:80,w:40,h:20}],300,200).map(x=>x.id),[2]);
});

import {motionPixelFraction,selectMotionView} from '../app/static/studio3d-inspection.mjs';
test('motion view scoring ignores alpha and requires repeatable real pixel change',()=>{
 const a=new Uint8Array([0,0,0,255,0,0,0,255]);
 const b=new Uint8Array([18,0,0,255,0,0,0,0]);
 assert.equal(motionPixelFraction(a,b),.5);
 const defaultView={camera:[.72,.42,1],differences:[.0001,.0002,.0001,.0002]};
 const flash={camera:[0,.22,1],differences:[.9,0,0,0]};
 const useful={camera:[Math.PI/2,.22,1],differences:[.009,.012,.008,.01]};
 assert.deepEqual(selectMotionView([defaultView,flash,useful]).camera,useful.camera);
 assert.deepEqual(selectMotionView([defaultView,flash]).camera,defaultView.camera);
 assert.equal(selectMotionView([]),null);
});
