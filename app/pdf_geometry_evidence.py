"""Bounded PDF drawing evidence. Coordinates in original PDF page points,
not physical units. No semantic interpretation, depth inference or templates.
"""
import math
def page_geometry(page,max_paths=24,max_commands=24,max_images=16):
    box=list(page.rect);w,h=page.rect.width,page.rect.height
    def coords(value):
        if isinstance(value,(int,float)):return round(float(value),3)
        try:return [coords(v) for v in value]
        except TypeError:return None
    drawings=page.get_drawings()
    ranked=[]
    for i,p in enumerate(drawings):
        r=p.get("rect")
        if r is None or not all(math.isfinite(x) for x in r):continue
        items=p.get("items",[])
        # Retain complete small contours, never quietly truncate a path.
        if not items or len(items)>max_commands:continue
        if r.width>=.95*w and r.height>=.95*h:continue
        extent=max(r.width,r.height);score=extent*min(len(items),10)
        ranked.append((score,i,p))
    paths=[]
    for _,i,p in sorted(ranked,key=lambda x:(-x[0],x[1]))[:max_paths]:
        commands=[]
        for item in p["items"]:
            commands.append([item[0],*[coords(v) for v in item[1:]]])
        paths.append({"id":"v"+str(i),"bounds":coords(p["rect"]),"commands":commands,"closed":bool(p.get("closePath")),"fill":coords(p.get("fill")),"stroke":coords(p.get("color"))})
    rasters=[]
    for i,p in enumerate(page.get_image_info()[:max_images]):
        rasters.append({"id":"r"+str(i),"bounds":coords(p["bbox"]),"width_px":p["width"],"height_px":p["height"]})
    return {"coordinate_space":"PDF_page_points_y_down","page":page.number+1,"page_bounds":box,"vector_path_count":len(drawings),"paths_returned":len(paths),"omitted_path_count":len(drawings)-len(paths),"paths":paths,"embedded_images":rasters,"note":"Drawing candidates may include decorations or chart marks. Match source pixels before interpreting. Raster image regions have bounds only; depth and physical units are unspecified."}

def compact_schema(schema):
    """Remove annotation noise, retain all validation-bearing schema fields."""
    if isinstance(schema,dict):return {k:compact_schema(v) for k,v in schema.items() if k not in ("title","description","examples","default")}
    if isinstance(schema,list):return [compact_schema(x) for x in schema]
    return schema
