import test from 'node:test';
import assert from 'node:assert/strict';
import {fieldLibrary} from '../app/static/studio3d-sampled-fields.mjs';

const row={id:'velocity',times:[0,1,3],coordinates:[.01,.02,.04],values:[-4,-2,0,0,2,4,4,6,8]};
test('preserves signed samples and interpolates both axes',()=>{
 const lib=fieldLibrary([row]);
 assert.equal(lib.sample('velocity',0,.01),-4);
 assert.equal(lib.sample('velocity',3,.04),8);
 assert.equal(lib.sample('velocity',.5,.015),-1);
 assert.equal(lib.sample('velocity',2,.03),5);
 assert.equal(lib.usage().velocity,4);
});
test('input arrays and domain cannot mutate stored samples; seek is repeatable',()=>{
 const source=structuredClone(row),lib=fieldLibrary([source]);
 source.values[0]=99;source.times[0]=99;
 assert.equal(lib.sample('velocity',0,.01),-4);
 lib.sample('velocity',3,.04);
 assert.equal(lib.sample('velocity',0,.01),-4);
 assert.throws(()=>lib.domain('velocity').time[0]=100,TypeError);
});
test('reject invalid values, duplicate fields, unknown names, and extrapolation',()=>{
 assert.throws(()=>fieldLibrary([{...row,coordinates:[.01,.01,.04]}]),/axis/);
 assert.throws(()=>fieldLibrary([{...row,values:[0]}]),/values/);
 assert.throws(()=>fieldLibrary([row,row]),/ID/);
 const lib=fieldLibrary([row]);
 assert.throws(()=>lib.sample('unknown',0,.01),/Unknown/);
 assert.throws(()=>lib.sample('velocity',4,.01),/extrapolation/);
 assert.throws(()=>lib.sample('velocity',0,.001),/extrapolation/);
});
test('empty optional data preserves old scenes',()=>assert.deepEqual(fieldLibrary().usage(),{}));

test('repeated midpoint reads do not count as spatial field coverage',()=>{
 const lib=fieldLibrary([row]);
 for(let i=0;i<50;i++)lib.sample('velocity',.5,.025);
 assert.deepEqual(lib.coverage().velocity,{reads:50,spatial_bins:1,normalized_span:0});
 lib.beginFrame();assert.deepEqual(lib.coverage(),{});
 for(let i=0;i<17;i++)lib.sample('velocity',.5,.01+.03*i/16);
 const c=lib.coverage().velocity;
 assert.equal(c.reads,17);assert.ok(c.spatial_bins>=15);assert.ok(c.normalized_span>.999);
});

test('normalized sampling covers actual stored endpoints, not nominal boundary',()=>{
 const lib=fieldLibrary([row]);
 assert.equal(lib.sampleAt('velocity',0,0),-4);
 assert.equal(lib.sampleAt('velocity',1,1),8);
 assert.throws(()=>lib.sampleAt('velocity',0,-.01),/Normalized/);
 assert.throws(()=>lib.sampleAt('velocity',1.01,1),/Normalized/);
 assert.throws(()=>lib.sample('velocity',0,0),/extrapolation/);
 const a=lib.profile('velocity',.5,17);
 assert.equal(a.length,17);assert.equal(a[0].coordinate,.01);
 assert.ok(Math.abs(a.at(-1).coordinate-.04)<1e-12);
 assert.equal(lib.coverage().velocity.spatial_bins,16);
 assert.throws(()=>a[0].value=100,TypeError);
 assert.throws(()=>lib.profile('velocity',.5,482),/resolution/);
});

test('frame-bound fields cannot confuse spatial coordinate and animation time',()=>{
 const lib=fieldLibrary([row]);
 assert.throws(()=>lib.currentField('velocity',.2),/scene update/);
 for(const p of [0,.37,1,.19,0]){
  lib.beginFrame(p);
  const values=lib.currentProfile('velocity',17);
  assert.equal(values.length,17);
  for(let i=0;i<17;i++)assert.equal(values[i].value,lib.sampleAt('velocity',p,i/16));
  assert.equal(lib.coverage().velocity.spatial_bins,16);
  assert.ok(lib.temporalCoverage().velocity.max_phase_error<1e-12);
  assert.equal(lib.currentField('velocity',.3),lib.sampleAt('velocity',p,.3));
 }
 assert.throws(()=>lib.currentField('velocity',.2,.8),/exactly/);
 assert.throws(()=>lib.currentField('velocity',-.01),/Normalized/);
 assert.throws(()=>lib.currentProfile('velocity',1),/resolution/);
});
test('reversed explicit-time coordinates are detectable independently of pixel motion',()=>{
 const lib=fieldLibrary([row]),p=.45;
 lib.beginFrame(p);
 // Exact failure pattern: time follows the spatial loop, space is constant.
 for(let i=0;i<=16;i++)lib.sampleAt('velocity',i/16,p);
 assert.equal(lib.coverage().velocity.spatial_bins,1);
 assert.equal(lib.coverage().velocity.normalized_span,0);
 const t=lib.temporalCoverage().velocity;
 assert.equal(t.phase_min,0);assert.equal(t.phase_max,1);
 assert.ok(t.max_phase_error>.5);
 lib.beginFrame(p);
 for(let i=0;i<=16;i++)lib.currentField('velocity',i/16);
 assert.equal(lib.coverage().velocity.spatial_bins,16);
 assert.ok(lib.temporalCoverage().velocity.max_phase_error<1e-12);
});

test('display mapping uses actual stored physical coordinates and immutable extrema',()=>{
 const src=structuredClone(row),lib=fieldLibrary([src]);
 assert.equal(lib.coordinate('velocity',0),.01);
 assert.ok(Math.abs(lib.coordinate('velocity',1)-.04)<1e-12);
 assert.equal(lib.coordinate('velocity',.5),.025);
 assert.deepEqual(lib.range('velocity'),[-4,8]);
 src.values[0]=-1000;src.coordinates[0]=0;
 assert.deepEqual(lib.range('velocity'),[-4,8]);
 assert.throws(()=>lib.range('velocity')[0]=99,TypeError);
 assert.throws(()=>lib.coordinate('velocity',1.01),/Normalized/);
 assert.throws(()=>lib.range('bad'),/Unknown/);
 lib.beginFrame(.45);
 for(let i=0;i<=16;i++){
  const u=i/16,x=lib.coordinate('velocity',u);
  assert.ok(Math.abs(lib.currentField('velocity',u)-lib.sample('velocity',1.35,x))<1e-12);
 }
});
