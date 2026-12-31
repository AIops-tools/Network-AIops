# Live verification status

## Deployment guidance — v0.15.6 (2026-12-31)

Explain how to inject the master password at launch and protect process environments, legacy files and backups. Keep enable secrets out of YAML and protect complete device backups.

Documentation review only. The examples describe deployment choices. They do not change defaults, enforce access controls or establish new live verification. Runtime and governance code are unchanged.

References include [OWASP Secrets Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html).

## Response integrity — v0.15.5 (2026-12-29)

Report incomplete interface and hardware telemetry as unknown, retain observed faults, and distinguish an unknown CLI verdict from confirmed issues. Missing uptime and sensor states stay null.

Local regressions in `tests/test_response_integrity.py` exercise driver fixtures. No new live deployment verification is claimed. These checks cover the tested paths and do not validate every upstream response schema.

References include [NAPALM getter contracts](https://napalm.readthedocs.io/en/latest/base.html). The decision to require data for a JSON read is a client contract.

## Audit input privacy — v0.15.4 (2026-12-29)

- Local regressions exercise 3 MCP sensitive-field cases and 0 direct CLI cases (9 tests). Fields: `config_text`.
- The same tests fail against the previous released source in an isolated Git archive; the operation receives the original input and new audit parameter values are `***`. Pending intents and final outcomes are checked for applicable write paths. Synthetic operation probes isolate the existing audit integration; this is not a new live-platform verification.
- Only caller declarations and the CLI decorator factory changed. The vendored governance files are byte-for-byte unchanged. Existing authorization, risk, budget and undo semantics are retained.
- This change does not rewrite old audit rows, protect terminal/client transcripts or encrypt raw undo snapshots. Keep existing local file protections and retention procedures.

This document records what has and has not been validated against real network
devices, so the maturity claim is auditable.

## Current status — split by half

`network-aiops` has two independent halves. They verify separately:

| Half | Status |
|---|---|
| **NetBox source-of-truth** (`netbox_*` tools, pynetbox) | ✅ **Live-verified** — real NetBox 4.6.6, 2026-07-30 (see below) |
| **NAPALM device-side** (facts / health / config / neighbors / RCA) | ⚠️ **mock-only** — still needs real devices/containerlab |

### ✅ NetBox half — live-verified against NetBox 4.6.6 (2026-07-30)

Verified with `netbox-community/netbox-docker` (NetBox 4.6.6) on arm64, seeded
with real data (devices with/without primary IP, interfaces with/without MAC,
>limit devices), driven through the **real governed MCP tools**
(`netbox_list_devices` / `netbox_get_device` / `netbox_device_interfaces`) with
an `audit_log` row confirmed (`status=ok`). Findings:

- **Field mapping is correct** against a real NetBox 4.6 schema: `role` (the
  3.x→4.x `device_role`→`role` rename is handled), `site`, `status`,
  `device_type`, `serial`, and `mac_address` (resolves correctly even though
  NetBox 4.2+ moved MACs to a separate model).
- **`primary_ip` returns JSON `null`** when a device has none — the null-vs-empty
  invariant holds (not a `"none"` string).
- The **truncation envelope** (`returned`/`limit`/`truncated`) is measured
  correctly (limit+1 probe) against real pagination.
- **Auth**: NetBox 4.6 introduced **v2 tokens** displayed as `nbt_<key>.<secret>`.
  Passing that full string as the token works out of the box (NetBox infers the
  version from the `nbt_` prefix). Legacy v1 tokens also work. If you paste only
  the bare secret (dropping the `nbt_<key>.` prefix) NetBox returns
  `403 "Invalid v1 token"` — that is a token-format mistake, not a tool bug.

Not covered by this run: `mac_address` write-back paths and NetBox versions
other than 4.6.

### ⚠️ NAPALM device-side — still mock-only

The device-side test suite mocks the NAPALM driver throughout. This remains the
largest verification gap in the line (with Veeam) — but unlike Veeam it is
**self-testable** without buying hardware:

- **Arista cEOS** or **Juniper vMX/vQFX** container/VM images
- **containerlab** to wire a small multi-vendor lab
- any single real switch/router you own in a lab VRF

## What the mock suite guarantees

Every module imports; the CLI builds; every MCP tool carries the
`@governed_tool` harness marker; config writes record the correct inverse undo
descriptor against a mocked driver; the RCA heuristics
(`interface_health_rca`, `bgp_neighbor_rca`) are unit-tested against synthetic
NAPALM getter output.

It does **not** prove that each vendor driver returns the fields as modelled —
NAPALM getters are normalised, but per-platform gaps are real (some drivers
omit `last_flapped`, counter names differ, BGP structures vary by NOS).

### Credential redaction — what it does and does not promise

`config_backup` and every returned `diff` mask credential VALUES by default
(`network_aiops/ops/redact.py`); `include_secrets=True` returns the verbatim
text, and the CLI's `-o <path>` always writes raw to the operator's file.

**`include_secrets=False` is a REDUCTION of exposure, not a guarantee.** It is
pattern matching over five vendor syntaxes that disagree with each other, so it
will miss things. What is currently covered, and what is known not to be:

Covered by unit tests, against hand-written samples of each syntax — **not yet
against a real device's config**:

| Vendor | Forms matched |
|---|---|
| Cisco IOS/IOS-XE | `enable secret/password`, `username … secret/password`, `snmp-server community`, `crypto isakmp key`, `radius-server`/`tacacs-server key` (typed and untyped), `key-string`, `ntp authentication-key`, BGP `neighbor … password` |
| Cisco NX-OS | `username … password 5`, `snmp-server community … group`, SNMPv3 `auth`/`priv` incl. localised `0x…` digests |
| Cisco IOS-XR | `username … secret`, `password encrypted`, `tacacs-server host … key` |
| Arista EOS | `username … secret sha512`, `enable secret sha512`, `snmp-server community`, `radius-server host … key` |
| Juniper Junos | `encrypted-password`, `snmp community`, `pre-shared-key ascii-text`, `radius-server`/`tacplus-server secret`, `authentication-key`, plus any statement Junos itself tags `## SECRET-DATA` |

**Known gaps — do NOT treat redacted output as cleared for publication:**

- **Multi-line material is invisible to it.** The rules are line-oriented, so an
  embedded PKI key block or `crypto pki certificate chain` body passes through
  whole. This is the largest gap and the one most likely to matter.
- Keywords not in the rule set leak on every vendor except Junos, where
  `## SECRET-DATA` acts as a backstop. Vendors add syntax; this list does not
  update itself.
- Third-party/vendor-specific extensions (wireless controllers, SD-WAN overlays)
  are not modelled at all.
- No live-device corpus has been run through it yet. The false-negative rate on
  a real full config is therefore **unmeasured** — see the checklist below.

## Prerequisites for a live run

A lab device (or containerlab topology) you may reconfigure, reachable over
SSH/NETCONF/eAPI with a least-privilege account. **Never verify config-write
paths against production devices.**

```bash
uv tool install network-aiops
network-aiops init      # encrypted secret store
network-aiops doctor
```

## Checklist

Repeat per driver you care about (`ios`, `nxos`, `iosxr`, `eos`, `junos`).

### 1. Connectivity
- [ ] `network-aiops doctor` → opens a real session to the device.

### 2. Reads return real, well-shaped data
- [ ] Facts / interface listing matches `show interfaces` on the device.
- [ ] `network-aiops diagnose interface-health` → shut an interface
      (admin-up/oper-down or a deliberate error condition) and confirm it is
      flagged with the right counters. Confirm `last_flapped` is populated on
      this driver (some vendors omit it — record if so).
- [ ] `network-aiops diagnose bgp` → drop a BGP session and confirm it is
      flagged not-Established with the correct state/uptime.

### 3. A config write + its undo (the highest-risk path)
- [ ] `config diff <file>` → shows the candidate diff without committing.
- [ ] Commit a trivial, reversible change; confirm the result carries an
      `_undo_id` and an audit row lands in the audit DB.
- [ ] `network-aiops undo apply <id>` → the device returns to the prior config
      (verify with a fresh `config diff` / `show run`).
- [ ] The result's `backup` is a **digest** (`bytes` / `sha256`), NOT the config
      body — grep the result for a known SNMP community and confirm it is absent.
- [ ] The recorded `undo_params` DO contain the byte-exact pre-change config
      (including any banner control characters), i.e. it was not sanitized or
      truncated on the way into `undo.db`.

### 4. Commit-confirm (the lockout guard — needs a real device)
Mock tests prove the plumbing; only a real device proves the timer fires.
- [ ] `config merge <file> --revert-in 60` → result shows
      `commit.mode = "commit-confirm"` and `commit.safetyNet = "commit-confirm"`.
- [ ] Wait out the 60s WITHOUT confirming → the device reverts on its own
      (verify with `config backup` / `show run`). This is the whole point.
- [ ] Repeat, then `network-aiops config confirm` within the window → the change
      is still there after the timer would have expired.
- [ ] **The real test**: stage a change that shuts the management interface with
      `--revert-in 60` from an out-of-band console. The session dies, the device
      restores itself, and the tool becomes reachable again with no undo run.
- [ ] On a driver that does NOT support `revert_in`, confirm the result carries
      `commit.safetyNet = "undo-only"` and the `NO COMMIT-CONFIRM SAFETY NET`
      warning — a silent fallback here would be the dangerous outcome.
- [ ] `confirm_commit` with nothing pending → reports `hadPendingCommit: false`
      rather than erroring.

### 5. Governance records, it does not gate
- [ ] The harness authorizes nothing — there is no read-only, deny-rule, or
      approver gate to test. A `high`-risk op runs and lands an audit row with
      `risk_tier=review`; `NETWORK_AUDIT_APPROVED_BY`, if set, is recorded as an
      optional annotation, never required.

### 6. Credential redaction against a real config
- [ ] `network-aiops config backup -o raw.cfg` then `network-aiops config backup`
      (stdout) on the SAME device; diff the two.
- [ ] Every line that differs is a line that genuinely held a credential — no
      interface, routing or policy line was altered (over-redaction is a defect
      too: it silently changes the config the operator is reading).
- [ ] Grep the redacted text for credential material the rules missed:
      `$1$`, `$5$`, `$6$`, `$9$`, `0x` digests, `BEGIN .* PRIVATE KEY`,
      and the community strings you know the device has. Record what leaked.
- [ ] `redaction.linesRedacted` equals the number of lines that actually changed.
- [ ] Record the platform/version and the false-negative count in this file.
      Until that is done, the honest claim is "reduces exposure", never
      "removes credentials".

### 7. Cleanup
- [ ] Restore the device to its pre-verification config; confirm it is audited.

## Criteria to claim live verification

Every box ticked against at least one real NOS per driver family, with the
platform/version recorded; any field-shape or driver gap fixed (or documented)
and covered by a test; result written up with the date and versions. Until
then this document must continue to say mock-only.

## Governance hardening — local synthetic verification (2026-10-30)

The shared governance tests exercise a durable `pending` row before a write, refusal when the audit DB cannot persist that row, a visible pending row after finalization failure, explicit reconciliation to `unknown`, async/preview parity, result minimization, and metadata-only telemetry with `AIOPS_WORKFLOW_ID`. The tests use a temporary SQLite DB and synthetic tools; they do not claim a new live upstream write was performed. Existing audit rows and rotated archives from earlier releases are not automatically scrubbed. A pending intent from another process is never auto-reconciled. On POSIX the rotation/intent lock spans processes; on Windows it currently protects only threads in this process.


## MCP execution outcome consistency — 2026-12-27

The shared adapter now executes the SDK tool callable once without result
conversion, waits for the original governed value to complete audit/undo,
then uses SDK metadata conversion and projects explicit execution errors or
outcomeUnknown into isError=true. Ordinary business lists or strings are not
classified by searching their content. Legacy list/text failures have internal
carriers; JSON shapes are retained. Unknown list failures add outcomeUnknown
and the existing verify-before-retry note to their error item. Audit keeps
summary-only error/unknown metadata and does not record false failure undo.
This corrects implementation of the existing outcome contract; no authorization
switch, approval gate, audit bypass or automatic retry was introduced.

The new test_mcp_execution_outcomes.py regressions fail against this repository's
pre-fix HEAD. They cover explicit unknown without an error field, null and
nested item-error successes, raw value compatibility and real stdio sessions.
A synthetic mutation checks durable pending intent before its one execution,
final audit status and no undo on failure. Synthetic failures use this tool's
own existing exception classification; no production requests or faults are
involved. Read-only previews have no uncertain-exception handler and skip that
specific case while still testing explicit unknown result projection. These
are local protocol tests, not newly claimed live platform acceptance.

Release validation for 0.15.2: 456 passed in 209.93s (0:03:29). Ruff, Bandit (zero Medium+)
and all five root gates passed. Fresh outside-checkout wheel installation with
site-packages imports and the resolved MCP SDK passed the outcome suite;
additional declared-return-schema regressions passed in source and installed
environments. This is local protocol evidence, not new live platform testing.


## CLI input and current documentation — 2026-12-29

The new `test_cli_secure_inputs.py` contract covers encrypted stdin storage,
hidden-prompt compatibility, legacy argv warnings on stderr, whitespace and
line-ending handling, bounded reads, and failure before password resolution
or storage for invalid inputs. These use synthetic credentials and isolated
stores; they add no live platform acceptance or production fault evidence.
The original credential path failed the new regressions before the correction.

Current installation examples and capability claims were reviewed separately
from historical verification records. Vendored governance source, platform
operations, authorization, risk levels, budgets and undo design are unchanged.
Full release validation and actual channel acceptance are recorded separately.

Release-candidate validation after the 0.15.3 bump: the locked full
suite passed (507 collected cases), Ruff passed, and Bandit reported zero
Medium-or-higher findings. A fresh outside-checkout installation of the built
wheel matched all Python source hashes and passed the MCP outcome tests.
All 35 tool suites and all five handbook gates passed for this batch.
