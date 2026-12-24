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


test('positional coincidence measures closure independently and translates a single follower',()=>{
 const {parts,data}=mechanism();
 data.anchors.push({id:'rod_end_a',component_id:'rod',local_point:[0,-2,0]},{id:'rod_end_b',component_id:'rod',local_point:[0,2,0]});
 data.constraints.push({id:'pin_a',type:'fixed_distance',target_component_id:'rod',params:{anchor_a_id:'pin',anchor_b_id:'rod_end_a',distance:0,mode:'observe'}},
 {id:'pin_b',type:'fixed_distance',target_component_id:'rod',params:{anchor_a_id:'wrist',anchor_b_id:'rod_end_b',distance:0,mode:'observe'}});
 data.execution_order.push('pin_a','pin_b');
 const r=buildBehavior(T,parts,data);
 for(let i=0;i<=80;i++){const f=r.update(i/80);near(f.measurements.pin_a.joint_separation,0);near(f.measurements.pin_b.joint_separation,0);}
 const other=mechanism();other.data.constraints[1].params.link_length=5;
 other.data.anchors.push(...data.anchors.slice(-2));other.data.constraints.push(...data.constraints.slice(-2));other.data.execution_order.push('pin_a','pin_b');
 near(buildBehavior(T,other.parts,other.data).update(.25).measurements.pin_b.joint_separation,1);
 const a=group(),b=group();new T.Scene().add(a,b);b.position.set(1,0,0);
 const q=b.quaternion.toArray(),simple={state_variables:[state('t',[0,1],'s')],derived_state_variables:[],events:[],anchors:[{id:'a',component_id:'a',local_point:[0,0,0]},{id:'b',component_id:'b',local_point:[0,0,0]}],
 constraints:[{id:'coincide',type:'fixed_distance',target_component_id:'b',params:{anchor_a_id:'a',anchor_b_id:'b',distance:0,mode:'move_target'}}],execution_order:['t','coincide']};
 const pin=buildBehavior(T,{a,b},simple);near(pin.update(.1).measurements.coincide.joint_separation,0);assert.deepEqual(b.quaternion.toArray(),q);
});


test('23B explicit coupled guided follower closes both external anchors for 81 phases',()=>{
 const {parts,data}=mechanism();parts.slider.position.y=4;
 const guide=data.constraints[1].params;delete guide.driver_anchor_id;delete guide.link_length;guide.mode='closed_loop';guide.loop_group='loop';guide.seed_displacement=4;
 data.constraints[2].params.loop_group='loop';
 data.coupled_groups=[{id:'loop',members:['guide','bridge'],plane_normal:null,source_state_ids:['theta']}];
 const r=buildBehavior(T,parts,data);
 for(let i=0;i<=80;i++){const f=r.update(i/80);assert.equal(f.coupled_groups.loop.status,'solved');near(f.measurements.bridge.joint_separation_a,0,1e-7);near(f.measurements.bridge.joint_separation_b,0,1e-7);near(f.measurements.guide.axis_deviation,0);near(f.coupled_groups.loop.source_states.theta,i/80*4*Math.PI);assert.ok(f.coupled_groups.loop.max_pose_residual<1e-7);}
 const before=r.update(.31);r.update(.97);assert.deepEqual(r.update(.31),before);
 assert.equal(r.causalAudit(.3,81).frames.length,81);
});
test('23B explicit coupled four-bar with two moving rigid links, 81 deterministic phases',()=>{
 const parts={base:group(),driver:group(),coupler:group(),rocker:group()};
 parts.rocker.position.set(3,0,0);parts.rocker.rotation.z=.6;parts.coupler.position.set(1,0,0);
 const data={state_variables:[state('theta',[0,2*Math.PI])],derived_state_variables:[],events:[],anchors:[
 {id:'ground',component_id:'base',local_point:[3,0,0]},{id:'pin',component_id:'driver',local_point:[1,0,0]},
 {id:'coupler_end',component_id:'coupler',local_point:[0,3,0]},{id:'rocker_end',component_id:'rocker',local_point:[0,2,0]}],
 constraints:[{id:'drive',type:'driven_rotation',target_component_id:'driver',params:{state_var_id:'theta',axis:[0,0,1],ratio:1,offset:0}},
 {id:'couple',type:'two_anchor_connection',target_component_id:'coupler',params:{anchor_a_id:'pin',anchor_b_id:'rocker_end',local_endpoint_a:[0,0,0],local_endpoint_b:[0,3,0],stretch_mode:'rigid',loop_group:'loop'}},
 {id:'rock',type:'two_anchor_connection',target_component_id:'rocker',params:{anchor_a_id:'ground',anchor_b_id:'coupler_end',local_endpoint_a:[0,0,0],local_endpoint_b:[0,2,0],stretch_mode:'rigid',loop_group:'loop'}}],
 execution_order:['theta','drive','couple','rock'],coupled_groups:[{id:'loop',members:['couple','rock'],plane_normal:[0,0,1],source_state_ids:['theta']}]};
 const r=buildBehavior(T,parts,data);for(let i=0;i<=80;i++){const f=r.update(i/80);assert.equal(f.coupled_groups.loop.status,'solved');for(const id of ['couple','rock']){near(f.measurements[id].joint_separation_a,0,1e-7);near(f.measurements[id].joint_separation_b,0,1e-7);}assert.ok(parts.coupler.localToWorld(new T.Vector3(0,3,0)).y>0);}
});
test('23B network reports infeasible, singular and multiple guided joints without false closure',async()=>{
 const {solveAnchorNetwork}=await import('../app/static/anchor-network-solver.mjs');
 const fixed=(id,origin)=>({id,origin,basis:[],seed:[]}),line=(id,origin,axis,seed)=>({id,origin,basis:[axis],seed:[seed]});
 const r=solveAnchorNetwork([fixed('base',[0,0,0]),fixed('end',[4,1,0]),line('joint1',[0,0,0],[1,0,0],1.1),line('joint2',[3,0,0],[0,1,0],1.2)],[{id:'first',a:'base',b:'joint1',length:1},{id:'middle',a:'joint1',b:'joint2',length:Math.sqrt(5)},{id:'last',a:'joint2',b:'end',length:1}]);
 assert.equal(r.status,'solved');near(r.points.joint1[0],1);near(r.points.joint2[1],1);
 const bad=solveAnchorNetwork([fixed('base',[0,0,0]),line('j',[0,2,0],[1,0,0],.3)],[{id:'bad',a:'base',b:'j',length:1}]);assert.equal(bad.converged,false);near(bad.max_residual,1,1e-6);
 const singular=solveAnchorNetwork([fixed('base',[0,0,0]),line('j',[0,1,0],[1,0,0],0)],[{id:'tangent',a:'base',b:'j',length:1}]);assert.equal(singular.status,'rank_deficient');
});
test('23D continuous event displacement returns to rest, never hides geometry',()=>{
 const parts={actuator:group()};const data={state_variables:[state('phase',[0,1],'s')],anchors:[],constraints:[],events:[{id:'pulse',target_component_id:'actuator',state_var_id:'phase',active_intervals:[[.2,.8]],effect:'custom_property',effect_params:{property:'position.y',inactive_value:0,active_value:2,easing:'smoothstep_pulse'}}],execution_order:['phase','pulse']};
 const r=buildBehavior(T,parts,data);for(const [p,y] of [[0,0],[.2,0],[.35,1],[.5,2],[.65,1],[.8,0],[1,0]]){r.update(p);near(parts.actuator.position.y,y);assert.equal(parts.actuator.visible,true);}
});


test('23C shared upstream phase and source-window directional travel for coupled follower',()=>{
 const {parts,data}=mechanism();parts.slider.position.y=4;
 data.constraints[0].params.offset=Math.PI/2;
 const guide=data.constraints[1].params;delete guide.driver_anchor_id;delete guide.link_length;guide.mode='closed_loop';guide.loop_group='loop';guide.seed_displacement=4;
 data.constraints[2].params.loop_group='loop';data.coupled_groups=[{id:'loop',members:['guide','bridge'],plane_normal:null,source_state_ids:['theta']}];
 const samples=buildBehavior(T,parts,data).causalAudit(0,81).frames;
 assert.equal(samples.length,81);
 // A fixture-defined source contract: alternating monotonic travel in four half-revolution windows.
 for(let stage=0;stage<4;stage++)for(let i=stage*20;i<(stage+1)*20;i++){
  const d=samples[i+1].anchor_positions.wrist[1]-samples[i].anchor_positions.wrist[1];
  assert.ok((stage%2===0?-d:d)>=-1e-8);assert.equal(samples[i].coupled_groups.loop.status,'solved');
 }
});
test('23B integrated three-link articulated chain and one guided joint close across 81 phases',()=>{
 const parts=Object.fromEntries(['base','end','joint','a','b','c'].map(id=>[id,group()]));
 parts.end.position.set(4,1,0);parts.joint.position.x=1;parts.b.position.x=1;parts.b.rotation.z=Math.atan2(1,2);parts.c.position.set(3,1,0);
 const A=(id,component_id,local_point)=>({id,component_id,local_point});
 const bridge=(id,target,a,b,L)=>({id,type:'two_anchor_connection',target_component_id:target,params:{anchor_a_id:a,anchor_b_id:b,local_endpoint_a:[0,0,0],local_endpoint_b:[L,0,0],stretch_mode:'rigid',loop_group:'chain'}});
 const data={state_variables:[state('phase',[0,1],'s')],derived_state_variables:[],events:[],anchors:[A('base_pin','base',[0,0,0]),A('end_pin','end',[0,0,0]),A('guided_pin','joint',[0,0,0]),A('middle_tip','b',[Math.sqrt(5),0,0]),A('last_root','c',[0,0,0])],
 constraints:[{id:'drive',type:'custom_expression',target_component_id:'end',params:{target_property:'position.x',ir:['bin','+',num(3.7),['bin','*',num(.3),vr('phase')]]}},
 {id:'guide',type:'guided_translation',target_component_id:'joint',params:{mode:'closed_loop',guide_origin:'base_pin',target_anchor_id:'guided_pin',guide_axis:[1,0,0],guide_space:'world',loop_group:'chain',seed_displacement:1}},
 bridge('first','a','base_pin','guided_pin',1),bridge('middle','b','guided_pin','last_root',Math.sqrt(5)),bridge('last','c','middle_tip','end_pin',1)],
 execution_order:['phase','drive','guide','first','middle','last'],coupled_groups:[{id:'chain',members:['guide','first','middle','last'],plane_normal:[0,0,1],source_state_ids:['phase']}]};
 const r=buildBehavior(T,parts,data);for(let i=0;i<=80;i++){
  const f=r.update(i/80);assert.equal(f.coupled_groups.chain.status,'solved',JSON.stringify(f.coupled_groups.chain));
  for(const id of ['first','middle','last']){near(f.measurements[id].joint_separation_a,0,1e-7);near(f.measurements[id].joint_separation_b,0,1e-7);}
 }
});
test('23 regression: independent elastic links retain distinct source-prescribed displacement ratios for 81 phases',()=>{
 const parts={base:group()},anchors=[],constraints=[];
 const ids=['a','b','c'],ratios=[1,4,7];
 for(let i=0;i<ids.length;i++){
  const id=ids[i],end='end_'+id,link='link_'+id;
  parts[end]=group();parts[end].position.set(i,1,0);parts[link]=group();
  anchors.push({id:'base_'+id,component_id:'base',local_point:[i,0,0]},{id:'tip_'+id,component_id:end,local_point:[0,0,0]});
  constraints.push({id:'move_'+id,type:'custom_expression',target_component_id:end,params:{target_property:'position.y',ir:['bin','+',num(1),['bin','*',num(ratios[i]/10),vr('phase')]]}},
  {id:'stretch_'+id,type:'two_anchor_connection',target_component_id:link,params:{anchor_a_id:'base_'+id,anchor_b_id:'tip_'+id,local_endpoint_a:[0,0,0],local_endpoint_b:[0,1,0],stretch_mode:'elastic'}});
 }
 const data={state_variables:[state('phase',[0,1],'s')],derived_state_variables:[],events:[],anchors,constraints,execution_order:['phase',...constraints.map(c=>c.id)]};
 const r=buildBehavior(T,parts,data);
 for(let i=0;i<=80;i++){const f=r.update(i/80);for(let j=0;j<ids.length;j++){const m=f.measurements['stretch_'+ids[j]];near(m.actual_link_length,1+ratios[j]*i/800);near(m.joint_separation_b,0);}}
});


test('24C analytic branch seeds preserve negative-side coupled follower',()=>{
 const {parts,data}=mechanism();parts.slider.position.y=-4;
 const k=data.constraints[1].params;
 k.projection_seed={driver_anchor_id:k.driver_anchor_id,link_length:k.link_length,branch:-1};
 delete k.driver_anchor_id;delete k.link_length;delete k.branch;k.mode='closed_loop';k.loop_group='auto';
 data.constraints[2].params.loop_group='auto';
 data.coupled_groups=[{id:'auto',members:['guide','bridge'],plane_normal:null,source_state_ids:['theta']}];
 const r=buildBehavior(T,parts,data);for(let i=0;i<=80;i++){
  const f=r.update(i/80);assert.equal(f.coupled_groups.auto.status,'solved');assert.ok(parts.slider.position.y<0);near(f.measurements.bridge.joint_separation_b,0,1e-7);
 }
});
