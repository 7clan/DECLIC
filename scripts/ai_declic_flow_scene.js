// Solver-specific data renderer, not a subject template or alternate animation.
// All changing geometry/color/arrows come from the read-only computed fields.
// Physical axial coordinates and time are retained; radius is magnified 4x
// for visibility, explicitly disclosed in the recording.
const d=api.fieldDomain('radius'),t0=d.time[0],duration=d.time[1]-t0,x0=d.coordinate[0],x1=d.coordinate[1],length=x1-x0;
const nx=121,na=32,scale=6/length,radialMagnification=4;
const xs=Array.from({length:nx},(_,i)=>x0+length*i/(nx-1));
const cold=new THREE.Color('#b8e5e6'),hot=new THREE.Color('#0a438a');
const wallMat=new THREE.MeshStandardMaterial({color:0xa3adb7,roughness:.65,side:THREE.DoubleSide});
const dyeMat=new THREE.MeshBasicMaterial({vertexColors:true,side:THREE.DoubleSide});
function surface(cols,material,name){
 const g=new THREE.BufferGeometry(),n=nx*cols,xyz=new Float32Array(n*3),rgb=new Float32Array(n*3),idx=[];
 for(let i=0;i<nx-1;i++)for(let j=0;j<cols-1;j++){
  const a=i*cols+j,b=a+cols;idx.push(a,b,a+1,b,b+1,a+1);
 }
 g.setIndex(idx);g.setAttribute('position',new THREE.BufferAttribute(xyz,3));g.setAttribute('color',new THREE.BufferAttribute(rgb,3));
 const mesh=new THREE.Mesh(g,material);mesh.name=name;mesh.frustumCulled=false;scene.add(mesh);return {g,cols};
}
const section=surface(2,dyeMat,'Cross-sectional mean tracer');
const lining=surface(na+1,dyeMat,'Visible rear fluid surface');
const shell=surface(na+1,wallMat,'Prescribed tube wall');
const rimTop=surface(2,wallMat,'Upper section rim'),rimBottom=surface(2,wallMat,'Lower section rim');
const c=new THREE.Color();
function vertex(o,i,j,X,y,z,color){
 const k=i*o.cols+j;
 o.g.attributes.position.setXYZ(k,X,y,z);
 if(color)o.g.attributes.color.setXYZ(k,color.r,color.g,color.b);
}
function finish(o){o.g.attributes.position.needsUpdate=true;o.g.attributes.color.needsUpdate=true;o.g.computeVertexNormals();}
const arrows=Array.from({length:11},(_,i)=>{
 const a=new THREE.ArrowHelper(new THREE.Vector3(1,0,0),new THREE.Vector3(),.3,0x116c72,.11,.07);
 a.name='Computed signed axial velocity';a.cone.name='Computed axial velocity arrowhead';scene.add(a);return {a,x:x0+length*(i+.5)/11};
});
const maxVelocity=FLOW_RENDER_CONFIG.maxVelocity;
const rMax=FLOW_RENDER_CONFIG.maxRadius*scale*radialMagnification;
const thickness=Math.max(.018,rMax*.09);
api.bounds([0,.05,0],3.4,[[-3.35,-rMax-thickness,-rMax-thickness],[3.35,rMax+thickness+.52,rMax]]);
return p=>{
 const t=t0+p*duration;
 for(let i=0;i<nx;i++){
  const x=xs[i],X=(x-x0)*scale-3,r=api.sampleField('radius',t,x)*scale*radialMagnification;
  const q=api.sampleField('tracer',t,x);c.copy(cold).lerp(hot,Math.max(0,Math.min(1,q)));
  vertex(section,i,0,X,-r,0,c);vertex(section,i,1,X,r,0,c);
  for(let j=0;j<=na;j++){
   const theta=Math.PI+j*Math.PI/na,cy=Math.cos(theta),sz=Math.sin(theta);
   vertex(lining,i,j,X,r*cy,r*sz,c);
   vertex(shell,i,j,X,(r+thickness)*cy,(r+thickness)*sz);
  }
  vertex(rimTop,i,0,X,r,0);vertex(rimTop,i,1,X,r+thickness,0);
  vertex(rimBottom,i,0,X,-r,0);vertex(rimBottom,i,1,X,-r-thickness,0);
 }
 for(const o of [section,lining,shell,rimTop,rimBottom])finish(o);
 for(const {a,x} of arrows){
  const v=api.sampleField('velocity',t,x),r=api.sampleField('radius',t,x)*scale*radialMagnification;
  const len=maxVelocity>0?.43*Math.abs(v)/maxVelocity:0;
  a.visible=len>.005;
  a.position.set((x-x0)*scale-3,r+thickness+.18,0);
  a.setDirection(new THREE.Vector3(v>=0?1:-1,0,0));a.setLength(Math.max(.005,len),Math.min(.11,len*.4),Math.min(.085,len*.28));
  a.setColor(new THREE.Color(v>=0?0x116c72:0xc45128));
 }
};
