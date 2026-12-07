"""Advisory lexical type evidence, not a geometry gate or subject dictionary.

Enumerate all noun senses of the complete phrase and its parsed head. Keep
ambiguity and out-of-vocabulary terms visible; never equate lexical type with
source relevance or actual required geometry.
"""
def lexical_roles(nlp,wn,candidates):
    roots={"physical":wn.synset("physical_entity.n.01"),"abstract":wn.synset("abstraction.n.06")}
    def senses(term):
        out=[]
        for syn in wn.synsets(term.replace(" ","_"),pos=wn.NOUN):
            ancestors=set(syn.closure(lambda s:s.hypernyms()+s.instance_hypernyms()))|{syn}
            kinds=[k for k,r in roots.items() if r in ancestors]
            out.append({"synset":syn.name(),"lexname":syn.lexname(),"kinds":kinds,"definition":syn.definition()})
        return out
    rows=[]
    for c in candidates:
        name=c["name"]
        tokens=nlp(name)
        head=next((t.lemma_.lower() for t in tokens if t.dep_=="ROOT" and t.pos_ in ("NOUN","PROPN")),None)
        full=senses(name.lower())
        fallback=senses(head) if head and not full else []
        used=full or fallback
        kinds=sorted({k for s in used for k in s["kinds"]})
        status="no_lexical_sense" if not used else "ambiguous_or_unclassified" if len(kinds)!=1 or any(not s["kinds"] for s in used) else kinds[0]+"_lexical_senses_only"
        rows.append({"id":c["id"],"name":name,"status":status,"scope":"whole_phrase" if full else "parsed_head_only" if fallback else "unresolved","head":head,"senses":used,"source_relevance_verified":False,"physical_identity_verified":False})
    return rows
