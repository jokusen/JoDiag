"""Compare DDT XML index records, without installing definitions or accessing a car."""
import pathlib
import zipfile
import xml.etree.ElementTree as ET
FIELDS = ("DiagVersion", "Supplier", "Soft", "Version")
MAX_INDEX = 64 * 1024 * 1024

class _NoDTD(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError("DTD/entity declarations not accepted")

def parse_xml(raw):
    # Reject DTDs even in UTF-16 encoded files, not only ASCII byte patterns.
    return ET.fromstring(raw, parser=ET.XMLParser(target=_NoDTD()))

def load(path):
    path = pathlib.Path(path)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = [i for i in z.infolist() if i.filename.replace("\\", "/").split("/")[-1].lower() == "eculist.xml"]
            if len(names) != 1 or names[0].file_size > MAX_INDEX:
                raise ValueError("Expected one bounded XML index")
            raw = z.read(names[0])
    else:
        if path.stat().st_size > MAX_INDEX:
            raise ValueError("Index too large")
        raw = path.read_bytes()
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("DTD/entity declarations not accepted")
    return parse_xml(raw)

def compare(root, group, identifiers, project=None):
    if len(identifiers) != 4 or any(not str(x).strip() for x in identifiers):
        raise ValueError("Four non-empty identifiers required")
    wanted = tuple(str(x).strip().upper() for x in identifiers)
    hits = []
    for f in root.findall("Function"):
        if f.get("Name") != group:
            continue
        for t in f.findall("Target"):
            for a in t.findall("AutoIdents/AutoIdent"):
                actual = tuple(a.get(k, "").strip().upper() for k in FIELDS)
                differences = [k for k,x,y in zip(FIELDS,actual,wanted) if x != y]
                if len(differences) > 2:
                    continue
                projects = [p.tag for p in t.findall("Projects/*")]
                applicable = project is None or project.casefold() in [p.casefold() for p in projects]
                hits.append({"file": t.get("href"), "identifiers": actual,
                             "differences": differences, "exact": not differences,
                             "project_match": applicable,
                             "protocol": t.findtext("Protocol")})
    return sorted(hits,key=lambda h:(h["exact"] and h["project_match"],h["exact"],h["project_match"],-len(h["differences"])),reverse=True)
