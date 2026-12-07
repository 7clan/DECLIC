'use strict';
const assert=require('node:assert/strict');
const acorn=require(process.env.DECLIC_ACORN||'acorn');
const {prove}=require('./feature_recovery.cjs');
const cases=[
 ['curve2','const path=[];for(let j=0;j<8;j++){path.push([Math.cos(j),Math.sin(j)]);}const a=api.extrude([[0,0],[1,0],[0,1]],1,m);',1,8],
 ['profile2','const section=[];for(let j=0;j<5;j++){section.push([j/4,j]);}const a=api.revolve([[0,0],[1,2]],m);',1,5],
 ['path3','const path=[];for(let j=0;j<6;j++){path.push([j,j*j,0]);}const a=api.sweep([[0,0,0],[1,1,1]],1,m);',1,6],
 ['consumed','const p=[];p.push([1,2]);p.push([2,3]);const a=api.revolve(p,m);',0,0],
 ['ambiguous','const p=[];p.push([1,2]);p.push([2,3]);const a=api.revolve([[0,0],[1,1]],m);const b=api.extrude([[0,0],[1,0],[0,1]],1,m);',0,0],
 ['unknown','const p=[];p.push([unknown,2]);p.push([2,3]);const a=api.revolve([[0,0],[1,1]],m);',1,0]
];
for(const [id,module_code,count,points] of cases){
 const r=prove(acorn,[{id,module_code}])[0];assert.equal(r.candidates.length,count,id);
 assert.equal(r.candidates[0]?.recovered_points?.length||0,points,id);
}
console.log('6 generic numeric feature controls passed; not scientific reconstruction.');
