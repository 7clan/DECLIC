// Geometry-independent camera framing and screen-space callout placement.
export function fitDistance(corners,tanHalfVertical,aspect,padding=1.18){
 const ty=Math.max(.01,tanHalfVertical),tx=ty*Math.max(.01,aspect);
 return Math.max(.1,...corners.map(([x,y,z])=>z+padding*Math.max(Math.abs(x)/tx,Math.abs(y)/ty)));
}
export function placeCallouts(items,width,height){
 const placed=[],margin=7;
 const overlap=(a,b)=>a.x<b.x+b.w+4&&a.x+a.w+4>b.x&&a.y<b.y+b.h+4&&a.y+a.h+4>b.y;
 for(const item of items){
  const {x,y,w,h}=item;
  if(![x,y,w,h].every(Number.isFinite)||w>width-2*margin||h>height-2*margin||x<0||x>width||y<0||y>height)continue;
  let chosen=null;
  outer:for(const d of [16,32,56,86,120,160]){
   for(const [dx,dy] of [[0,-1],[1,0],[-1,0],[0,1],[1,-1],[-1,-1],[1,1],[-1,1]]){
    const a={...item,x:Math.max(margin,Math.min(width-w-margin,x+dx*d-(dx===0?w/2:dx<0?w:0))),y:Math.max(margin,Math.min(height-h-margin,y+dy*d-(dy===0?h/2:dy<0?h:0)))};
    if(!placed.some(b=>overlap(a,b))){chosen=a;break outer;}
   }
  }
  if(chosen)placed.push(chosen);
 }
 return placed;
}
