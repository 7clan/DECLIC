"""Small-model structured planning codes; no automatic motion invention."""
def motion_menu():
    return ["fixed"]+[f"{k}_{a}_{sign}{n}" for k in ("hinge","slide") for a in "xyz" for sign in ("p","m") for n in (1,2,3,4,6,12)]
def decode_motion(code):
    if code=="fixed":return "fixed","x",0.
    if code not in motion_menu():raise ValueError("Invalid local motion code")
    kind,axis,value=code.split("_")
    return kind,axis,(1 if value[0]=="p" else -1)*int(value[1:])*.5
def selected_ids(raw,allowed):
    ids=raw.get("ids")
    if not isinstance(ids,list) or not 1<=len(ids)<=6 or any(type(i) is not int or i not in allowed for i in ids) or len(set(ids))!=len(ids):raise ValueError("Invalid independently selected source candidates")
    return ids
