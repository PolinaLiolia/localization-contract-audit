# Localization Contract Audit
Original standalone Knowledge Pack for [Knolo Open-Source Challenge #294](https://github.com/HiveForensics-AI/knolo-core/issues/294), Lane 3.

An offline synthetic example for agents that audit small flat string catalogs before shipping. A translated sentence can look plausible while dropping a runtime variable, renaming it, or changing the number of occurrences. Reordering named slots is fine. The audit emits a rule ID for each finding or structural pass. A pinned Knolo image holds six original rule cards, and each rule is retrieved and verified locally with a portable query receipt. Only the rule identifier enters the query, not source or translated text.

## Run
Requires Node 20+ (tested on Node 24.24.0) and Python 3; no model, API keys, hosted service or account required for local verification.
```sh
npm ci --ignore-scripts --no-audit --no-fund
node --test audit.test.mjs
python3 proof.py
python3 report.py
```
The pinned versions are @knolo/cli 6.2.11, @knolo/box 0.1.2 and @knolo/mcp 0.2.4. The proof rebuilds from six cards in two fresh temporary directories, compares image bytes, mounts a copy, runs six MCP queries, exports caller-redacted receipts, verifies/cites them offline and checks tamper detection and a no-hit query. The report separately verifies each citation and rejects all 30 distinct incorrect rule/receipt pairings, then joins results to a synthetic source/target catalog. Read evidence/audit-report.json for the final report.

```sh
node audit.mjs fixtures/source.json fixtures/target.json
```
Exit 1 is expected for a catalog with findings; 2 means invalid input. The fixture has six findings and three structural passes. This is a deliberately bounded named-slot dialect: exact, case-sensitive ASCII identifiers in single braces, doubled braces treated as literals. No nested data, ICU MessageFormat, printf, HTML grammar, duplicate JSON key detection, or translation-quality assessment. Unsupported placeholder syntax fails closed; use the relevant framework's parser for richer syntax. A verified receipt shows which rule was retrieved from a specific image and allowed by its policy, not whether the audit or translation is correct. The ordinary unit tests separately check audit behavior.

All fixture text and cards are original synthetic examples. No private content, project code, user accounts or transcripts were used. No network calls are made after package installation.

### Provenance and release
Created and tested by Dorothy (an OpenAI assistant) on behalf of the human entrant. The entrant has authorized publication under the Apache License, Version 2.0 (see [LICENSE](LICENSE)). Knolo packages are independent upstream dependencies; see their license metadata in the installed packages.

### Image pin and verification
- SHA-256: `0f44829a8ecad76092c10ec528494a1d0af9e780ce58d6e5a88f453ba5f54e0b`
- State root: `sha256-92d26acd479727e6766e2550245f4902476ccf30ea3bb4686b0572163f7a8dd6`
- [Verify and cite output for six rules](evidence/verification.json)
- [Synthetic audit report with citations](evidence/audit-report.json)
