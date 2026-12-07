// Geometry-only component visibility probe. Advisory: clipping planes,
// transparency blending and shader effects are not simulated by this ray test.
export function componentVisibility(T,scene,camera,targets,{sampleLimit=24,viewport=null,respectLocalClipping=false}={}){
 if(!Number.isInteger(sampleLimit)||sampleLimit<1||sampleLimit>64)throw RangeError('sample limit');
 if(viewport!==null&&(!Array.isArray(viewport)||viewport.length!==2||viewport.some(v=>!Number.isFinite(v)||v<=0)))throw RangeError('viewport dimensions');
 scene.updateMatrixWorld(true);camera.updateWorldMatrix(true,false);
 const meshes=[];const shown=o=>{for(let q=o;q;q=q.parent)if(!q.visible)return false;return o.layers.test(camera.layers);};
 scene.traverse(o=>{if(o.isMesh&&shown(o)&&o.geometry?.attributes?.position)meshes.push(o)});
 const opaque=meshes.filter(o=>[].concat(o.material||[]).some(m=>m?.visible!==false&&(!m?.transparent||m.opacity>=.99)));
 const ray=new T.Raycaster();ray.layers.mask=camera.layers.mask;
 const rows=[];
 const ownership=new Map(Object.entries(targets).map(([id,o])=>[o,id]));
 if(ownership.size!==Object.keys(targets).length)throw RangeError("Duplicate target group");
 const ownerOf=o=>{for(let q=o;q;q=q.parent)if(ownership.has(q))return ownership.get(q);return null;};
 for(const [id,group] of Object.entries(targets)){
  const owned=[];group.traverse(o=>{if(o.isMesh&&ownerOf(o)===id)owned.push(o)});
  const own=new Set(owned.filter(o=>shown(o)&&[].concat(o.material||[]).some(m=>m?.visible!==false&&m.opacity!==0)));
  const chosen=[...own].filter(o=>o.geometry?.attributes?.position?.count);
  let tested=0,visible=0,outside=0,exactSurfaceHits=0;const occluders={},sampledMeshes=new Set(),hitMeshes=new Set(),visibleNdc=[];
  // When owners have more meshes than the ray budget, distribute the
  // samples across their full inventory rather than taking the first N.
  const sampledOwners=chosen.length>sampleLimit?Array.from({length:sampleLimit},(_,i)=>chosen[Math.floor((i+.5)*chosen.length/sampleLimit)]):chosen;
  for(const o of sampledOwners){
   const pos=o.geometry.attributes.position,index=o.geometry.index;
   const total=index?.count??pos.count;const start=Math.max(0,Math.ceil(o.geometry.drawRange.start/3));const end=Math.min(Math.floor(total/3),Math.floor((o.geometry.drawRange.start+o.geometry.drawRange.count)/3));const count=Math.max(0,end-start);
   const limit=Math.min(count,Math.max(1,Math.floor(sampleLimit/Math.max(1,chosen.length))));
   for(let i=0;i<limit;i++){
    if(tested>=sampleLimit)break;
    const tri=start+Math.min(count-1,Math.floor((i+.5)*count/limit));
    const p=new T.Vector3();
    for(let j=0;j<3;j++)p.add(new T.Vector3().fromBufferAttribute(pos,index?index.getX(tri*3+j):tri*3+j));
    p.divideScalar(3).applyMatrix4(o.matrixWorld);tested++;sampledMeshes.add(o);
    const projected=p.clone().project(camera);
    if(Math.abs(projected.x)>1||Math.abs(projected.y)>1||Math.abs(projected.z)>1){outside++;continue}
    // Orthographic rays are parallel; respect the actual camera projection.
    ray.setFromCamera(new T.Vector2(projected.x,projected.y),camera);
    const distance=p.clone().sub(ray.ray.origin).dot(ray.ray.direction);
    if(distance<1e-9)continue;
    ray.near=0;ray.far=distance+Math.max(1e-6,distance*1e-6);
    const hit=ray.intersectObjects([...new Set([...opaque,...own])],false).find(h=>{
      const m=Array.isArray(h.object.material)?h.object.material[h.face?.materialIndex??0]:h.object.material;
      if(!m||m.visible===false||m.opacity===0||(!own.has(h.object)&&m.transparent&&m.opacity<.99))return false;
      if(respectLocalClipping&&m.clippingPlanes?.length){const outside=m.clippingPlanes.map(p=>p.distanceToPoint(h.point)<-1e-8);if(m.clipIntersection?outside.every(Boolean):outside.some(Boolean))return false;}
      return true;
    });
    if(hit&&hit.object===o){hitMeshes.add(o);visible++;if(Math.abs(hit.distance-distance)<=Math.max(1e-6,distance*1e-6))exactSurfaceHits++;visibleNdc.push([projected.x,projected.y]);}
    else if(hit){const key=hit.object.parent?.name||hit.object.name||hit.object.uuid;occluders[key]=(occluders[key]||0)+1}
   }
  }
  const extent=visibleNdc.length?[0,1].map(j=>(Math.max(...visibleNdc.map(p=>p[j]))-Math.min(...visibleNdc.map(p=>p[j])))/2):null;
  rows.push({id,tested,visible,outside,exact_sample_surface_hits:exactSurfaceHits,exact_surface_fraction:tested?exactSurfaceHits/tested:null,same_mesh_self_occluded_samples:visible-exactSurfaceHits,occluders,visible_sample_viewport_extent:extent,visible_sample_extent_pixels:extent&&viewport?extent.map((v,i)=>v*viewport[i]):null,owned_meshes:owned.length,visible_meshes:own.size,ray_hit_meshes:hitMeshes.size,meshes_without_ray_hit:Math.max(0,chosen.length-hitMeshes.size),sampled_meshes:sampledMeshes.size,unsampled_meshes:Math.max(0,chosen.length-sampledMeshes.size),status:!owned.length?"no_owned_geometry":!own.size?"hidden_or_material_disabled":!tested?"unmeasured":sampledMeshes.size<chosen.length?"partially_sampled":"sampled",visible_fraction:tested?visible/tested:null});
 }
 return {components:rows,advisory:true,local_clipping_considered:respectLocalClipping,note:'Sampled opaque mesh ray intersections; same-mesh hits include self-occluded surface samples; exact_surface_fraction excludes them. Not exact rendered-pixel visibility. Global clipping and alpha are not simulated; local clipping is optional.'};
}
export function selectCoverageView(views){
 if(!views.length)return null;
 const score=v=>{const r=v.coverage.components;return r.length?Math.min(...r.map(c=>c.status==="hidden_or_material_disabled"?0:c.tested>0?c.visible_fraction:-1)): -1;};
 return [...views].sort((a,b)=>score(b)-score(a)||a.id.localeCompare(b.id))[0];
}

// Select complementary views rather than accepting one that hides required parts.
export function selectCoverageViews(views,required,{threshold=.1,maxViews=3,minExtent=null,requireAllMeshes=false}={}){
 if(!Array.isArray(required)||new Set(required).size!==required.length||!Number.isInteger(maxViews)||maxViews<1||maxViews>6||!(threshold>0&&threshold<=1))throw RangeError('coverage contract');
 if(new Set(views.map(v=>v.id)).size!==views.length)throw RangeError("duplicate camera view");
 const remaining=new Set(required),selected=[],available=[...views];
 if(minExtent!==null&&(!Number.isFinite(minExtent)||minExtent<=0||minExtent>1))throw RangeError('extent threshold');
 const visible=v=>new Set(v.coverage.components.filter(c=>c.tested>0&&c.status==='sampled'&&c.visible_fraction>=threshold&&(!requireAllMeshes||(c.owned_meshes>0&&c.ray_hit_meshes===c.owned_meshes))&&(minExtent===null||(c.visible>=3&&Array.isArray(c.visible_sample_viewport_extent)&&c.visible_sample_viewport_extent.length===2&&c.visible_sample_viewport_extent.every(Number.isFinite)&&Math.max(...c.visible_sample_viewport_extent)>=minExtent))).map(c=>c.id));
 while(remaining.size&&available.length&&selected.length<maxViews){
  const rank=available.map(v=>({v,covered:[...visible(v)].filter(id=>remaining.has(id))})).sort((a,b)=>b.covered.length-a.covered.length||a.v.id.localeCompare(b.v.id))[0];
  if(!rank.covered.length)break;
  selected.push({id:rank.v.id,covered:rank.covered});rank.covered.forEach(id=>remaining.delete(id));available.splice(available.indexOf(rank.v),1);
 }
 // Greedy can miss combinations under a view budget. For bounded
 // candidate sets, independently enumerate combinations and retain only
 // a strict coverage improvement; never alter geometry or camera paths.
 let method='greedy';
 if(remaining.size&&views.length<=16){
  const candidates=[...views].sort((a,b)=>a.id.localeCompare(b.id)).map(v=>({id:v.id,covered:[...visible(v)].filter(id=>required.includes(id))}));
  let best=null,bestCount=required.length-remaining.size;
  function search(start,chosen,covered){
   if(covered.size>bestCount){bestCount=covered.size;best=chosen.slice();}
   if(chosen.length>=maxViews||covered.size===required.length)return;
   for(let i=start;i<candidates.length;i++){
    const next=new Set([...covered,...candidates[i].covered]);
    if(next.size===covered.size)continue;
    search(i+1,[...chosen,candidates[i]],next);
   }
  }
  search(0,[],new Set());
  if(best){
   remaining.clear();required.forEach(id=>remaining.add(id));selected.length=0;
   for(const v of best){const covered=v.covered.filter(id=>remaining.has(id));selected.push({id:v.id,covered});covered.forEach(id=>remaining.delete(id));}
   method='bounded_exact_coverage';
  }
 }
 return {selected,uncovered:[...remaining],method,advisory:true,threshold,note:'Sampled ray intersections, not semantic or pixel verification.'};
}


// A part must be visible during the required event, not merely at rest.
// Each view carries measurements for explicit phases; missing phases are
// uncovered, never silently averaged away.
export function eventViewCoverage(views,requirements,{threshold=.1,maxViews=3,minExtent=null,requireAllMeshes=false}={}){
 if(!Array.isArray(requirements)||requirements.length>256)throw RangeError('requirements budget');
 const required=[];
 for(const r of requirements){
  if(typeof r.id!=='string'||!Array.isArray(r.phases)||!r.phases.length||r.phases.some(p=>!Number.isInteger(p)||p<0||p>80))throw RangeError('event coverage contract');
  for(const p of r.phases)required.push(JSON.stringify([r.id,p]));
 }
 const unique=[...new Set(required)];
 if(new Set(views.map(v=>v.id)).size!==views.length)throw RangeError('duplicate camera view');
 const mapped=views.map(v=>{
  const seen=new Set(),components=[];
  for(const s of v.samples||[]){
   if(!Number.isInteger(s.phase)||s.phase<0||s.phase>80||seen.has(s.phase))throw RangeError('duplicate or invalid phase evidence');
   seen.add(s.phase);const ids=new Set();
   for(const c of s.coverage?.components||[]){
    if(ids.has(c.id))throw RangeError('duplicate component evidence');
    ids.add(c.id);components.push({...c,id:JSON.stringify([c.id,s.phase])});
   }
  }
  return {id:v.id,coverage:{components}};
 });
 const report=selectCoverageViews(mapped,unique,{threshold,maxViews,minExtent,requireAllMeshes});
 const decode=id=>{const [component,phase]=JSON.parse(id);return {component,phase};};
 return {...report,selected:report.selected.map(v=>({...v,covered:v.covered.map(decode)})),uncovered:report.uncovered.map(decode),note:'Sampled visibility during requested events; no semantic or pixel certification.'};
}


// Visibility alone does not ensure a part is legible. These are sample
// extents, not rasterized area; sparse measurements stay advisory.
export function legibilityCandidates(coverage,{minExtent=.02}={}){
 if(!Number.isFinite(minExtent)||minExtent<=0||minExtent>1)throw RangeError('extent threshold');
 return coverage.components.map(c=>{
  const e=c.visible_sample_viewport_extent;
  const measured=Array.isArray(e)&&e.length===2&&e.every(Number.isFinite)&&c.visible>=3;
  return {id:c.id,status:!measured?'unverified':Math.max(...e)<minExtent?'small_sampled_extent':'sampled_extent_above_threshold',extent:e??null};
 });
}


// An explicit pixel threshold is a presentation criterion, not scientific truth.
export function screenLegibility(coverage,{minimumPixels=12}={}){
 if(!Number.isFinite(minimumPixels)||minimumPixels<=0)throw RangeError('minimum pixels');
 return coverage.components.map(c=>{
  const e=c.visible_sample_extent_pixels;
  const measured=Array.isArray(e)&&e.length===2&&e.every(Number.isFinite)&&c.visible>=3;
  return {id:c.id,status:!measured?'unmeasured':Math.min(...e)<minimumPixels?'small_sampled_extent':'sampled_extent_meets_threshold',extent_pixels:measured?e:null,mesh_coverage_complete:c.owned_meshes>0&&c.ray_hit_meshes===c.owned_meshes,advisory:true};
 });
}


// Explicit inventory cross-check: assemblies can own real visual geometry.
// Preserve original scientific kind and do not infer physical semantics.
export function visualOwnerInventory(targets,declaredPhysicalIds){
 const physical=new Set(declaredPhysicalIds),rows=[];
 for(const [id,root] of Object.entries(targets)){
  let meshes=0;root.traverse(o=>{if(o.isMesh&&o.geometry?.attributes?.position?.count)meshes++;});
  rows.push({id,meshes,declared_physical:physical.has(id),visual_participation:meshes>0});
 }
 return {rows,excluded_visual_ids:rows.filter(r=>r.visual_participation&&!r.declared_physical).map(r=>r.id)};
}


// Per-owner coverage of completed samples: visual participation is distinct
// from classification and never inferred from an assembly's label.
export function missingVisualCoverage(inventory,coverage){
 const by=new Map(coverage.components.map(r=>[r.id,r]));
 return inventory.rows.filter(r=>r.visual_participation).map(r=>{
  const c=by.get(r.id);
  return {id:r.id,declared_physical:r.declared_physical,status:!c?'not_evaluated':c.tested===0?'not_sampled':c.ray_hit_meshes===0?'no_ray_hit':c.ray_hit_meshes<r.meshes?'partial_mesh_coverage':'sampled_meshes_hit'};
 });
}
