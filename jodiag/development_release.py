"""One-shot rollout evidence. Never grants authority or changes managed services."""
from contextlib import closing
from pathlib import Path
import argparse,hashlib,json,os,sqlite3,subprocess
from . import development_store as store

OWNER=Path("/opt/jotasks-managed/owner")
PROBE="""import json,sys,time
sys.path.insert(0,'/opt/jotasks-managed/owner')
import host_observation as h, resource_policy as r, project_host_evidence as e, project_regression as p
import project_pinned_launcher as launcher, project_kernel_review as kernel
import project_passive_health as passive, project_host_review as review, routine_policy as routine
from pathlib import Path
try:
    passive_result=review.assess(passive.collect(),None,int(time.time()),routine.boot_id())
    passive_reasons=passive_result["reasons"]
except (OSError,ValueError,TypeError):
    passive_reasons=["PASSIVE_REVIEW_UNAVAILABLE"]
print(json.dumps({'pinned_launcher_verified':launcher.available(),'kernel_qualification':kernel.read(),'passive_review_reasons':passive_reasons,'owner_release':Path('/opt/jotasks-managed/owner').resolve().name,'resource':h.validate(h.read_observation(r.read_linux_snapshot())),'host_receipt_available':e.read() is not None,'installed_regression_profile':p.PROFILE}))
"""
def readiness():
    if not OWNER.is_dir():return {"ready":False,"blockers":["MANAGED_OWNER_UNAVAILABLE"],"authority_issued":False}
    try:
        p=subprocess.run(["/usr/bin/python3","-I","-B","-c",PROBE],capture_output=True,text=True,timeout=20,check=True)
        measured=json.loads(p.stdout)
        if type(measured["host_receipt_available"]) is not bool or not isinstance(measured["resource"]["reasons"],list):raise ValueError("Invalid probe")
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
        return {"ready":False,"blockers":["MANAGED_PROBE_FAILED"],"authority_issued":False}
    blockers=list(measured["resource"]["reasons"])
    if measured.get("pinned_launcher_verified") is not True:blockers.append("PINNED_LAUNCHER_UNVERIFIED")
    k=measured.get("kernel_qualification")
    if not isinstance(k,dict) or k.get("qualified_window") is not True or k.get("error_count")!=0:blockers.append("KERNEL_QUALIFICATION_UNVERIFIED")
    if not measured["host_receipt_available"]:blockers.append("INDEPENDENT_HOST_RECEIPT_MISSING")
    if measured["installed_regression_profile"]!="jodiag-offline-development-v1":blockers.append("JODIAG_PROFILE_NOT_REGISTERED")
    # Even a receipt and matching profile are not sufficient: existing owner must approve
    # the exact source, policy, custody and schedule. Never fabricate that authority.
    blockers.append("MANAGED_SCOPE_ACTIVATION_NOT_VERIFIED")
    return {**measured,"ready":False,"blockers":blockers,"authority_issued":False,"schedule_changed":False}

def backup(source,destination):
    src=Path(source).absolute();dst=Path(destination).absolute()
    if src.is_symlink() or not src.is_file() or dst.exists() or dst.is_symlink():raise ValueError("Existing regular source and new destination required")
    fd=os.open(dst,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    try:
        with closing(sqlite3.connect(src.as_uri()+"?mode=ro",uri=True,timeout=10)) as a,closing(sqlite3.connect(dst)) as b:
            a.execute("PRAGMA query_only=ON")
            if a.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:raise ValueError("Source database integrity")
            a.backup(b)
            if b.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:raise ValueError("Backup integrity")
            if b.execute("PRAGMA foreign_key_check").fetchone() is not None:raise ValueError("Backup foreign keys")
            counts={t:b.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("cases","outcomes","reports","case_projects")}
        return {"backup_sha256":hashlib.sha256(dst.read_bytes()).hexdigest(),"counts":counts,"integrity":"ok"}
    except Exception:
        dst.unlink(missing_ok=True)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--backup-source",type=Path);p.add_argument("--backup-to",type=Path);a=p.parse_args()
    if bool(a.backup_source)!=bool(a.backup_to):p.error("Both backup paths are required")
    r=readiness()
    if a.backup_source:r["backup"]=backup(a.backup_source,a.backup_to)
    print(json.dumps(r,ensure_ascii=False,indent=2))
    return 0
if __name__=="__main__":raise SystemExit(main())
