"""Select a unique artifact-relative member, never by ambiguous basename."""
def member(archive,relative):
    if not isinstance(relative,str) or not relative or relative.startswith("/") or ".." in relative.split("/"):
        raise ValueError("Invalid artifact-relative path")
    matches=[n for n in archive.namelist() if n==relative or n.endswith("/"+relative)]
    if len(matches)!=1:
        raise ValueError("Expected exactly one artifact member "+relative+"; found "+str(len(matches)))
    return archive.read(matches[0])
