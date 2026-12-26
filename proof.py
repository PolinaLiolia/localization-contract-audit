"""Rebuild an isolated image, mount a copy and replay six rule citations offline."""
import json, os, subprocess, tempfile, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
BIN=ROOT/"node_modules"/".bin"
RULES=["missing-key","extra-key","blank-translation","placeholder-contract","malformed-template","reordered-placeholder"]
EVIDENCE=ROOT/"evidence"
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def run(home,prog,*args,ok=True):
    env={"PATH":os.environ["PATH"],"HOME":str(home)}
    result=subprocess.run([str(BIN/prog),*map(str,args)],env=env,cwd=ROOT,text=True,capture_output=True,timeout=30)
    if ok and result.returncode: raise RuntimeError(result.stderr+result.stdout)
    return result
def load_result(r): return json.loads(r.stdout)
def build(base):
    base.mkdir(); (base/"managed-skills").mkdir()
    c=base/"box.json"
    run(base,"knolo-box","init","--config",c,"--skills",ROOT/"cards","--managed-skills",base/"managed-skills","--agent","publisher")
    run(base,"knolo-box","build","--config",c)
    d=base/".knolo"/"box"
    pin=json.loads((d/"pins.json").read_text())["scopes"]["skills"]
    return d,pin
def main():
    EVIDENCE.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="l10n-proof-") as tmp:
        tmp=Path(tmp); built,pin=build(tmp/"publisher"); second,pin2=build(tmp/"publisher2")
        assert digest(built/"skills.v5")==digest(second/"skills.v5")==pin["sha256"]==pin2["sha256"],"nonreproducible image"
        for name in ["skills.v5","policy.json"]:
            (EVIDENCE/name).write_bytes((built/name).read_bytes())
        (EVIDENCE/"pins.json").write_text(json.dumps({k:pin[k] for k in ("sha256","stateRoot")},indent=2)+"\n")
        home=tmp/"receiver"; home.mkdir(); (home/"audit").mkdir()
        config=home/"mount.json"; pack=EVIDENCE/"skills.v5"
        assert load_result(run(home,"knolo","verify",pack))["verified"]
        run(home,"knolo","mount","add","sha256:"+pin["sha256"],"--path",pack,"--policy",EVIDENCE/"policy.json","--config",config,"--id","skills","--agent","receiver","--audit-dir",home/"audit")
        server=subprocess.Popen([str(BIN/"knolo-mcp"),"--config",str(config)],env={"PATH":os.environ["PATH"],"HOME":str(home)},cwd=ROOT,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        i=0
        def req(method,params,id=True):
            nonlocal i
            frame={"jsonrpc":"2.0","method":method,"params":params}
            if id: i+=1;frame["id"]=i
            server.stdin.write(json.dumps(frame)+"\n");server.stdin.flush()
            if not id:return
            reply=json.loads(server.stdout.readline())
            assert reply.get("id")==i and "error" not in reply, reply
            return reply["result"]
        results={}
        try:
            req("initialize",{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"l10n-contract-proof","version":"0.1.0"}})
            req("notifications/initialized",{},False)
            for rule in RULES:
                query="l10n_"+rule.replace("-","_")
                r=req("tools/call",{"name":"knolo_search","arguments":{"query":query,"limit":1}})["structuredContent"]
                assert len(r["hits"])==1
                hit=r["hits"][0]
                assert "cards/"+rule+"/SKILL.md" in hit["excerpt"] and hit["stateRoot"]==pin["stateRoot"] and hit["match"]=="all"
                bundle=home/(rule+".json")
                run(home,"knolo","receipt","export",hit["receiptId"],"--config",config,"--out",bundle,"--redact")
                verify=load_result(run(home,"knolo","receipt","verify",bundle,"--pack",pack)); assert verify["ok"] and verify["redactedCaller"]
                cite=load_result(run(home,"knolo","receipt","cite",bundle,"--pack",pack)); assert cite["pack"]["byteSha256"]==pin["sha256"]
                (EVIDENCE/(rule+".receipt.json")).write_bytes(bundle.read_bytes())
                results[rule]={"query":query,"objectId":hit["objectId"],"verify":verify,"cite":cite}
            nohit=req("tools/call",{"name":"knolo_search","arguments":{"query":"xylophone meteorite","limit":1}})["structuredContent"]
            assert not nohit["hits"]
        finally:
            server.terminate();server.wait(timeout=5)
        broken=home/"tampered.v5"; data=bytearray(pack.read_bytes());data[-1]^=1;broken.write_bytes(data)
        assert run(home,"knolo","receipt","verify",EVIDENCE/"missing-key.receipt.json","--pack",broken,ok=False).returncode!=0
        (EVIDENCE/"verification.json").write_text(json.dumps({"deterministicImage":True,"unknownQueryRejected":True,"tamperedImageRejected":True,"rules":results},indent=2)+"\n")
        print("PASS: deterministic image, six exact rule queries and verify/cite replays, unrelated query, tamper rejection")
if __name__=="__main__":main()
