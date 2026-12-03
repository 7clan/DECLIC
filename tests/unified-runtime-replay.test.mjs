import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {buildBehavior} from '../app/static/physical-behavior-runtime.mjs';
import {assembleGraph} from '../app/static/studio3d-graph.mjs';
import {spatialTools} from '../app/static/studio3d-spatial.mjs';

const root='unified-archive-evidence',out='unified-three-evidence';
mkdirSync(out,{recursive:true});
for(const name of ['stanford97','stanford102','purdue102'])test('archived '+name+' measured Three.js transforms across all phases',()=>{
 const archive=JSON.parse(readFileSync(root+'/'+name+'.json','utf8')),report=archive.original_coupled_candidate;
 assert.equal(report.status,'rigid_closure_solved');
 assert.ok(report.runtime_behavior,report.runtime_behavior_error);
 const meta=report.runtime_metadata,parts=Object.create(null),scene=new T.Scene();
 for(const f of meta.rest_frames){
  if(!Object.hasOwn(meta.parents,f.id))continue;
  const o=new T.Group();new T.Matrix4().fromArray(f.matrix_world).decompose(o.position,o.quaternion,o.scale);
  parts[f.id]=o;scene.add(o);
 }
 scene.updateMatrixWorld(true);
 for(const [id,parent] of Object.entries(meta.parents))if(parent!==null)parts[parent].attach(parts[id]);
 scene.updateMatrixWorld(true);
 const runtime=buildBehavior(T,parts,{...report.runtime_behavior,unified_replay:report});
 const audit=runtime.causalAudit(0,81);
 const frames=audit.frames.map(f=>({progress:f.progress,...f.unified_replay,events:f.events,states:f.states,warnings:f.warnings}));
 const summary={name,phase_count:frames.length,accepted_phases:frames.filter(f=>f.accepted).length,
  max_joint_gap_scene_length:Math.max(0,...frames.map(f=>f.max_joint_gap_scene_length)),
  max_pose_error:Math.max(0,...frames.map(f=>f.max_position_error)),
  max_quaternion_error:Math.max(0,...frames.map(f=>f.max_quaternion_error)),
  max_anchor_error:Math.max(0,...frames.map(f=>f.max_anchor_error)),
  visual_relationships:report.runtime_visual_diagnostics||[],errors:audit.errors,
  debug_card_count:frames.reduce((n,f)=>n+(f.debug_cards?.length||0),0),
  pixel_render_verified:false};
 writeFileSync(out+'/'+name+'.json',JSON.stringify({summary,frames},null,2));
 console.log(JSON.stringify(summary));
 assert.deepEqual(audit.errors,[]);assert.equal(frames.length,81);
 assert.equal(summary.accepted_phases,81);
 assert.ok(summary.max_joint_gap_scene_length<=1e-8);
 assert.ok(summary.max_pose_error<=1e-8);
 assert.ok(summary.max_quaternion_error<=1e-8);
 assert.ok(summary.max_anchor_error<=1e-8);
 assert.ok(summary.debug_card_count>0,'Unverified math must remain visible');
 for(const p of [1,.25,.75,0,.25]){
  const f=runtime.update(p);
  assert.ok(f.unified_replay.accepted);
  assert.equal(f.unified_replay.solver_progress,p);
 }
});

test('actual graph consumer preserves visibility, highlight, stage motion and transport with rigid replay',()=>{
 const shape={kind:'box',size:[1,1,1],color:'#4488cc',opacity:1,offset:[0,0,0],rotation:[0,0,0]};
 const part=(id,parent_id,local_offset)=>({id,parent_id,local_offset,rotation:[0,0,0],shapes:[shape],module_code:'',physical:true,attachment:null,label:'',expose:false});
 const anchors=[{id:'a',component_id:'driver',local_point:[0,0,0]},{id:'b',component_id:'follower',local_point:[0,0,0]},{id:'c',component_id:'ground',local_point:[0,0,0]}];
 const frames=Array.from({length:81},(_,i)=>{
  const p=i/80,pose={position:[p,0,0],quaternion:[0,0,0,1],scale:[1,1,1]};
  return {progress:p,states:{t:p},components:{driver:pose,follower:pose},anchor_positions:{a:pose.position,b:pose.position},accepted:true,max_joint_gap_scene_length:0,
   equation_results:[{id:'unresolved',status:'unresolved_unverified',expression:'x',reason:'Missing parameter'}]};
 });
 const report={backend:'sympy+scipy+mujoco_fk',coordinate_unit:'scene_length',phase_count:81,frames,runtime_metadata:{pose_ids:['driver','follower'],anchors,joints:[{id:'joint',anchor_a_id:'a',anchor_b_id:'b'}]}};
 const event=(id,target_component_id,effect,effect_params)=>({id,target_component_id,effect,effect_params,coordinate_space:'normalized_progress',active_intervals:[[.25,.75]]});
 const events=[event('visible','driver','visibility_toggle',{active:true,inactive:false}),event('glow','follower','emissive_pulse',{color:'#ff0000',intensity:2}),
  event('stage','stagePart','custom_property',{property:'position.y',inactive_value:0,active_value:1,easing:'step'})];
 const transport={id:'transport',target_component_id:'particle',type:'directed_transport',params:{waypoint_anchor_ids:['c','a'],state_var_id:'t',flow_rate:1,rate_unit:'cycles_per_state_unit'}};
 const behavior={state_variables:[{id:'t',unit:'1',domain:[0,1]}],derived_state_variables:[],anchors,events,constraints:[transport],execution_order:['t','visible','glow','stage','transport'],unified_replay:report};
 const scene=new T.Scene(),api={...spatialTools(T),bounds:()=>{},label:()=>{},expose:()=>{}};
 const graph=assembleGraph(T,scene,api,{parts:[part('ground',null,[0,0,0]),part('driver','ground',[0,0,0]),part('follower','driver',[0,0,0]),part('stagePart','ground',[0,0,0]),part('particle','ground',[0,0,0])],motion_code:'throw Error("legacy motion not allowed")',behavior});
 graph.update(.5);
 assert.equal(graph.parts.driver.visible,true);assert.equal(graph.parts.stagePart.position.y,1);
 assert.ok(Math.abs(graph.parts.particle.getWorldPosition(new T.Vector3()).x-.25)<1e-8);
 assert.equal(graph.parts.follower.getObjectByName('geometry').children[0].material.emissiveIntensity,2);
 assert.equal(graph.inspect().behavior.debug_cards[0].id,'unresolved');
 assert.ok(graph.inspect().behavior.unified_replay.accepted);
 graph.update(1);assert.equal(graph.parts.driver.visible,false);assert.equal(graph.parts.stagePart.position.y,0);
 graph.update(.5);assert.ok(graph.inspect().behavior.unified_replay.accepted);
});
