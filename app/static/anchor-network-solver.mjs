// Upgrade 23B: deterministic point-network numerical kernel. Not yet a scene pose solver.
export function solveAnchorNetwork(nodes,links,{tolerance=1e-8,maxIterations=100}={}){
 // Point constraints in an explicitly supplied world-space affine subspace.
 // All dimensions and seed coordinates are caller supplied; no inferred anatomy.
 const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
 const norm=a=>Math.hypot(...a);
 const sub=(a,b)=>a.map((v,i)=>v-b[i]);
 const valid=a=>Array.isArray(a)&&a.length===3&&a.every(Number.isFinite);
 if(!Array.isArray(nodes)||!Array.isArray(links)||nodes.length>64||links.length>128||
    !Number.isFinite(tolerance)||tolerance<=0||!Number.isInteger(maxIterations)||maxIterations<1||maxIterations>250)
   throw Error("Invalid anchor network budget");
 const table=new Map(),seed=[];
 for(const node of nodes){
  if(typeof node.id!=="string"||table.has(node.id)||!valid(node.origin)||!Array.isArray(node.basis)||node.basis.length>3||
     !Array.isArray(node.seed)||node.seed.length!==node.basis.length||!node.seed.every(Number.isFinite))
    throw Error("Invalid or duplicate anchor node");
  const basis=node.basis.map(a=>{
   if(!valid(a)||norm(a)<1e-12)throw Error("Invalid anchor basis");
   return a.map(x=>x/norm(a));
  });
  for(let i=0;i<basis.length;i++)for(let j=0;j<i;j++)
   if(Math.abs(dot(basis[i],basis[j]))>1e-9)throw Error("Anchor basis must be orthogonal");
  table.set(node.id,{origin:node.origin.slice(),basis,index:seed.length});seed.push(...node.seed);
 }
 const ids=new Set();
 for(const l of links){
  if(typeof l.id!=="string"||ids.has(l.id)||!table.has(l.a)||!table.has(l.b)||l.a===l.b||!Number.isFinite(l.length)||l.length<0)
   throw Error("Invalid link");
  ids.add(l.id);
 }
 const n=seed.length;
 if(n>72)throw Error("Anchor DOF budget exceeded");
 const points=x=>new Map([...table].map(([id,a])=>[id,a.origin.map((v,k)=>v+a.basis.reduce((s,b,j)=>s+b[k]*x[a.index+j],0))]));
 function evaluate(x){
  const p=points(x),r=[],J=[],lengthErrors=[];
  for(const l of links){
   const d=sub(p.get(l.a),p.get(l.b)),len=norm(d);
   lengthErrors.push({id:l.id,actual_length:len,required_length:l.length,residual:len-l.length});
   const a=table.get(l.a),b=table.get(l.b);
   // Coincidence has three linear equations, not an undefined zero-length direction.
   if(l.length===0){
    for(let k=0;k<3;k++){
     const row=Array(n).fill(0);
     a.basis.forEach((v,j)=>row[a.index+j]+=v[k]);b.basis.forEach((v,j)=>row[b.index+j]-=v[k]);
     J.push(row);r.push(d[k]);
    }
   }else{
    // Squared length divided by twice the prescribed length is smooth at zero.
    const row=Array(n).fill(0);
    a.basis.forEach((v,j)=>row[a.index+j]+=dot(d,v)/l.length);b.basis.forEach((v,j)=>row[b.index+j]-=dot(d,v)/l.length);
    J.push(row);r.push((dot(d,d)-l.length*l.length)/(2*l.length));
   }
  }
  return {p,r,J,lengthErrors,cost:dot(r,r),maxResidual:Math.max(0,...lengthErrors.map(l=>Math.abs(l.residual)))};
 }
 function eliminate(matrix,rhs=null){
  const m=matrix.map(row=>row.slice()),b=rhs?.slice(),rows=m.length,cols=m[0]?.length||0;
  const threshold=1e-10*Math.max(1,...m.flat().map(Math.abs));
  let rank=0;const pivots=[];
  for(let c=0;c<cols&&rank<rows;c++){
   let i=rank;for(let j=rank+1;j<rows;j++)if(Math.abs(m[j][c])>Math.abs(m[i][c]))i=j;
   if(Math.abs(m[i][c])<=threshold)continue;
   [m[rank],m[i]]=[m[i],m[rank]];if(b)[b[rank],b[i]]=[b[i],b[rank]];
   const q=m[rank][c];for(let k=c;k<cols;k++)m[rank][k]/=q;if(b)b[rank]/=q;
   for(let j=0;j<rows;j++)if(j!==rank){
    const q=m[j][c];for(let k=c;k<cols;k++)m[j][k]-=q*m[rank][k];if(b)b[j]-=q*b[rank];
   }
   pivots.push(c);rank++;
  }
  return {rank,solution:b&&rank===cols?b.slice(0,cols):null};
 }
 let x=seed.slice(),e=evaluate(x),lambda=1e-5,iterations=0;
 while(n&&e.maxResidual>tolerance&&iterations<maxIterations){
  iterations++;
  const H=Array.from({length:n},(_,i)=>Array.from({length:n},(_,j)=>e.J.reduce((s,row)=>s+row[i]*row[j],0)+(i===j?lambda:0)));
  const rhs=Array.from({length:n},(_,i)=>-e.J.reduce((s,row,k)=>s+row[i]*e.r[k],0));
  const step=eliminate(H,rhs).solution;
  if(!step||!step.every(Number.isFinite))break;
  const next=x.map((v,i)=>v+step[i]);const trial=evaluate(next);
  if(Number.isFinite(trial.cost)&&trial.cost<e.cost){
   x=next;e=trial;lambda=Math.max(1e-10,lambda/3);
   if(norm(step)<1e-13)break;
  }else{
   lambda*=10;if(lambda>1e12)break;
  }
 }
 const rank=eliminate(e.J).rank;
 const status=e.maxResidual<=tolerance?(rank===n?"solved":"rank_deficient"):
      (rank<n?"rank_deficient_unresolved":"inconsistent_or_unreachable");
 return {status,converged:e.maxResidual<=tolerance,rank,degrees_of_freedom:n,remaining_linearized_dof:n-rank,
         max_residual:e.maxResidual,iterations,points:Object.fromEntries(e.p),coordinates:x,residuals:e.lengthErrors,
         note:"Local seeded solve; rank deficiency may mean singularity or unconstrained freedom. Nonconvergence is not a global infeasibility proof."};
}
