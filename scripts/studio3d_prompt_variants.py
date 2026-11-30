"""Test-only prompt interventions. The production generator is unchanged."""
import hashlib

VARIANTS=("pure","helpers","examples")
EXAMPLES="""Executable API examples (illustrative coordinates, not a required model):
const mat = new THREE.MeshStandardMaterial({color:0x4488cc});
const solid = api.cylinder([0,0,0],[0,2,0],0.4,mat);
const tube = api.hollowCylinder([2,0,0],[2,3,0],0.7,0.5,mat);
const {mount,spin,length} = api.segment([0,0,0],[1,2,3]);
spin.add(new THREE.Mesh(new THREE.BoxGeometry(.3,length,.3),mat)); scene.add(mount);
const tip = api.pointOn([0,0,0],[2,3,0],0.5);
api.alignY(solid,[0,0,0],tip);
const moving = new THREE.Mesh(new THREE.BoxGeometry(.4,.4,.4),mat);scene.add(moving);
const motion = api.track(moving,[{at:0,position:[0,0,0]},{at:.5,position:[1,2,0]},{at:1,position:[1,2,0]}]);
const shell = new THREE.Mesh(new THREE.BoxGeometry(4,4,4),mat);scene.add(shell);
api.expose(shell,[0,0,0]); // separate shell and internal meshes
// Alternative fixed cutaway: api.cutaway(shell,[-1,0,0],[0,0,0]);
api.label("component",moving,[0,.5,0]);api.bounds([0,0,0],5);
// Return ONE update function for the whole model:
return p=>{motion(p);spin.rotation.y=api.phase(p,.25,.75)*2*Math.PI;};
// IMPORTANT: a and b are THREE.Vector3 or arrays [x,y,z], NOT separate scalar arguments.
// The material is an actual THREE.Material. track returns a function, not an object.
// Adapt shapes, positions, language and timing to your real source.
"""

def transform(prompt,variant):
    if variant not in VARIANTS:raise ValueError("Unknown helper comparison arm")
    if variant=="helpers":return prompt
    start=prompt.index("- Optional tools (parent-space coordinates):")
    end=prompt.index("- api.label(",start)
    if variant=="pure":
        prompt=prompt[:start]+"""- Use standard THREE geometry, transforms, materials, groups, vectors and math for construction and animation. Do not call DÉCLIC-specific spatial, clipping or keyframe helpers. Use ordinary Three.js hollow meshes, open/cutaway geometry or selective material transparency. Calculate timing with ordinary arithmetic and THREE.MathUtils.clamp. The common renderer label and bounds utilities below remain available solely for presentation.\n"""+prompt[end:]
        return prompt
    # Identical original prompt, plus tested usage examples before the source JSON.
    marker="\nNarrate only what the lesson actually depicts,"
    if prompt.count(marker)!=1:raise ValueError("Prompt contract changed")
    return prompt.replace(marker,"\n"+EXAMPLES+marker,1)

def digest(prompt):return hashlib.sha256(prompt.encode()).hexdigest()
