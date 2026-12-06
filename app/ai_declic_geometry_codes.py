"""Finite-domain geometry encoding for the same local language model.
No repair by absolute value, no guessed dimensions, no implicit motion."""
def decode_geometry_codes(row):
    def vector(key,lo,hi):
        x=row[key]
        if not isinstance(x,list) or len(x)!=3 or any(type(v) is not int or not lo<=v<=hi for v in x):raise ValueError("Invalid "+key+" integer code")
        return [v*.5 for v in x]
    size=vector("size",1,16);offset=vector("offset",-8,8);a=row["amount"]
    if type(a) is not int or not -12<=a<=12:raise ValueError("Invalid motion amount code")
    return size,offset,a*.5
