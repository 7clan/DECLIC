import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {evaluateIR,buildBehavior} from '../app/static/physical-behavior-runtime.mjs';
const num=x=>['num',x],vr=x=>['var',x];
const near=(a,b,t=1e-8)=>assert.ok(Math.abs(a-b)<t, a+' != '+b);
const state=(id,domain,unit='rad')=>({id,domain,unit,rate_per_second:1,cyclic:false});
const group=()=>new T.Group();
function mechanism(){
 const parts={frame:group(),driver:group(),slider:group(),rod:group()};
 const scene=new T.Scene();Object.values(parts).forEach(o=>scene.add(o));
 const pin=group();pin.position.x=1;parts.driver.add(pin);
 const data={state_variables:[state('theta',[0,4*Math.PI])],derived_state_variables:[],events:[],anchors:[
 {id:'origin',component_id:'frame',local_point:[0,0,0]},
 {id:'pin',component_id:'driver',local_point:[1,0,0]},
 {id:'wrist',component_id:'slider',local_point:[0,0,0]}],
 constraints:[
 {id:'rotate',type:'driven_rotation',target_component_id:'driver',params:{state_var_id:'theta',axis:[0,0,1],ratio:1,offset:0}},
 {id:'guide',type:'guided_translation',target_component_id:'slider',params:{guide_origin:'origin',guide_axis:[0,1,0],guide_space:'world',target_anchor_id:'wrist',driver_anchor_id:'pin',link_length:4,branch:1}},
 {id:'bridge',type:'two_anchor_connection',target_component_id:'rod',params:{anchor_a_id:'pin',anchor_b_id:'wrist',local_endpoint_a:[0,-2,0],local_endpoint_b:[0,2,0],stretch_mode:'rigid'}}],
 execution_order:['theta','rotate','guide','bridge']};
 return {parts,data};
}
test('math errors identify exact instruction path and state',()=>{
 for(const ir of [['bin','/',num(1),num(0)],['call','sqrt',num(-1)],['call','exp',num(1000)]]){
  assert.throws(()=>evaluateIR(['bin','+',vr('t'),ir],{t:3}),e=>e.irPath==='0.3'&&e.stateSnapshot.t===3);
 }
});
test('coupled linkage, same-frame anchors, two revolutions and seek determinism',()=>{
 const {parts,data}=mechanism();const r=buildBehavior(T,parts,data);
 for(let i=0;i<=120;i++){const f=r.update(i/120);near(f.measurements.bridge.joint_separation_a,0);near(f.measurements.bridge.joint_separation_b,0);near(f.measurements.bridge.actual_link_length,4);near(f.measurements.guide.axis_deviation,0);}
 near(r.update(1).measurements.rotate.commanded_angle_rad,4*Math.PI);
 const before=r.update(.123);r.update(.9);assert.deepEqual(r.update(.123),before);
});
test('impossible rigid bridge reports residual, never stretches',()=>{
 const {parts,data}=mechanism();data.constraints[1].params.link_length=5;
 const f=buildBehavior(T,parts,data).update(.25);
 near(f.measurements.bridge.actual_link_length,4);near(f.measurements.bridge.length_residual,1);near(f.measurements.bridge.joint_separation_b,1);
 assert.deepEqual(parts.rod.scale.toArray(),[1,1,1]);
});
test('derived state and sampled predicate event activate without stale lag',()=>{
 const parts={indicator:group()};
 const data={state_variables:[state('t',[0,1],'s')],derived_state_variables:[{id:'voltage',unit:'V',ir:['bin','*',num(5),vr('t')]}],constraints:[],anchors:[],
 events:[{id:'on',predicate:{ir:['cmp','>',vr('voltage'),num(2.5)]},target_component_id:'indicator',effect:'visibility_toggle',effect_params:{active:true,inactive:false}}],
 execution_order:['t','voltage','on']};
 const r=buildBehavior(T,parts,data);r.update(.51);assert.equal(parts.indicator.visible,true);r.update(.49);assert.equal(parts.indicator.visible,false);
 const s=r.sample(101).event_stats.on;assert.equal(s.fire_count,1);near(s.first_trigger_state.progress,.51);near(s.active_duration_ratio,.495);
});
test('bounded vertex sampling is absolute, not cumulative',()=>{
 const g=group(),mesh=new T.Mesh(new T.PlaneGeometry(2,2,4,4),new T.MeshBasicMaterial());g.add(mesh);
 const data={state_variables:[state('t',[0,1],'s')],constraints:[{id:'wave',type:'spatial_expression',target_component_id:'field',params:{max_vertices:100,max_displacement:.2,displacement_axis:[0,0,1],ir:['bin','*',num(.1),['call','sin',['bin','-',vr('x'),vr('t')]]]}}],events:[],anchors:[],execution_order:['t','wave']};
 const r=buildBehavior(T,{field:g},data);r.update(.4);const a=Array.from(mesh.geometry.attributes.position.array);r.update(.8);r.update(.4);assert.deepEqual(Array.from(mesh.geometry.attributes.position.array),a);assert.ok(a.some((x,i)=>i%3===2&&Math.abs(x)>0));
});
test('runtime fault identifies node and restores transform',()=>{
 const parts={object:group()};const data={state_variables:[state('t',[0,1],'s')],constraints:[{id:'move',type:'custom_expression',target_component_id:'object',params:{target_property:'position.x',ir:num(2)}},{id:'bad',type:'custom_expression',target_component_id:'object',params:{target_property:'position.y',ir:['bin','/',num(1),num(0)]}}],events:[],anchors:[],execution_order:['t','move','bad']};
 const r=buildBehavior(T,parts,data);assert.throws(()=>r.update(.5),e=>e.nodeId==='bad'&&e.irPath==='0'&&e.stateSnapshot.t===.5);near(parts.object.position.x,0);
});

test('causal audit catches stationary moving-driver anchor, and restores requested phase',()=>{
 const {parts,data}=mechanism();data.anchors[1].local_point=[0,0,.15];const r=buildBehavior(T,parts,data);
 const before=r.update(.37),q=parts.driver.quaternion.toArray();
 const a=r.causalAudit(.37,81);
 assert.equal(a.frames.length,81);assert.equal(a.errors.length,0);
 assert.ok(a.frames.every(f=>Math.hypot(...f.anchor_positions.pin.map((v,i)=>v-a.frames[0].anchor_positions.pin[i]))<1e-7));
 assert.ok(a.probes.some(p=>p.deltas.driver.rotation>0&&p.deltas.slider.position<1e-7));
 assert.deepEqual(parts.driver.quaternion.toArray(),q);
 assert.deepEqual(r.update(.37),before);
});
test('causal audit observes nested robotic arm, without treating base pivot as a moving driver',()=>{
 const {parts,data}=mechanism();parts.driver.add(parts.rod);const r=buildBehavior(T,parts,data);
 const a=r.causalAudit(.2,81);
 assert.equal(a.frames.length,81);
 assert.ok(a.frames.some(f=>Math.abs(f.anchor_positions.pin[1])>.5));
 assert.ok(a.probes.some(p=>p.deltas.slider.position>1e-5));
});
test('causal audit observes state dependent material through event intervention',()=>{
 const lamp=group();lamp.add(new T.Mesh(new T.BoxGeometry(),new T.MeshStandardMaterial({emissive:0})));
 const data={state_variables:[state('voltage',[0,1],'V')],constraints:[],anchors:[],events:[{id:'pulse',target_component_id:'lamp',effect:'emissive_pulse',effect_params:{color:'#ff0000',intensity:2},state_var_id:'voltage',active_intervals:[[.3,.8]]}],execution_order:['voltage','pulse']};
 const a=buildBehavior(T,{lamp},data).causalAudit(.2);
 assert.equal(a.frames.length,81);assert.ok(a.probes.some(p=>p.source_id==='pulse'&&p.deltas.lamp.material>1));
});
test('causal audit measures membrane vertices rather than object translation',()=>{
 const g=group();g.add(new T.Mesh(new T.PlaneGeometry(2,2,4,4),new T.MeshBasicMaterial()));
 const data={state_variables:[state('t',[0,1],'s')],constraints:[{id:'wave',type:'spatial_expression',target_component_id:'field',params:{max_vertices:100,max_displacement:.2,displacement_axis:[0,0,1],ir:['bin','*',num(.1),['call','sin',['bin','-',vr('x'),vr('t')]]]}}],events:[],anchors:[],execution_order:['t','wave']};
 const a=buildBehavior(T,{field:g},data).causalAudit();
 assert.ok(a.frames.some(f=>f.components.field.vertex_excursion>.01));
 assert.ok(a.probes.some(p=>p.deltas.field['geometry.position']>1e-5));
});
test('causal audit probes gated transport and leaves fixed supports unchanged',()=>{
 const parts={inlet:group(),outlet:group(),marker:group()};parts.outlet.position.x=3;
 const data={state_variables:[state('t',[0,1],'s')],anchors:[{id:'a',component_id:'inlet',local_point:[0,0,0]},{id:'b',component_id:'outlet',local_point:[0,0,0]}],events:[{id:'gate',state_var_id:'t',active_intervals:[[.2,.8]],target_component_id:'inlet',effect:'particle_flow',effect_params:{transport_id:'flow'}}],constraints:[{id:'flow',type:'directed_transport',target_component_id:'marker',params:{state_var_id:'t',waypoint_anchor_ids:['a','b'],flow_rate:1,rate_unit:'cycles_per_state_unit',gate_event_id:'gate'}}],execution_order:['t','gate','flow']};
 const a=buildBehavior(T,parts,data).causalAudit();
 assert.ok(a.frames.some(f=>f.events.gate.active&&f.components.marker.position[0]>0));
 assert.ok(a.probes.some(p=>p.source_id==='gate'&&p.deltas.marker.visible===1));
 assert.ok(a.frames.every(f=>f.components.inlet.position[0]===0));
});


test('explicit normalized progress events use phase, legacy and explicit state events use physical values',()=>{
 const parts={phase:group(),physical:group(),legacy:group()};
 const event=(id,more)=>({id,target_component_id:id,effect:'visibility_toggle',effect_params:{active:true,inactive:false},active_intervals:[[.48,.52]],...more});
 const data={state_variables:[state('theta',[0,4*Math.PI])],constraints:[],anchors:[],
  events:[event('phase',{coordinate_space:'normalized_progress'}),event('physical',{coordinate_space:'state_variable',state_var_id:'theta'}),event('legacy',{state_var_id:'theta'})],
  execution_order:['phase','theta','physical','legacy']};
 const r=buildBehavior(T,parts,data);
 const f=r.update(.5);assert.equal(f.events.phase.active,true);assert.equal(f.events.physical.active,false);assert.equal(f.events.legacy.active,false);
 const physical=r.update(.5/(4*Math.PI));assert.equal(physical.events.phase.active,false);assert.equal(physical.events.physical.active,true);assert.equal(physical.events.legacy.active,true);
 const a=r.causalAudit(.5,81);assert.equal(a.frames.length,81);assert.equal(a.frames.filter(f=>f.events.phase.active).length,3);assert.equal(a.frames.filter(f=>f.events.physical.active).length,0);
});

test('rigid vertex translation leaves local shape distances unchanged; differential field changes them',()=>{
 function audit(ir){
  const parts={field:group()};parts.field.add(new T.Mesh(new T.BoxGeometry(2,2,2,2,2,2),new T.MeshBasicMaterial()));
  const data={state_variables:[state('t',[0,1],'s')],derived_state_variables:[],constraints:[{id:'field_drive',type:'spatial_expression',target_component_id:'field',params:{max_vertices:100,max_displacement:.5,displacement_axis:[0,1,0],ir}}],events:[],anchors:[],execution_order:['t','field_drive']};
  return buildBehavior(T,parts,data).causalAudit(0,5).frames.map(x=>x.components.field);
 }
 const rigid=audit(['bin','*',num(.2),vr('t')]);
 const deform=audit(['bin','*',['bin','*',num(.2),vr('t')],vr('y')]);
 assert.ok(rigid.at(-1).vertex_excursion>.1);
 assert.ok(Math.max(...rigid[0].local_shape_distances.map((x,i)=>Math.abs(x-rigid.at(-1).local_shape_distances[i])))<1e-6);
 assert.ok(Math.max(...deform[0].local_shape_distances.map((x,i)=>Math.abs(x-deform.at(-1).local_shape_distances[i])))>.1);
});

test('library state track directly drives existing rigid linkage and reversible motion',()=>{
 const {parts,data}=mechanism();
 data.library_state_tracks={theta:Array.from({length:81},(_,i)=>4*Math.PI*(i/80)**2)};
 const r=buildBehavior(T,parts,data);
 for(let i=0;i<=80;i++){
  const f=r.update(i/80);
  near(f.states.theta,4*Math.PI*(i/80)**2);
  near(f.measurements.rotate.commanded_angle_rad,f.states.theta);
  near(f.measurements.bridge.joint_separation_a,0);
  near(f.measurements.bridge.joint_separation_b,0);
 }
 const first=r.update(.25);r.update(.9);assert.deepEqual(r.update(.25),first);
 near(first.states.theta,Math.PI/4);
});

test('continuous synchronized keyframed motion preserves local pivots and uses path endpoints',()=>{
 const parts={body:group(),flap:group(),marker:group(),frame:group(),slider:group()};
 const scene=new T.Scene();Object.values(parts).forEach(o=>scene.add(o));
 parts.body.position.set(3,1,0);parts.flap.position.set(0,2,0);parts.slider.position.set(2,2,0);
 const key=(at,value)=>({at,value});
 const data={state_variables:[state('cycle',[0,1],'1')],derived_state_variables:[],events:[],anchors:[{id:'start',component_id:'frame',local_point:[0,0,0]},{id:'bend',component_id:'frame',local_point:[2,0,0]},{id:'end',component_id:'frame',local_point:[2,3,0]}],constraints:[
 {id:'contract',type:'phase_scale',target_component_id:'body',params:{local_pivot:[0,-1,0],easing:'linear',keyframes:[key(0,[1,1,1]),key(.5,[.8,.5,.8]),key(1,[1,1,1])]}},
 {id:'open',type:'phase_hinge',target_component_id:'flap',params:{state_var_id:'cycle',local_axis:[0,0,1],local_pivot:[1,0,0],easing:'linear',keyframes:[key(0,0),key(1,Math.PI/2)]}},
 {id:'shift',type:'phase_translation',target_component_id:'slider',params:{easing:'linear',keyframes:[key(0,[0,0,0]),key(1,[3,0,0])]}},
 {id:'flow',type:'phase_transport',target_component_id:'marker',params:{easing:'linear',waypoint_anchor_ids:['start','bend','end'],keyframes:[key(0,0),key(1,1)]}}
 ],execution_order:['cycle','contract','open','shift','flow']};
 const runtime=buildBehavior(T,parts,data);
 const audit=runtime.causalAudit(.5);
 assert.equal(audit.frames.length,81);assert.deepEqual(audit.errors,[]);
 for(let i=0;i<=80;i++){
  runtime.update(i/80);near(parts.body.localToWorld(new T.Vector3(0,-1,0)).distanceTo(new T.Vector3(3,0,0)),0);
  near(parts.flap.localToWorld(new T.Vector3(1,0,0)).distanceTo(new T.Vector3(1,2,0)),0);
 }
 near(parts.marker.position.distanceTo(new T.Vector3(2,3,0)),0);
 const mid=runtime.update(.5);near(parts.body.scale.y,.5);near(parts.slider.position.x,3.5);
 near(parts.marker.position.distanceTo(new T.Vector3(2,.5,0)),0);
 near(mid.measurements.open.commanded_angle_rad,Math.PI/4);
 runtime.update(1);assert.deepEqual(runtime.update(.5),mid);
 assert.ok(Object.values(parts).every(o=>o.visible));
});

test('source-defined constraint windows avoid absolute overwrite; legacy conflict remains measured',()=>{
 const parts={frame:group(),body:group()};const scene=new T.Scene();Object.values(parts).forEach(o=>scene.add(o));
 const key=(at,value)=>({at,value});
 const first={id:'approach',type:'phase_translation',target_component_id:'body',params:{easing:'linear',keyframes:[key(0,[0,0,0]),key(1,[2,0,0])]}};
 const second={id:'attach',type:'phase_translation',target_component_id:'body',params:{easing:'linear',keyframes:[key(0,[1,0,0]),key(.5,[1,0,0]),key(1,[2,0,0])]}};
 const data={state_variables:[],derived_state_variables:[],events:[],anchors:[],constraints:[first,second],execution_order:['approach','attach'],dependency_inference:{conflicting_channel_writers:[{component_id:'body',channels:['position','position'],writers:['approach','attach']}]}};
 const r=buildBehavior(T,parts,data);let f=r.update(.25);near(parts.body.position.x,1);
 assert.equal(f.overwrite_receipts[0].writer_id,'approach');near(f.overwrite_receipts[0].post_write_to_final_delta,.5);
 parts.body.position.set(0,0,0);parts.body.updateWorldMatrix(true,true);
 first.active_windows=[[0,.5]];second.active_windows=[[.5,1]];
 const g=buildBehavior(T,parts,data);
 for(let i=0;i<=80;i++){const p=i/80;const a=g.update(p);near(parts.body.position.x,2*p);assert.equal(a.overwrite_receipts.length,0);assert.equal(a.measurements[p<.5?'attach':'approach'].constraint_active,false);}
 g.update(.9);g.update(.25);near(parts.body.position.x,.5);
});

test('inactive spatial deformation returns to exact rest geometry under forward and backward seeks',()=>{
 const g=group(),mesh=new T.Mesh(new T.PlaneGeometry(2,2,4,4),new T.MeshBasicMaterial());g.add(mesh);
 const original=Array.from(mesh.geometry.attributes.position.array);
 const data={state_variables:[state('t',[0,1],'s')],constraints:[{id:'wave',type:'spatial_expression',target_component_id:'field',active_windows:[[.2,.6]],params:{max_vertices:100,max_displacement:.2,displacement_axis:[0,0,1],ir:num(.1)}}],events:[],anchors:[],execution_order:['t','wave']};
 const r=buildBehavior(T,{field:g},data);
 const read=()=>Array.from(mesh.geometry.attributes.position.array);
 for(const p of [.1,.4,.8,.4,.1,.6,.3,1]){
  r.update(p);
  if(p>=.2&&p<.6)assert.ok(read().some((x,i)=>i%3===2&&Math.abs(x)>.09));
  else assert.deepEqual(read(),original,'stale vertices at phase '+p);
 }
});
test('a later constraint failure rolls back already deformed vertex buffers',()=>{
 const g=group(),mesh=new T.Mesh(new T.PlaneGeometry(2,2,4,4),new T.MeshBasicMaterial());g.add(mesh);
 const original=Array.from(mesh.geometry.attributes.position.array);
 const data={state_variables:[state('t',[0,1],'s')],constraints:[
 {id:'wave',type:'spatial_expression',target_component_id:'field',params:{max_vertices:100,max_displacement:.2,displacement_axis:[0,0,1],ir:num(.1)}},
 {id:'bad',type:'custom_expression',target_component_id:'field',active_windows:[[.5,1]],params:{target_property:'position.x',ir:['bin','/',num(1),num(0)]}}
 ],events:[],anchors:[],execution_order:['t','wave','bad']};
 const r=buildBehavior(T,{field:g},data);
 r.update(.3);assert.ok(Array.from(mesh.geometry.attributes.position.array).some((x,i)=>i%3===2&&Math.abs(x)>.09));
 assert.throws(()=>r.update(.7));
 assert.deepEqual(Array.from(mesh.geometry.attributes.position.array),original);
});
