"""Generate a structural audit annotated with verified local knowledge receipts."""
import json, os, subprocess,tempfile
from pathlib import Path
from proof import RULES,ROOT,EVIDENCE,run,load_result
def verify_rule(rule,path,home):
    bundle=json.loads(path.read_text())
    actual=load_result(run(home,"knolo","receipt","verify",path,"--pack",EVIDENCE/"skills.v5"))
    if not actual.get("ok") or actual.get("decision")!="allow" or not actual.get("redactedCaller"):
        raise ValueError("unverified rule")
    q="l10n_"+rule.replace("-","_")
    result=bundle["receipt"]["queryResult"]
    if result["plan"]["textQuery"]["terms"]!=[{"text":q,"phrase":False}] or len(result["hits"])!=1:
        raise ValueError("wrong rule receipt")
    cite=load_result(run(home,"knolo","receipt","cite",path,"--pack",EVIDENCE/"skills.v5"))
    return {"rule":rule,"receiptId":actual["receiptId"],"objectId":result["hits"][0]["objectId"],"citation":cite}
def main():
    job=subprocess.run(["node","audit.mjs","fixtures/source.json","fixtures/target.json"],cwd=ROOT,text=True,capture_output=True,timeout=10)
    if job.returncode not in (0,1): raise RuntimeError(job.stderr)
    report=json.loads(job.stdout)
    with tempfile.TemporaryDirectory(prefix="l10n-report-") as home:
        home=Path(home)
        rules={r:verify_rule(r,EVIDENCE/(r+".receipt.json"),home) for r in RULES}
        wrong=0
        for expected in RULES:
            for other in RULES:
                if expected==other:continue
                try:verify_rule(expected,EVIDENCE/(other+".receipt.json"),home)
                except ValueError:wrong+=1
                else:raise AssertionError("wrong-rule receipt accepted")
        assert wrong==30
        for item in report["findings"]+report["accepted"]:
            item["evidence"]=rules[item["rule"]]
    report["negativeReceiptSwapTests"]=wrong
    report["limitations"]="Receipts prove retrieval and pin integrity, not translation quality or the truth of a finding; separate audit tests cover the simple grammar. No catalog content enters knowledge queries."
    (EVIDENCE/"audit-report.json").write_text(json.dumps(report,indent=2)+"\n")
    print(f"PASS: {len(report['findings'])} findings, {len(report['accepted'])} structural passes, {wrong} valid-but-wrong receipt substitutions rejected")
if __name__=="__main__":main()
