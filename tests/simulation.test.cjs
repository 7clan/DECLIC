const {test}=require('node:test'),assert=require('node:assert/strict');
const sim=require('../app/static/simulation.js'),{catalog,defaults}=require('../app/static/experiments.js'),{evaluate}=require('../app/static/experiment-math.js');
const falling=require('../app/static/falling-models.json').en;
test('both falling bodies share one frame and complete at the later impact',()=>{
 const v=sim.initialValues(falling);assert.equal(v.time,0);
 const equal=sim.endpoint(falling,v).time;
 let scene=sim.frame(falling,{...v,time:.2});assert.ok(scene.outputs[0].value<4&&scene.outputs[1].value<4);
 Object.assign(v,sim.editPatch(falling,'feather_h',.2));assert.equal(v.time,0);
 const end=sim.endpoint(falling,v).time;assert.ok(end<equal);
 scene=sim.frame(falling,{...v,time:.6});assert.equal(scene.outputs[1].value,0);assert.ok(scene.outputs[0].value>0&&scene.outputs[0].value<4);
 scene=sim.frame(falling,{...v,time:end});assert.ok(scene.outputs[0].value<1e-8&&scene.outputs[1].value<1e-8);
});
test('race starts at zero and slower racer continues to finish; speed and elapsed time are independent',()=>{
 const p=catalog().race,v=defaults(p);assert.equal(v.time,0);
 assert.equal(sim.endpoint(p,v).time,20);
 let scene=sim.frame(p,{...v,time:12});const moving=scene.objects.filter(x=>x.o.kind==='circle');
 assert.equal(moving[0].attrs.cx,535);assert.ok(moving[1].attrs.cx<535);
 scene=sim.frame(p,{...v,time:20});assert.ok(scene.objects.filter(x=>x.o.kind==='circle').every(x=>x.attrs.cx===535));
 assert.equal(sim.nextTime(2,4,.25,20),3);assert.equal(sim.nextTime(19,9,1,20),20);
 assert.deepEqual(sim.editPatch(p,'runner',4),{time:0,runner:4});
 assert.equal(sim.endpoint(p,{...v,runner:1}).limited,true);
});
test('static beam, genetics, and ohm models have no accidental clock',()=>{
 for(const id of ['beam','genetics','ohm','albedo','truss']){const p=catalog()[id],v=defaults(p);assert.equal(sim.endpoint(p,v),null);assert.ok(sim.frame(p,v).objects.length);}
 const p=catalog().ohm;assert.deepEqual(sim.editPatch(p,'voltage',18),{voltage:18});
});
test('arbitrary time-dependent model uses one atomic frame, optional duration and explicit invalid-frame errors',()=>{
 const p={clock:'t',duration:2,variables:[{id:'t',value:1,min:0,max:4},{id:'x0',min:0,max:100,value:10}],objects:[{kind:'circle',color:'blue',x:['+','$x0',['*',20,'$t']],y:100,r:5},{kind:'rect',color:'green',x:['+',100,['*',10,'$t']],y:100,w:10,h:10}],outputs:[{label:'Position',unit:'m',expr:['+','$x0',['*',20,'$t']]}]};
 const v=sim.initialValues(p);assert.equal(v.t,0);const f=sim.frame(p,{...v,t:1});assert.equal(f.objects[0].attrs.cx,30);assert.equal(f.objects[1].attrs.x,110);assert.equal(f.outputs[0].value,30);assert.equal(sim.endpoint(p,v).time,2);
 p.outputs[0].expr=['/',1,['-','$t',1]];assert.throws(()=>sim.frame(p,{...v,t:1}));assert.equal(v.t,0);
});

test('optional completion metadata is advisory and never confuses an observation window with physical completion',()=>{
 const p={clock:'t',variables:[{id:'t',min:0,max:6,value:0},{id:'speed',min:0,max:1,value:0}]};const v=sim.initialValues(p);assert.deepEqual(sim.endpoint(p,v),{time:6,limited:false,explicit:false});p.duration=['/',1,'$speed'];assert.deepEqual(sim.endpoint(p,v),{time:6,limited:false,explicit:false});p.duration=9;assert.deepEqual(sim.endpoint(p,v),{time:6,limited:true,explicit:true});
});


test('overflowing force remains proportional, labels use same computed result',()=>{
 const plan={variables:[{id:'P',value:12,min:0,max:20}],outputs:[{id:'RA',label:'Reaction',unit:'kN',expr:['/','$P',2]}],objects:[
 {kind:'arrow',x1:50,y1:250,x2:50,y2:['-',250,['*',60,'$RA']],color:'green'},
 {kind:'text',x:50,y:10,text:'R=$RA kN',text_parts:['R=',{expr:['/','$P',2]},' kN']},
 {kind:'polygon',points:[[50,250],[35,280],[65,280]],color:'ink'}
 ]};
 const s=sim.frame(plan,{P:12});assert.equal(s.objects[0].attrs.y2,-110);assert.equal(s.outputs[0].value,6);assert.equal(s.objects[1].o.text,'R=6 kN');assert.ok(s.viewBox[1]<-110);
 const changed=sim.frame(plan,{P:18});assert.equal(changed.objects[0].attrs.y2,-290);assert.equal(changed.objects[1].o.text,'R=9 kN');assert.deepEqual(s.viewBox,changed.viewBox);
});
