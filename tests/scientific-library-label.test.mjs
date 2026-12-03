import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizeLabelArguments} from '../app/static/studio3d-spatial.mjs';
test('common coordinate overload and canonical label arguments',()=>{
 const visual={isObject3D:true},options={priority:100};
 assert.deepEqual(normalizeLabelArguments(0,.4,0),{offset:[0,.4,0],visual:null,options:{}});
 assert.deepEqual(normalizeLabelArguments([1,2,3],visual,options),{offset:[1,2,3],visual,options});
 assert.deepEqual(normalizeLabelArguments({isVector3:true,toArray:()=>[1,2,3]},null,{}).offset,[1,2,3]);
 assert.throws(()=>normalizeLabelArguments(1,null,{}),/finite/);
});
