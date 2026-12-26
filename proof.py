"""Rebuild and verify the submitted image without rewriting release evidence."""
import hashlib
import json
import os
import queue
import subprocess
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BIN = ROOT / "node_modules" / ".bin"
EVIDENCE = ROOT / "evidence"
# These constants are the externally advertised challenge pin and rule bindings.
# Update only as an intentional new release, never as part of a verification run.
PIN = {
    "sha256": "0f44829a8ecad76092c10ec528494a1d0af9e780ce58d6e5a88f453ba5f54e0b",
    "stateRoot": "sha256-92d26acd479727e6766e2550245f4902476ccf30ea3bb4686b0572163f7a8dd6",
}
POLICY_SHA256 = "5193117425ca38a311831e83f98671c260bea6b1746d52b5fc6aa2d8b658ffd9"
OBJECTS = {
    "missing-key": "sha256-ff3a52fba60450bd2217582183bb6ee55d9116bb3b5431eb9eea9787fc0f2037",
    "extra-key": "sha256-a063d0147ad175a9f08fcfb8d43760dc55bae6f031ef6eb35dfe45559050e2ac",
    "blank-translation": "sha256-a909a3672022f1a918fff84723be40af0ca840bc7b5524a7160a882188d4603f",
    "placeholder-contract": "sha256-a0ef47781e80b851c8a3e82d8c9d073a7c383105a1b59fd6d3e502bb8f0ed0ef",
    "malformed-template": "sha256-1a3063af2cc9f285ddc5a31b5786ccaa0eeb910a6b373124b9510cd085649d10",
    "reordered-placeholder": "sha256-7e1eac0dceb6c9a4a09823c7fbf948870837768e9b89c113bb0fef40b615ab10",
}
RULES = tuple(OBJECTS)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def trusted_release(evidence=EVIDENCE):
    require(json.loads((evidence / "pins.json").read_text()) == PIN, "release pin manifest differs from advertised pin")
    require(digest(evidence / "skills.v5") == PIN["sha256"], "image does not match advertised pin")
    require(digest(evidence / "policy.json") == POLICY_SHA256, "policy differs from approved policy")


def env(home):
    return {"PATH": os.environ["PATH"], "HOME": str(home)}


def run(home, prog, *args, ok=True):
    result = subprocess.run([str(BIN / prog), *map(str, args)], env=env(home), cwd=ROOT, text=True, capture_output=True, timeout=30)
    if ok and result.returncode:
        raise RuntimeError(f"{prog} exited {result.returncode}")
    return result


def load_result(result):
    return json.loads(result.stdout)


def build(base):
    base.mkdir()
    (base / "managed-skills").mkdir()
    config = base / "box.json"
    run(base, "knolo-box", "init", "--config", config, "--skills", ROOT / "cards", "--managed-skills", base / "managed-skills", "--agent", "publisher")
    run(base, "knolo-box", "build", "--config", config)
    directory = base / ".knolo" / "box"
    pin = json.loads((directory / "pins.json").read_text())["scopes"]["skills"]
    require({k: pin[k] for k in PIN} == PIN and digest(directory / "skills.v5") == PIN["sha256"], "rebuilt image differs from advertised pin")
    require(digest(directory / "policy.json") == POLICY_SHA256, "rebuilt policy differs from approved policy")
    return directory


def verify_rule(rule, path, home, evidence=EVIDENCE):
    """Verify a portable receipt, then bind it to the advertised image, policy and exact rule."""
    trusted_release(evidence)
    require(rule in OBJECTS, "unknown rule")
    bundle = json.loads(path.read_text())
    pack = evidence / "skills.v5"
    actual = load_result(run(home, "knolo", "receipt", "verify", path, "--pack", pack))
    require(actual.get("ok") is True and actual.get("decision") == "allow" and actual.get("redactedCaller") is True, "unverified rule")
    require(actual.get("byteSha256") == PIN["sha256"] and actual.get("stateRoot") == PIN["stateRoot"] and actual.get("principal") == "box:reader", "receipt pin or principal mismatch")
    require(bundle.get("policy") == json.loads((evidence / "policy.json").read_text()), "receipt policy mismatch")
    query = "l10n_" + rule.replace("-", "_")
    receipt = bundle["receipt"]
    result = receipt["queryResult"]
    plan = result["plan"]
    require(receipt["query"] == query and receipt["match"] == "all" and receipt["hitCount"] == 1, "wrong rule receipt")
    require(plan["textQuery"]["terms"] == [{"text": query, "phrase": False}] and plan["textQuery"]["mode"] == "all" and plan["limit"] == 1 and plan["filters"] == [], "wrong query plan")
    require(result["stateRoot"] == PIN["stateRoot"] and result["hits"] == [{"objectId": OBJECTS[rule], "kind": "chunk"}], "wrong rule object")
    cite = load_result(run(home, "knolo", "receipt", "cite", path, "--pack", pack))
    require(cite.get("pack") == {"byteSha256": PIN["sha256"], "stateRoot": PIN["stateRoot"]}, "citation pin mismatch")
    return {"rule": rule, "receiptId": actual["receiptId"], "objectId": OBJECTS[rule], "citation": cite}


def receive_lines(stream, output):
    try:
        for line in stream:
            output.put(line)
    finally:
        output.put(None)


def main():
    trusted_release()
    with tempfile.TemporaryDirectory(prefix="l10n-proof-") as temp:
        temp = Path(temp)
        built = build(temp / "publisher")
        second = build(temp / "publisher2")
        require(digest(built / "skills.v5") == digest(second / "skills.v5"), "image not deterministic")
        home = temp / "receiver"
        home.mkdir()
        (home / "audit").mkdir()
        config = home / "mount.json"
        pack = home / "skills.v5"
        pack.write_bytes((built / "skills.v5").read_bytes())
        require(load_result(run(home, "knolo", "verify", pack))["verified"] is True, "image verify failed")
        run(home, "knolo", "mount", "add", "sha256:" + PIN["sha256"], "--path", pack, "--policy", EVIDENCE / "policy.json", "--config", config, "--id", "skills", "--agent", "receiver", "--audit-dir", home / "audit")
        with tempfile.TemporaryFile() as err:
            server = subprocess.Popen([str(BIN / "knolo-mcp"), "--config", str(config)], env=env(home), cwd=ROOT, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
            output = queue.Queue()
            reader = threading.Thread(target=receive_lines, args=(server.stdout, output), daemon=True)
            reader.start()
            counter = 0

            def req(method, params, response=True):
                nonlocal counter
                frame = {"jsonrpc": "2.0", "method": method, "params": params}
                if response:
                    counter += 1
                    frame["id"] = counter
                server.stdin.write(json.dumps(frame) + "\n")
                server.stdin.flush()
                if not response:
                    return None
                try:
                    line = output.get(timeout=15)
                except queue.Empty as exc:
                    raise TimeoutError(f"MCP response timed out: {method}") from exc
                require(line is not None, "MCP server closed output")
                reply = json.loads(line)
                require(reply.get("id") == counter and "error" not in reply, "invalid MCP response")
                return reply["result"]

            try:
                req("initialize", {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "l10n-contract-proof", "version": "0.2.0"}})
                req("notifications/initialized", {}, False)
                for rule in RULES:
                    query = "l10n_" + rule.replace("-", "_")
                    result = req("tools/call", {"name": "knolo_search", "arguments": {"query": query, "limit": 1}})["structuredContent"]
                    require(len(result["hits"]) == 1, "expected one MCP hit")
                    hit = result["hits"][0]
                    require(hit["objectId"] == OBJECTS[rule] and "cards/" + rule + "/SKILL.md" in hit["excerpt"] and hit["stateRoot"] == PIN["stateRoot"] and hit["match"] == "all", "wrong retrieved rule")
                    bundle = home / (rule + ".json")
                    run(home, "knolo", "receipt", "export", hit["receiptId"], "--config", config, "--out", bundle, "--redact")
                    verify_rule(rule, bundle, home)
                nohit = req("tools/call", {"name": "knolo_search", "arguments": {"query": "xylophone meteorite", "limit": 1}})["structuredContent"]
                require(not nohit["hits"], "unrelated query matched")
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)
                server.stdin.close()
                reader.join(timeout=2)
                server.stdout.close()
        broken = home / "tampered.v5"
        data = bytearray(pack.read_bytes())
        data[-1] ^= 1
        broken.write_bytes(data)
        require(run(home, "knolo", "receipt", "verify", home / "missing-key.json", "--pack", broken, ok=False).returncode != 0, "tampered image accepted")
        print("PASS: advertised image and policy, two deterministic builds, six exact rule queries and verify/cite replays, unrelated query, tamper rejection; release evidence unchanged")


if __name__ == "__main__":
    main()
