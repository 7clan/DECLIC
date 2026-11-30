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
