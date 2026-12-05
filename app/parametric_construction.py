"""Typed construction programs; the model never supplies geometry JavaScript."""
import json,math
from typing import Annotated,Literal
from pydantic import Field,model_validator
from .structural_scene3d import Strict,Shape,Part,Graph,Chapter,NamedAnchor,Vec,assemble_payload,anchor_inventory
from .spatial_compatibility import namespace_anchors
Vec2=tuple[float,float]
Positive=Annotated[float,Field(gt=0,le=100)]
Color=Annotated[str,Field(pattern=r"^#[0-9a-fA-F]{6}$")]

def bounded(points):
    if any(not math.isfinite(x) or abs(x)>100 for p in points for x in p):raise ValueError("Coordinates outside scene budget")

def area(points):
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(points,points[1:]+points[:1]))/2

class Primitive(Strict):
    op:Literal["primitive"]
    shape:Shape
class Operation(Strict):
    color:Color
    offset:Vec=(0,0,0)
    rotation:Vec=(0,0,0)
    @model_validator(mode="after")
    def pose(self):
        bounded([self.offset,self.rotation]);return self
class Extrude(Operation):
    op:Literal["extrude"]
    outline:list[Vec2]=Field(min_length=3,max_length=64)
    holes:list[list[Vec2]]=Field(default_factory=list,max_length=8)
    depth:Positive
    @model_validator(mode="after")
    def polygon(self):
        for p in [self.outline,*self.holes]:
            bounded(p)
            if not 3<=len(p)<=64 or abs(area(p))<1e-8:raise ValueError("Degenerate or oversized profile")
        return self
class Revolve(Operation):
    op:Literal["revolve"]
    profile:list[Vec2]=Field(min_length=2,max_length=64)
    @model_validator(mode="after")
    def radial(self):
        bounded(self.profile)
        if any(x<0 for x,y in self.profile) or len(set(self.profile))<2:raise ValueError("Invalid radial profile")
        return self
class Sweep(Operation):
    op:Literal["sweep"]
    path:list[Vec]=Field(min_length=2,max_length=40)
    radius:Positive
    @model_validator(mode="after")
    def path_valid(self):
        bounded(self.path)
        if any(math.dist(a,b)<1e-8 for a,b in zip(self.path,self.path[1:])):raise ValueError("Repeated path point")
        return self
class Pipe(Operation):
    op:Literal["pipe"]
    start:Vec
    end:Vec
    outer_radius:Positive
    inner_radius:Positive
    @model_validator(mode="after")
    def dimensions(self):
        bounded([self.start,self.end])
        if self.inner_radius>=self.outer_radius or math.dist(self.start,self.end)<1e-8:raise ValueError("Invalid hollow pipe")
        return self
class Section(Strict):
    y:float
    center:Vec2=(0,0)
    radii:tuple[Positive,Positive]
    twist:float=0
    inner_radii:tuple[Positive,Positive]|None=None
    @model_validator(mode="after")
    def valid(self):
        bounded([self.center,(self.y,self.twist)])
        if self.inner_radii and any(a>=b for a,b in zip(self.inner_radii,self.radii)):raise ValueError("Inner radii must be smaller")
        return self
class Loft(Operation):
    op:Literal["loft"]
    sections:list[Section]=Field(min_length=2,max_length=24)
    @model_validator(mode="after")
    def ordered(self):
        if any(a.y>=b.y for a,b in zip(self.sections,self.sections[1:])):raise ValueError("Loft sections must increase along Y")
        if len({s.inner_radii is not None for s in self.sections})!=1:raise ValueError("Specify all inner sections or none")
        return self
Geometry=Annotated[Primitive|Extrude|Revolve|Sweep|Pipe|Loft,Field(discriminator="op")]
class DesignPart(Strict):
    id:str
    parent_id:str|None=None
    local_offset:Vec=(0,0,0)
    rotation:Vec=(0,0,0)
    named_anchors:list[NamedAnchor]=Field(default_factory=list,max_length=16)
    label:str=""
    expose:bool=False
    operations:list[Geometry]=Field(default_factory=list,max_length=12)
class Program(Strict):
    parts:list[DesignPart]=Field(min_length=1,max_length=48)
    fixed_ids:list[str]=Field(default_factory=list,max_length=48)
    steps:list[Chapter]=Field(min_length=1,max_length=6)

def js(v):return json.dumps(v,ensure_ascii=True,separators=(",",":"),allow_nan=False)
def code_for(op):
    if isinstance(op,Extrude):expr="api.extrude("+",".join([js(op.outline),js(op.depth),js(op.color),js({"holes":op.holes})])+")"
    elif isinstance(op,Revolve):expr="api.revolve("+js(op.profile)+","+js(op.color)+")"
    elif isinstance(op,Sweep):expr="api.sweep("+js(op.path)+","+js(op.radius)+","+js(op.color)+")"
    elif isinstance(op,Pipe):expr="api.hollowCylinder("+",".join(map(js,[op.start,op.end,op.outer_radius,op.inner_radius,op.color]))+")"
    elif isinstance(op,Loft):expr="api.loft("+js([s.model_dump(mode="json") for s in op.sections])+","+js(op.color)+")"
    else:raise ValueError("Unsupported operation")
    if isinstance(op,Pipe):
        # Pipe constructor already supplies its own pose. Apply additional rigid
        # transform to a wrapper rather than overwriting its end-point pose.
        return "{const q=new THREE.Group();const m="+expr+";q.add(m);q.position.set(..."+js(op.offset)+");q.rotation.set(..."+js(op.rotation)+");group.add(q);}"
    return "{const m="+expr+";m.position.set(..."+js(op.offset)+");m.rotation.set(..."+js(op.rotation)+");group.add(m);}"

def compile_program(plan,raw):
    prog=Program.model_validate(raw)
    ids=[p.id for p in prog.parts];declared={c.id:c for c in plan.components}
    if len(set(ids))!=len(ids) or set(ids)!=set(declared):raise ValueError("Program must cover each blueprint identity exactly once")
    if len(set(prog.fixed_ids))!=len(prog.fixed_ids) or not set(prog.fixed_ids)<=set(ids):raise ValueError("Invalid fixed IDs")
    parts=[];counts={}
    for p in prog.parts:
        bounded([p.local_offset,p.rotation,*[a.local_point for a in p.named_anchors]])
        if declared[p.id].kind=="physical" and not p.operations:raise ValueError("Empty physical component: "+p.id)
        shapes=[o.shape for o in p.operations if isinstance(o,Primitive)]
        codes=[code_for(o) for o in p.operations if not isinstance(o,Primitive)]
        for o in p.operations:counts[o.op]=counts.get(o.op,0)+1
        parts.append(Part(id=p.id,parent_id=p.parent_id,local_offset=p.local_offset,rotation=p.rotation,named_anchors=p.named_anchors,label=p.label,expose=p.expose,shapes=shapes,module_code="".join(codes)))
    graph,edits=namespace_anchors(Graph(parts=parts,steps=prog.steps))
    assemble_payload(plan,graph);anchor_inventory(graph)
    return graph,{"program":prog.model_dump(mode="json"),"operations":counts,"anchor_edits":edits,"geometry_code_authorship":"deterministic_compiler"}
