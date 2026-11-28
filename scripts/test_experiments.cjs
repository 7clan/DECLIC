const assert=require('node:assert/strict');
const {evaluate,catalog,defaults,results,suggest}=require('../app/static/experiments.js');
const c=catalog();
const vals=(id,changes={})=>results(c[id],{...defaults(c[id]),...changes}).map(x=>x.value);
assert.deepEqual(vals('albedo'),[510,90]);
assert.deepEqual(vals('albedo',{albedo:10}),[60,540]);
assert.deepEqual(vals('race',{bike:5,runner:10}),[20,10]);
assert.deepEqual(vals('truss',{braces:0}),[4,-1]);
assert.deepEqual(vals('truss',{braces:2}),[6,1]);
assert.deepEqual(vals('beam',{load:12,pos:6}),[3,9]);
assert.deepEqual(vals('ohm',{voltage:12,resistance:4}),[3,36]);
assert.equal(vals('fall',{height:20,g:10,time:1})[1],5);
assert.ok(Math.abs(vals('genetics',{p:.5}).reduce((a,b)=>a+b,0)-100)<1e-8);
for(const [id,p] of Object.entries(c)){
  for(const mode of ['min','max','value']){
    const v=Object.fromEntries(p.variables.map(x=>[x.id,x[mode]]));
    results(p,v);
    for(const o of p.objects)for(const [k,e] of Object.entries(o))if(!['kind','color','text'].includes(k))evaluate(e,v);
  }
}
for(const bad of [['/',1,0],['pow',2,999],['evil',1],['+',1], '$unknown', ['sqrt',-1]])assert.throws(()=>evaluate(bad,{}));
assert.equal(suggest('explique le treillis'),'truss');
assert.equal(suggest('Albedo of asphalt'),'albedo');
console.log('PASS: all seven model formulas, boundary values, safe arithmetic, topic suggestions');
