"""One-shot local regression gate; no network, hardware or source edits."""
import argparse,hashlib,json,platform,shutil,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from . import test_report,combination_lab,exploration_lab

def fingerprint(root):
    h=hashlib.sha256()
    for folder in ("jodiag","tests"):
        for p in sorted((root/folder).rglob("*.py")):
            h.update(p.relative_to(root).as_posix().encode()+b"\0"+p.read_bytes()+b"\0")
    return h.hexdigest()

def run(folder,*,baseline=None,timeout=None):
    if timeout is None:timeout=300 if sys.platform=="win32" else 120
    if type(timeout) is not int or not 1<=timeout<=900:raise ValueError("Invalid regression timeout")
    root=Path(__file__).resolve().parents[1]
    out=Path(folder);out.mkdir(parents=True,exist_ok=False)
    before=fingerprint(root)
    cmd=[sys.executable,"-m","unittest","discover","-s","tests","-v"]
    if sys.platform.startswith("linux") and shutil.which("xvfb-run"):cmd=["xvfb-run","-a"]+cmd
    try:
        p=subprocess.run(cmd,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,check=False)
        log=p.stdout;rc=p.returncode
    except subprocess.TimeoutExpired as e:log=(e.stdout or b"")+b"\nRegression timeout\n";rc=124
    (out/"unittest.log").write_bytes(log)
    runs=[];error=None
    try:
        for i in range(2):
            r=test_report.build();test_report.save(out/f"quality-{i+1}.json",r);runs.append(r)
    except Exception as exc:error=type(exc).__name__+": "+str(exc)
    repeat=None;comparison=None
    if len(runs)==2:repeat=test_report.compare(*runs)
    if baseline is not None and runs:
        try:comparison=test_report.compare(test_report.load(baseline),runs[-1])
        except (ValueError,OSError) as exc:error="Baseline: "+str(exc)
    matrix=combination_lab.coverage([r for r in runs[-1]["scenarios"] if r["scenario"].startswith("matrix_")]) if runs else None
    matrix_ok=matrix is not None and matrix["passed"]==matrix["expected"] and not any(matrix[k] for k in ("missing","failed","duplicates","invalid","missing_pairs"))
    exploration=exploration_lab.assess([r for r in runs[-1]["scenarios"] if r["scenario"].startswith("explore_")]) if runs else None
    exploration_ok=exploration is not None and not any(exploration[k] for k in ("missing","unexpected","duplicates","invalid","missing_mutations","failures"))
    same=before==fingerprint(root)
    passed=bool(exploration_ok and matrix_ok and rc==0 and same and error is None and repeat is not None and all(r["passed"]==r["total"] for r in runs)
                and not any(repeat[k] for k in ("regressions","improvements","added","removed"))
                and (comparison is None or not comparison["regressions"] and not comparison["removed"]))
    result={"schema":"jodiag.local_regression.v1","created_utc":datetime.now(timezone.utc).isoformat(),"python":sys.version.split()[0],"platform":platform.system(),
            "source_and_tests_sha256":before,"source_unchanged":same,"unittest_exit_code":rc,"unittest_timeout_s":timeout,"quality_runs":[{"passed":r["passed"],"total":r["total"]} for r in runs],
            "matrix_coverage":matrix,"exploration_coverage":exploration,"repeat_comparison":repeat,"baseline_comparison":comparison,"error":error,"passed":passed,"hardware_access":False,
            "note":"One-shot offline gate; repeat compares scenario outcomes, not byte-identical timestamps or UUIDs."}
    (out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path);p.add_argument("--baseline",type=Path);p.add_argument("--timeout",type=int);a=p.parse_args()
    r=run(a.out,baseline=a.baseline,timeout=a.timeout);print(json.dumps({k:v for k,v in r.items() if k not in ("repeat_comparison","baseline_comparison")},indent=2));return 0 if r["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
