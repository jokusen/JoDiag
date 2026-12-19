"""Private PDF text review queue using optional local Poppler tools.

Text hits are not validated technical facts. No OCR, schematic topology
reconstruction, network access, or automatic knowledge promotion.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import re
import shutil
import subprocess
from . import knowledge_store as k

MAX_BYTES=64*1024*1024
MAX_TEXT=8*1024*1024
MAX_PAGES=300
TOPICS={
    "troubleshooting":("troubleshooting","fehlersuche","symptom","remedy"),
    "schematic":("schematic","schaltplan","circuit diagram"),
    "power_supply":("power supply","netzteil","versorgung"),
    "protection":("protection","protect","schutzschaltung"),
    "measurement":("test point","messpunkt","measurement","bias","offset"),
    "safety":("warning","caution","safety","warnung","sicherheit"),
}

def scan_pages(pages,source):
    if not isinstance(pages,list) or not 1<=len(pages)<=MAX_PAGES:raise ValueError("Invalid page count")
    if any(not isinstance(p,str) for p in pages) or sum(len(p) for p in pages)>MAX_TEXT:raise ValueError("Invalid page text")
    if not isinstance(source,dict) or source.get("type")!="local_file" or not k.valid_hash(source.get("sha256")):
        raise ValueError("Source fingerprint required")
    rows=[]
    for i,page in enumerate(pages,1):
        lines=[" ".join(line.split()) for line in page.splitlines() if line.strip()]
        chars=sum(len(x) for x in lines)
        hits=[]
        for topic,terms in TOPICS.items():
            matches=[]
            for j,line in enumerate(lines,1):
                if any(re.search(r"(?<!\w)"+re.escape(t)+r"(?!\w)",line.casefold()) for t in terms):
                    if len(matches)<3:matches.append({"text_line":j,"excerpt":line[:200]})
            if matches:hits.append({"topic":topic,"examples":matches})
        rows.append({"page":i,"text_chars":chars,"status":"visual_review_required" if chars<80 else "text_review_candidate",
                     "hits":hits,"layout_verified":False})
    return {"schema":"jodiag.document_review.v1","kind":"unreviewed_document_candidates","source":source,
            "page_count":len(rows),"pages":rows,"visual_review_pages":sum(r["status"]=="visual_review_required" for r in rows),
            "pages_with_hits":sum(bool(r["hits"]) for r in rows),"knowledge_promoted":False,
            "vehicle_requests_sent":0,"note":"Private keyword excerpts only. PDF page numbering is physical 1-based; extracted line numbers are not printed lines. Tables and circuits require visual review."}

def extract(path,license_note):
    p=Path(path)
    if p.suffix.lower()!=".pdf" or p.is_symlink() or not p.is_file() or p.stat().st_size>MAX_BYTES:
        raise ValueError("Select bounded local PDF")
    raw=p.read_bytes()
    if len(raw)>MAX_BYTES or not raw.startswith(b"%PDF-"):raise ValueError("Invalid PDF")
    tools=[shutil.which(x) for x in ("pdfinfo","pdftotext")]
    if not all(tools):raise ValueError("Optional Poppler pdfinfo and pdftotext must be installed locally")
    source={"type":"local_file","reference":p.name,"locator":"Physical PDF pages","sha256":hashlib.sha256(raw).hexdigest(),
            "license_note":k.text(license_note),"revision":"local fingerprint"}
    with TemporaryDirectory() as td:
        snapshot=Path(td)/"source.pdf";snapshot.write_bytes(raw)
        output=Path(td)/"pages.txt"
        info=subprocess.run([tools[0],str(snapshot)],capture_output=True,timeout=20,check=True)
        m=re.search(rb"(?m)^Pages:\s+(\d+)\s*$",info.stdout)
        if not m or not 1<=int(m[1])<=MAX_PAGES:raise ValueError("PDF page count unavailable or too large")
        n=int(m[1])
        subprocess.run([tools[1],"-layout","-enc","UTF-8",str(snapshot),str(output)],
                       capture_output=True,timeout=60,check=True)
        if output.stat().st_size>MAX_TEXT:raise ValueError("Extracted text too large")
        pages=output.read_bytes().decode("utf-8").split("\f")
        if pages[-1]=="":pages.pop()
        if len(pages)!=n:raise ValueError("PDF page count mismatch")
    return scan_pages(pages,source)

def candidate_entry(report,path,page,ident,scope,title,summary,conditions,checks,*,confirmed=False):
    if confirmed is not True:raise ValueError("Confirm visual source inspection")
    if report.get("schema")!="jodiag.document_review.v1" or type(page) is not int or not 1<=page<=report["page_count"]:
        raise ValueError("Select physical page")
    src=k.source_file(path,f"PDF page {page}",report["source"]["license_note"])
    if src["sha256"]!=report["source"]["sha256"] or src["reference"]!=report["source"]["reference"]:
        raise ValueError("Source changed")
    return k.entry(ident,"manufacturer_reference" if scope["type"]=="exact" else "general_reference",
                   title,scope,summary,conditions,checks,[src])
