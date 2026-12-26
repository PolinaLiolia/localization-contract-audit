"""Generate a structural audit annotated with verified local knowledge receipts."""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
from proof import RULES, ROOT, EVIDENCE, require, trusted_release, verify_rule


def validate_output(requested, source, target):
    require(not requested.is_symlink(), "output must not be a symbolic link")
    output = requested.resolve()
    generated = ROOT.resolve() / ".generated"
    require(output not in (source, target), "output must not overwrite an input catalog")
    require(not output.is_relative_to(ROOT.resolve()) or output.is_relative_to(generated), "output inside the project must be in .generated")
    return output


def write_report(output, report, overwrite=False):
    """Publish a complete file atomically, never mutate an existing hard-linked inode."""
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, prefix=".l10n-report-", delete=False) as handle:
            temp = Path(handle.name)
            json.dump(report, handle, indent=2)
            handle.write("\n")
        if overwrite:
            os.replace(temp, output)
        else:
            # Atomic create without clobbering a destination that appears concurrently.
            os.link(temp, output)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "fixtures/source.json")
    parser.add_argument("--target", type=Path, default=ROOT / "fixtures/target.json")
    parser.add_argument("--output", type=Path, default=ROOT / ".generated/audit-report.json")
    parser.add_argument("--overwrite", action="store_true", help="allow replacing an existing external report file")
    args = parser.parse_args()
    source, target = args.source.resolve(), args.target.resolve()
    output = validate_output(args.output, source, target)
    overwrite = args.overwrite or output.is_relative_to(ROOT.resolve() / ".generated")
    require(overwrite or not output.exists(), "output exists; use --overwrite only if intended")
    trusted_release()
    job = subprocess.run(["node", str(ROOT / "audit.mjs"), str(source), str(target)], cwd=ROOT, text=True, capture_output=True, timeout=10)
    if job.returncode not in (0, 1):
        raise ValueError("invalid or unreadable flat string catalog")
    report = json.loads(job.stdout)
    with tempfile.TemporaryDirectory(prefix="l10n-report-") as temp:
        home = Path(temp)
        rules = {r: verify_rule(r, EVIDENCE / (r + ".receipt.json"), home) for r in RULES}
        wrong = 0
        for expected in RULES:
            for other in RULES:
                if expected == other:
                    continue
                try:
                    verify_rule(expected, EVIDENCE / (other + ".receipt.json"), home)
                except ValueError:
                    wrong += 1
                else:
                    raise ValueError("wrong-rule receipt accepted")
        require(wrong == 30, "negative receipt swap checks incomplete")
        for item in report["findings"] + report["accepted"]:
            item["evidence"] = rules[item["rule"]]
    report["negativeReceiptSwapTests"] = wrong
    report["limitations"] = "Receipts prove retrieval and pin integrity, not translation quality or the truth of a finding; separate audit tests cover the simple grammar. No catalog content enters knowledge queries."
    write_report(output, report, overwrite)
    print(f"PASS: {len(report['findings'])} findings, {len(report['accepted'])} structural passes, {wrong} valid-but-wrong receipt substitutions rejected")
    print(f"Report: {output}")


if __name__ == "__main__":
    main()
