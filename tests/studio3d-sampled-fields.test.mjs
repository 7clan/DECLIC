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
