"""Source-driven geometric data contracts, with no subject templates.
Rich geometry is numeric data, not generated JavaScript. Legacy shapes remain
compatible; raw AI responses must not silently discard requested dimensions.
"""
import copy,math
from typing import Literal,Annotated
from pydantic import BaseModel,ConfigDict,Field,model_validator
Vec=tuple[float,float,float]
Pair=tuple[float,float]
Positive=Annotated[float,Field(gt=0,le=100)]
class DetailedShapeBase(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    color:str=Field(default="#4488cc",pattern=r"^#[0-9a-fA-F]{6}$")
    opacity:float=Field(default=1,gt=0,le=1)
    offset:Vec=(0,0,0)
    rotation:Vec=(0,0,0)
class Ellipsoid(DetailedShapeBase):
    kind:Literal["ellipsoid"]
    radii:tuple[Positive,Positive,Positive]
class TaperedCylinder(DetailedShapeBase):
    kind:Literal["taperedCylinder"]
    top_radius:float=Field(ge=0,le=100)
    bottom_radius:float=Field(ge=0,le=100)
    height:Positive
    @model_validator(mode="after")
    def nonzero(self):
        if not (self.top_radius or self.bottom_radius):raise ValueError("Both end radii cannot be zero")
        return self
class Capsule(DetailedShapeBase):
    kind:Literal["capsule"]
    radius:Positive
    length:Positive
class RevolvedProfile(DetailedShapeBase):
    kind:Literal["revolvedProfile"]
    profile:list[Pair]=Field(min_length=2,max_length=64)
    @model_validator(mode="after")
    def check_profile(self):
        if any(r<0 or max(abs(r),abs(y))>100 for r,y in self.profile) or not any(r>0 for r,y in self.profile) or len(set(self.profile))<2:raise ValueError("Nondegenerate radial profile required")
        return self
class ExtrudedProfile(DetailedShapeBase):
    kind:Literal["extrudedProfile"]
    profile:list[Pair]=Field(min_length=3,max_length=64)
    depth:Positive
    holes:list[list[Pair]]=Field(default_factory=list,max_length=4)
    @model_validator(mode="after")
    def check_rings(self):
        for ring in [self.profile,*self.holes]:
            if not 3<=len(ring)<=64 or any(abs(x)>100 for p in ring for x in p):raise ValueError("Invalid polygon ring")
            if abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,ring[1:]+ring[:1])))<1e-8:raise ValueError("Degenerate polygon ring")
        return self
class VariableSweep(DetailedShapeBase):
    kind:Literal["variableSweep"]
    points:list[Vec]=Field(min_length=2,max_length=64)
    radii:list[tuple[Positive,Positive]]=Field(min_length=2,max_length=64)
    caps:Literal["none","start","end","both"]="none"
    subdivisions:int=Field(default=2,ge=1,le=4)
    @model_validator(mode="after")
    def check_sections(self):
        if len(self.points)!=len(self.radii) or any(abs(x)>100 for p in self.points for x in p) or any(math.dist(a,b)<1e-8 for a,b in zip(self.points,self.points[1:])):raise ValueError("One positive elliptical section per distinct ordered point required")
        return self
class IndexedSurface(DetailedShapeBase):
    kind:Literal["indexedSurface"]
    vertices:list[Vec]=Field(min_length=3,max_length=256)
    triangles:list[tuple[int,int,int]]=Field(min_length=1,max_length=512)
    @model_validator(mode="after")
    def check_faces(self):
        if any(abs(x)>100 for p in self.vertices for x in p) or any(len(set(t))!=3 or any(i<0 or i>=len(self.vertices) for i in t) for t in self.triangles):raise ValueError("Invalid indexed surface")
        for i,j,k in self.triangles:
            a,b,c=self.vertices[i],self.vertices[j],self.vertices[k]
            u=[b[q]-a[q] for q in range(3)];v=[c[q]-a[q] for q in range(3)]
            cross=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
            if math.hypot(*cross)<=1e-12*max(1e-12,math.hypot(*u)*math.hypot(*v)):raise ValueError("Degenerate indexed triangle")
        return self
REQUIRED={"box":("size",),"sphere":("radius",),"cylinder":("radius","height"),"hollowCylinder":("radius","inner_radius","height"),"torus":("radius","tube_radius"),"cone":("radius","height")}
def normalize_raw_geometry(raw):
    """Only infer mathematically equivalent aliases from explicit source data.
    No dimensions are inferred from default-filled serialized Graph objects.
    """
    data=copy.deepcopy(raw);notes=[]
    for part in data.get("parts",[]):
        for index,shape in enumerate(part.get("shapes",[])):
            kind=shape.get("kind");required=REQUIRED.get(kind,())
            missing=[k for k in required if k not in shape]
            if not missing:continue
            size=shape.get("size")
            if isinstance(size,(list,tuple)) and len(size)==3 and all(type(x) in (int,float) and math.isfinite(x) and 0<x<=100 for x in size):
                x,y,z=size
                candidate={}
                if kind in ("cylinder","hollowCylinder","cone") and math.isclose(x,z,rel_tol=1e-9,abs_tol=1e-10):candidate={"radius":x/2,"height":y}
                elif kind=="sphere" and math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-10) and math.isclose(x,z,rel_tol=1e-9,abs_tol=1e-10):candidate={"radius":x/2}
                # Never override explicitly supplied dimensions or infer an
                # unknown inner radius from an outer bounding box.
                if all(k not in shape or (type(shape[k]) in (int,float) and math.isclose(shape[k],v,rel_tol=1e-9,abs_tol=1e-10)) for k,v in candidate.items()):
                    for k,v in candidate.items():
                        if k in missing:shape[k]=v
            unresolved=[k for k in required if k not in shape]
            if unresolved:raise ValueError("Explicit geometry dimensions required: "+str(part.get("id"))+" shape "+str(index)+" "+kind+" missing "+",".join(unresolved))
            notes.append({"component_id":part.get("id"),"shape_index":index,"kind":kind,"rule":"equivalent_explicit_bounding_dimensions","fields":{k:shape[k] for k in missing},"original_size":list(size)})
    return data,notes
