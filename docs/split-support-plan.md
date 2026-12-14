# Plan — first-class CU+DU SPLIT support (OCUDU and OAI)

Status: **revision 2.** Plan approved; blockers now cleared against the real testbed;
Phase 0 and Phase 1 implemented (see §7, Implementation status). Every current-state
claim is anchored to `file:line` in this repo, or to measured evidence from joule.

**OAI decision: option (A), co-location.** OAI CU-CP / CU-UP / DU all run on joule,
so the single-agent `/proc` model covers every role exactly as it does for OCUDU.
The cross-node federation path is **not built** and is documented as future work
only (§3.5). Rationale and feasibility evidence in §3.5.1.

### Evidence base (measured 2026-09-02, read-only, on joule and in the deployment charts)

Revision 1 marked two things UNVERIFIED. Both are now resolved, and the artefacts
turned up three things worse than what was reported.

| Question | Answer | Source |
|---|---|---|
| OCUDU mono comm/cmdline | `gnb` / `gnb -c /tmp/gnb-config.yml` | 12 run manifests, `node.threads` |
| **OCUDU split binaries** | **DU=`odu`, CU-UP=`ocuup`, CU-CP=`ocucp`** (combined CU=`ocu`) | vendor liveness probes, `ocudu-helm-templates-2604/charts/ocudu-{du,cu-up,cu-cp,cu}/templates/deployment.yaml:153,79,79,124` — `command: ["pgrep","odu"]` etc. |
| OAI mono comm/cmdline | `nr-softmodem` / `/opt/oai-gnb/bin/nr-softmodem -O /tmp/gnb.yaml --telnetsrv …`, **two pids, one container** | 6 run manifests |
| **OAI split binaries** | DU=`nr-softmodem -O /tmp/du.conf`; CU-CP=`nr-softmodem -O /tmp/cucp.conf`; **CU-UP=`nr-cuup` `-O /tmp/cuup.conf`**; combined CU=`nr-softmodem -O /tmp/cu.conf` | `ocloud-helm-templates/oai-{du-fhi-72,cu-cp,cu-up,cu}/templates/deployment.yaml:123,118,116,116` |
| Can OAI roles be co-located on joule? | **Yes, values-only change** — every OAI chart exposes `nodeSelector: {}` and an unset `nodeName:` | `oai-cu-up/values.yaml:127-129`, `oai-du-fhi-72/values.yaml:123-125`, `oai-cu-cp/values.yaml:129-131`, `oai-cu/values.yaml:129-131` |

**Three findings from the archived runs that are worse than reported:**

1. **The split campaign did not follow the monolithic gNB — it followed the O1
   sidecar.** All 52 split runs (`20260827*A-ocudu-no-gnb*`) recorded exactly one
   process in `manifest.node.threads`: `comm='gnb-adapter'`, `cmdline='./gnb-adapter'`.
   Never `odu`, never `ocuup`. Mechanism: none of `odu`/`ocuup`/`ocucp` contains the
   substring `gnb`, so `exact` was empty at `threads.py:50` and the substring branch
   matched the only process that did contain it — the O1 adapter. 12 of the 52 runs
   recorded no process at all. **Per-thread attribution for the entire split campaign
   is of the wrong process**, which is a stronger statement than "the collector
   followed the monolithic pid".
2. **One run silently produced no data at all**:
   `20260827T121558Z-A-ocudu-no-gnb-391639` contains `manifest.json`, `health.json`
   and `gnb-config.yml` — **no CSVs and no `summary.json`**. It was counted as a run.
3. **The sample-count asymmetry is real and large.** Same nominal 30 s window:
   **OCUDU = 6 samples (87 runs, 3 more at 5), OAI = 29 samples (30 runs)**, one run
   at 3. This is Finding #10 (perf/uncore serialising inside the sample loop)
   measured: every OCUDU mean in `finding.md` averages ~6 samples, every OAI mean ~29.

Campaign totals scanned: 122 run directories, of which 52 carry the collapsed
`A-ocudu-no-gnb` label — the ladder that had to be recovered from filename ordinals.

---

## 0. Findings ranked by impact on measurement validity

Rank = how badly the item can distort or invalidate an energy comparison, not how
hard it is to fix. **[U]** = listed by you; **[N]** = found independently.

| # | Finding | Where | Impact |
|---|---|---|---|
| 1 | **Split runs have no per-role attribution at all.** One flat comm list, one pid set, no role identity in any output row | `agent/config.py:22`, `agent/collectors/threads.py:27,38-50`, `agent/sinks/filesink.py:20` | **Critical** — F14 (pkg0 rise = CU-UP) is currently an *inference from placement*, not a measurement. Nothing in the dataset ties socket-0 watts to the CU-UP process |
| 2 | **`find_pids()`: `exact or loose`, and the loose rule matches the wrong direction.** A single exact match discards every substring match; with no exact match, `t in c` matches any process whose comm *contains* the token | `threads.py:48,50` | **Critical, and it already fired.** All 52 split runs followed `gnb-adapter` (the O1 sidecar) instead of `odu`/`ocuup`. The loose rule also fails at the truncation case it was written for: a 16-char configured name truncates to 15 in `comm`, so `t in c` is false anyway |
| 3 | **Labels are not unique per rung; condition A ignores `$3`** | `scripts/capture.sh:58-63` | **Critical** — this is the mislabelling. `A cu`, `A cudu`, `A cuduue` all emit `A-ocudu-no-gnb` (corroborated by the decode table at `finding.md:645-651`) |
| 4 | **Run selection by newest-label glob, not by the run id the agent printed** | `capture.sh:111,113` (stdout discarded; `ls -dt *"$LABEL"*` picks newest) | **Critical** — with non-unique labels, one physical run can be reported under two rungs. This is the mechanism behind "same run id emitted twice" |
| 5 | **No completeness check anywhere; a zero-sample run exits 0** | `agent/main.py:275-285` (always `return 0`), `agent/sinks/filesink.py:57-59` (empty rows → file never created), `capture.sh:123-130` (prints `n/a`, drops it from the mean), `scripts/analyze.sh:22` (`[ -f power.csv ] \|\| continue`) | **Critical — confirmed in the artefacts.** `20260827T121558Z-A-ocudu-no-gnb-391639` has a manifest but no CSVs and no `summary.json`; one further run captured only 3 samples. Replication silently degrades from n=3 and the report still prints a mean |
| 6 | **`pkg0` is hard-coded as a control, in three places** | `capture.sh:138`, `analyze.sh:64-65`, `analysis/load.py:54` (`ab_delta(..., socket=1)`) | **High** — in split, socket 0 is a measurement target. The default analysis path answers only for the DU socket |
| 7 | **[N] No agent self-placement control or accounting** | no `sched_setaffinity`/`taskset` anywhere; `capture.sh:111` runs the agent unpinned | **High in split** — the sampler's own CPU cost lands on whichever socket the scheduler picks. Under mono it cancelled in the A-baseline on socket 0; now socket 0 is the signal |
| 8 | **[N] OAI archives the *wrong* config, and claims success** | `capture.sh:52-54` sets no `GNB_CONFIG_PATH` → default `/mnt/gnb-runtime/gnb-config.yml` (`config.py:27-28`, the OCUDU path) is copied and `gnb_config_archived: true` is written (`main.py:203,220`) | **High** — the manifest asserts provenance it does not have. Note the path typo in `finding.md:748` ("next steps" item 6) is already fixed: `config.py:28` uses the hyphen |
| 9 | **[N] OAI has no delivered-frequency evidence** | `capture.sh:54` disables *both* perf and uncore; `uncore.py:174-178` is the only aperf/mperf source | **High for cross-stack claims** — an OAI-vs-OCUDU watt comparison cannot rule out a frequency difference. C-state and membw go with it |
| 10 | **[N] `perf`/`uncore` serialise inside the sample loop — MEASURED at 5×** | `sampler.py:74-85`, each `measure()` blocks a full `sleep window` (`perf.py:64`; `uncore.py` runs *three* separate `perf stat` calls at `169-201`) | **High, quantified.** Across the 2026-08-27 campaign, the same 30 s window yields **6 samples on OCUDU (n=87) and 29 on OAI (n=30)**. Every published OCUDU mean averages ~6 samples, every OAI mean ~29 — and the perf/uncore values are written alongside a RAPL window they were **not** measured during |
| 11 | **[N] InfluxDB silently overwrites samples** | `agent/util.py:63-68` emits 1-second-resolution `t_utc`; `influxDB/influx.py:60-68` converts it to the point timestamp | **High for the Influx/Grafana path, none for CSV** — same measurement+tags+second = last write wins. At 1 Hz this can drop most of a run |
| 12 | **[U] No throughput field anywhere** | grep: no `throughput`/`mbps`/`bits_per_second` in any schema; `filesink.py:13-35` | **High for the thesis** — Mbit/s-per-W (`finding.md:606-614,710-717`) is computed by hand outside the tool and cannot be reproduced from the run directory |
| 13 | **[N] No enforced replication or outlier gate** | `capture.sh:24` (`RUNS=3`), `analyze.sh:47-50` prints spread but never fails | **Medium-High** — the D-100M 1.74 W outlier (`finding.md:104`) is exactly this class |
| 14 | **[N] Placement reproducibility is documented but never asserted** | `threads.py:10-14` (grouped `--lcores` → non-reproducible pinning), `threads.py:136` computes `migrated` but nothing aggregates it; manifest has no placement fingerprint | **Medium-High** — two deployments differing only in pinning are indistinguishable in the manifest, which is the failure `core/run.py:1-13` was written to prevent |
| 15 | **[U] `analyze.sh` reads only `package-0/1`, drops DRAM and would drop split labels** | `analyze.sh:23` (`case *A-*\|*B-*\|*C-*\|*D-*`), `analyze.sh:25-26`, `analyze.sh:29` | **Medium** — raw CSVs keep everything (`rapl.py:63-68` keys by sysfs dir, so both DRAM domains survive); this is a reporting-layer loss. But the `*A-*` filter would silently exclude every new `s0..s3` run |
| 16 | **[N] Provenance gaps in the manifest** | `topology.py:100-121`: no RAPL power caps (`constraint_*_power_limit_uw`), no `no_turbo`, no uncore freq limits; `topology.py:36` reads idle states from **cpu0 only** — per-core `disable` can differ | **Medium** — a changed power cap or a per-core C-state disable moves watts and leaves no trace |
| 17 | **[N] Health is snapshotted once at run start and never gates** | `main.py:226-232`, documented at `health.py:3-5` | **Medium** — PTP loss mid-run is invisible; a desynced run is still reported |
| 18 | **[N] Classifier is single-process by construction** | `tools/run_campaign.sh:55-62,112-148`; the test doubles it as a boolean at `tools/test_classify.sh:14,19,23` | **Medium** — `--watch` mode cannot label any split state; it would call CU-only "B-gnb-idle" |
| 19 | **[N] `threads` never reaches InfluxDB** | `influx.py:118-182` ships power/cores/perf/freq/cstate/membw/thermal — no threads | **Medium** — per-role data would exist in CSV but never in the dashboard the r-App queries |
| 20 | **[N] `threads.py` rescans all of `/proc` twice per sample and caches unboundedly** | `threads.py:85` calls `find_pids()` inside `snapshot()`, which `sampler.py:51,58` calls twice per window; `_comm_cache` (`threads.py:29,104-111`) never evicts | **Low now, Medium after roles** — adding `cmdline`/`cgroup` matchers to a full `/proc` walk twice per second is exactly the overhead growth `filesink.py:5-8` warns about |
| 21 | **[N] `show_threads.sh` passes a bogus argument** | `toolview/show_threads.sh:4` — `"$@"s` appends a literal `s`, which `show.py:49` then uses as the run-id substring filter | **Low** — wrong or no run selected, silently |

---

## Task 1 — how the target process is resolved today

### 1.1 The single chain

```
GNB_COMM env  →  Config.gnb_comms          agent/config.py:22-24
              →  ThreadCollector(comms)    agent/main.py:48-49
              →  find_pids()               agent/collectors/threads.py:38-50
```

`config.py:22-24` splits `GNB_COMM` on commas, so it is *already* a list — but a
list of **alternatives for one thing**, not a set of distinct roles. Default is
`"gnb,nr-softmodem"`, i.e. "whichever of the two stacks is running". Nothing
downstream can tell which comm a given pid matched.

`ThreadCollector` is the **only** consumer of `gnb_comms` in the whole agent
(`main.py:48-49`). No other collector knows the workload exists.

### 1.2 Where "one process" is baked in

**`threads.py:38-50` — `find_pids()`**

```python
return exact or loose            # threads.py:50
```

This is the hardest single-process assumption in the codebase. It is a *global*
precedence rule, not per-role. In OCUDU split, if the DU's comm is exactly `gnb`
and the CU-UP's is anything else that merely *contains* a configured token, the
CU-UP lands in `loose` and is discarded because `exact` is non-empty. No warning:
`available()` (`threads.py:31-32`) is true as soon as **one** pid matches, and
`unavailable_reason()` (`threads.py:34-36`) is never even reached.

**`threads.py:74-82, 84-118, 120-141` — no role identity in any output**

`static()` keys by `str(pid)`; `snapshot()` keys by `(pid, tid)`; `delta()` emits
rows carrying `pid`, `tid`, `comm`, `cpu_pct`, `last_cpu`, `migrated`, `allowed`
(`threads.py:130-139`). There is no `role`, and — critically for Task 4 — **no
`socket`**, even though `last_cpu` is right there at `threads.py:135`.

**`filesink.py:20-21`** — the `threads` CSV schema has 10 columns and no role/socket.
`DictWriter(extrasaction="ignore")` (`filesink.py:50`) means any extra key an
enriched collector emits is **silently dropped** at write time.

**`main.py:141-144`** — the sample handler flattens `threads` rows with no grouping.
`main.py:205-206` archives `static()` under `manifest["node"]["threads"]` as a flat
pid→dict map.

**Classifier — `tools/run_campaign.sh`**

* `run_campaign.sh:55-62` `gnb_process_up()` — three `pgrep` patterns over one
  `$GNB_COMM`, returns a **boolean**.
* `run_campaign.sh:112-148` `classify()` — `proc` is 0 or 1. Every branch is
  "gNB up" or "gNB down". A CU-only state is indistinguishable from a full gNB.
* `run_campaign.sh:38-53` — one pod via one `GNB_LABEL` selector; a split
  deployment has two.
* `run_campaign.sh:81-99` `read_nof_ues()` — scrapes `nof_ues=` from the **DU's**
  stdout. In split, if the DU pod's log path differs from the monolithic one, this
  silently falls through to `""` → `B-gnb-idle` regardless of UE state
  (`run_campaign.sh:142`).
* `tools/test_classify.sh:14,19,23` encodes the boolean assumption in the tests.

**`scripts/capture.sh`**

* `capture.sh:45-55` — one `PROC` and one `OTHER_PROC` per stack.
* `capture.sh:69-70` — `pgrep -x "$PROC" | head -1`: **`head -1` throws away the
  second pid.** In OCUDU split with both binaries named `gnb`, this sees one
  process and calls the deployment complete.
* `capture.sh:76-82` — the state check is literally "is there one gnb process".
* `capture.sh:58-63` — labels. **Condition A never reads `$3`**, so `A`, `A cu`,
  `A cudu`, `A cuduue`, `A iperf500M` all produce the identical label
  `A-ocudu-no-gnb`. That is the mislabelling, and the recovery-by-ordinal it forced
  is recorded at `finding.md:641-651`.
* `capture.sh:72-74` — the "other stack" guard. For OCUDU split this is harmless
  (`nr-softmodem` is genuinely absent), but it is a *stack* check, not a *role* check.

**RESOLVED (was UNVERIFIED).** The split binaries are `odu`, `ocuup`, `ocucp` —
none of which is `gnb`. That answers the open question from revision 1: `capture.sh:77`
(`condition A requires NO gNB`) did **not** abort the `A cudu` runs because
`pgrep -x gnb` genuinely found nothing. The state check passed while a full CU+DU
deployment was running and drawing 87 W on pkg1. The monolithic guard is not merely
insufficient for split — **it certifies the wrong state as correct.**

The same fact explains the thread data: with `exact` empty, `threads.py:48` matched
`gnb-adapter` by substring, and that sidecar is what all 52 runs recorded.

### 1.3 What breaks, concretely

| Split reality | What today's code does |
|---|---|
| CU-UP and DU are separate pids | `capture.sh:69` keeps one (`head -1`); `threads.py:50` may keep one; both silently |
| Two processes share the comm `gnb` | Both land in `exact`, so threads.csv *does* contain both — but rows are indistinguishable except by pid, and pid→role is nowhere recorded |
| CU-UP on socket 0, DU on socket 1 | No socket column on thread rows; no per-role aggregate; the socket-0 energy rise cannot be attributed to a process |
| The busy-poll question (README:11-19) | Needs per-role occupancy. With no role split, the DU's DPDK lcores and the CU-UP's threads are one undifferentiated list |
| DU restarts mid-ladder | `find_pids()` re-resolves every sample (`threads.py:85`) and just follows the new pid. No churn record, no run invalidation |
| OAI split, roles on other pods/nodes | The agent reads only its own `/proc` (`threads.py:2-5` — hostPID). A remote CU is simply absent, and "absent" is currently indistinguishable from "misconfigured matcher" |

---

## Task 2 — the multi-process ROLE model

### 2.1 Role spec (new env var, additive)

All matcher strings below are **measured**, not guessed (see the evidence table above).

```sh
# OCUDU split — disambiguated by comm alone; no cmdline matcher needed
GNB_ROLES="du:comm=odu;cu-up:comm=ocuup;cu-cp:comm=ocucp,required=0"

# OCUDU monolithic (unchanged behaviour; this is what GNB_COMM=gnb synthesises)
GNB_ROLES="gnb:comm=gnb"

# OAI split — DU and CU-CP share comm=nr-softmodem, so cmdline IS the discriminator
GNB_ROLES="du:comm=nr-softmodem,cmdline~/tmp/du.conf;\
           cu-up:comm=nr-cuup,cmdline~/tmp/cuup.conf;\
           cu-cp:comm=nr-softmodem,cmdline~/tmp/cucp.conf,required=0"

# OAI split with a combined CU (nr-softmodem -O /tmp/cu.conf)
GNB_ROLES="du:comm=nr-softmodem,cmdline~/tmp/du.conf;\
           cu:comm=nr-softmodem,cmdline~/tmp/cu.conf"
```

Two things the measurements forced into the design:

* **OCUDU needs no `cmdline~` at all** — `odu`/`ocuup`/`ocucp` are distinct comms.
  **OAI cannot work without it** — `du.conf` vs `cucp.conf` vs `cu.conf` on an
  identical `comm=nr-softmodem` is the only difference. Both matcher kinds are
  therefore mandatory, and `cgroup~` stays available as the fallback the plan
  promised (needed if a role ever presents two identical cmdlines).
* **A role is a SET of pids, not one pid.** Measured: OAI monolithic runs two
  `nr-softmodem` pids in one container. `expect` therefore defaults to "≥1", and
  every aggregate sums over the role's pid set.

* Roles are `;`-separated; matchers within a role are `,`-separated and **ANDed**.
* Matchers: `comm=` (exact — note the kernel's 15-char truncation, already handled
  at `threads.py:39-40`), `comm~` (substring), `cmdline~` (substring — **this is
  the one that disambiguates two `gnb` processes**), `cgroup~` (container/pod id,
  reusing `container_of()` at `threads.py:52-72`), `pid=`, `pidfile=`.
* Attributes: `required=0|1`, `expect=N` (expected process count, default 1),
  `location=local|remote` (see OAI, §3.5), `kind=process|bridge`.
* Matching is **per role**; the `exact or loose` precedence at `threads.py:50`
  becomes per-role and is only applied within that role's candidate set. Finding #2 fixed.

**Monolithic is the degenerate case.** If `GNB_ROLES` is unset, `Config` synthesises
exactly one role from the existing `GNB_COMM`:

```python
# agent/config.py, after line 24
self.roles = parse_roles(os.environ.get("GNB_ROLES")) or \
             [RoleSpec(name="gnb", comm_exact=self.gnb_comms, required=False)]
```

`self.gnb_comms` stays for compatibility. A mono run then emits `role="gnb"` on
every thread row — one new column, same numbers.

### 2.2 New module `agent/roles.py`

Pure stdlib, no subprocess, house style per `agent/util.py:1`.

```python
class RoleSpec:      name, matchers, required, expect, location, kind
def parse_roles(spec_str) -> [RoleSpec]
class RoleResolver:
    def resolve(self)  -> {role: [pid]}       # one /proc walk, all roles
    def status(self)   -> {role: {"pids":[], "found":n, "expect":n,
                                  "ok":bool, "why":str}}
    def complete(self) -> bool                # all required roles satisfied
```

`resolve()` does **one** `/proc` walk for all roles (today each `find_pids()` call
is its own walk, `threads.py:42`), caches per-pid `comm`/`cmdline`/`cgroup` keyed by
`(pid, starttime)` so a recycled pid cannot alias, and refreshes on a slow cadence
(default every 10th sample) rather than twice per second — Finding #20.

`starttime` is `/proc/<pid>/stat` field 22 → `parse_stat()` gives `fields[19]`
(`util.py:82-98`); this also yields **pid-churn detection** for free: a changed
starttime for a role means the NF restarted mid-run.

### 2.3 Changes to `agent/collectors/threads.py`

| Line today | Change |
|---|---|
| `27-29` `__init__(self, comms=...)` | `__init__(self, roles, cpu_socket=None, comms=None)`; keep `comms=` accepted and converted to a one-role spec so no caller breaks |
| `31-36` `available()`/`unavailable_reason()` | available iff **at least one** role resolves; reason enumerates every role with found/expected counts. Never "quietly true because one pid matched" |
| `38-50` `find_pids()` | replaced by `RoleResolver.resolve()`; delete the global `exact or loose` |
| `74-82` `static()` | keyed by role: `{role: {pid: {comm, cmdline, container, starttime, cgroup}}}` |
| `84-118` `snapshot()` | key becomes `(role, pid, tid)`; also records per-thread `last_cpu` as today |
| `120-141` `delta()` | rows gain `role` and `socket` (from `cpu_socket[last_cpu]`); **plus** a second output key `by_role` |

New `delta()` return shape:

```python
{"threads": [...],                      # as today + role + socket
 "by_role": [{"role": "cu-up", "pids": [4711], "n_threads": 22,
              "cpu_pct": 137.4,                       # sum over threads
              "per_socket": {0: 131.2, 1: 6.2},
              "restarted": False}],
 "clk_tck": CLK_TCK}
```

The `cpu_socket` map is built once from `topology.py:23-30`'s logic — `main.py:41-44`
already computes `static` from `TopologyCollector` before constructing collectors, so
the map is free at `main.py:48-49`.

### 2.4 Sink and manifest

**`agent/sinks/filesink.py:13-35`**

```python
"threads": [... existing 10 ..., "role", "socket"],
"roles":   ["t_utc","t_offset_s","elapsed_s","role","n_procs","n_threads",
            "cpu_pct","cpu_pct_sock0","cpu_pct_sock1","restarted"],
```

Because of `extrasaction="ignore"` (`filesink.py:50`), the schema **must** be
extended in the same commit as the collector or the new fields vanish silently.

**`agent/main.py:141-144`** — write the `by_role` rows to the new `roles` table.

**Manifest** (`core/run.py:53-66`, populated from `main.py:214-222`) gains a
top-level `roles` block:

```json
"roles": {
  "spec": "du:comm=gnb,cmdline~du.yml;cu-up:comm=gnb,cmdline~cu_up.yml",
  "deployment": "split",
  "expected": ["du", "cu-up"],
  "resolved": {
    "du":    {"pids":[4096], "comms":["gnb"], "cmdlines":["gnb -c /etc/du.yml"],
              "containers":["a1b2..."], "sockets_seen":[1],
              "allowed_cpus":"3,5,7,...", "starttimes":[8123456]},
    "cu-up": {"pids":[4711], "comms":["gnb"], "cmdlines":["gnb -c /etc/cu_up.yml"],
              "containers":["c3d4..."], "sockets_seen":[0],
              "allowed_cpus":"0-2,4,6", "starttimes":[8123001]}
  },
  "missing": [],
  "missing_by_design": [],        // location=remote roles, see OAI §3.5
  "complete": true,
  "churn": []                     // roles whose starttime changed mid-run
}
```

`complete: false` is what makes partial coverage **loud** instead of silent — it
feeds the completeness gate in Task 5b.

Also add, at the same level, `"run_group"` (see §3.5) and `"load"` (Task 5c).

### 2.5 Why mono cannot regress

* Only caller of `ThreadCollector` is `main.py:49`.
* `GNB_ROLES` unset → one role named `gnb` matching the existing `GNB_COMM` list.
* Thread rows are identical plus two columns; `pandas.read_csv` in
  `analysis/load.py:29-32` tolerates extra columns.
* No label, condition, or state-check change on the A/B/C/D path.

---

## Task 3 — split-aware conditions in `capture.sh`

### 3.1 Rungs, role sets, labels

Mono `A|B|C|D` is **unchanged, byte for byte**, so past ladders stay comparable.
Split rungs are additive:

**Both stacks run the identical rung set.** `<stack>` ∈ {`ocudu`, `oai`}; the only
difference between them is the role spec (§2.1) and the PMU flags (§3.5.2).

| Arg | Required roles present | Roles that must be ABSENT | Label | Extra gate |
|---|---|---|---|---|
| `s0` | — | du, cu-up, cu-cp | `s0-<stack>-split-no-gnb` | — |
| `s1` | cu-up (+cu-cp if declared) | du | `s1-<stack>-split-cu-only` | — |
| `s2` | cu-up, du | — | `s2-<stack>-split-cudu-noUE` | **`nof_ues == 0`** |
| `s3` | cu-up, du | — | `s3-<stack>-split-cudu-ue-noTraffic` | **`nof_ues > 0`** |
| `D <rate>` split | cu-up, du | — | `D-<stack>-split-iperf-<rate>` | `nof_ues > 0` + iperf confirm |

Rates for `D`: **100M…1000M**, same ladder as the monolithic sweep, for both stacks.

**s2/s3 are MEASURED, not just asserted (required change).** The UE-attachment gate
reuses the metrics scraping that already exists at `run_campaign.sh:81-99`
(`read_nof_ues()`, including its 120-second staleness guard at `:87` — a stale log
from an old restart must never drive the gate). Promoted into a shared
`scripts/lib_state.sh` so `capture.sh` and `run_campaign.sh` use one implementation:

* `s2` requires `nof_ues == 0`; `s3` and `D` require `nof_ues > 0`. A mismatch aborts.
* If the metrics source is unreachable, `nof_ues` is unknown: **abort by default**,
  and only fall back to the operator prompt under an explicit `ALLOW_UNMEASURED_UE=1`.
  The manifest records which path was used — `ue_source: "metrics"|"operator"` and
  `nof_ues: <int|null>` — so a hand-asserted rung is never mistaken for a measured one.
* This is what makes it structurally impossible for s2 and s3 to collapse into one
  capture again: they now differ by a *checked* condition, not only by a label.

For OAI the same gate needs an OAI-shaped source: the DU's log line differs from
srsRAN's `nof_ues=`. `read_nof_ues()` becomes source-pluggable via `UE_COUNT_CMD`
(a shell snippet printing an integer), defaulting to today's `nof_ues=` scrape for
OCUDU. RAN-agnosticism is preserved the same way `GNB_COMM` preserves it: one
declared, stack-specific input, no RAN library or source dependency.

Keeping the `D-` prefix for split traffic preserves the `analyze.sh:23` filter and
`influx.py:106` bucketing while `-split-` makes collision with mono D impossible.

### 3.2 State check driven by the SAME role spec as the agent

New agent subcommand (single source of truth — the shell must not re-implement
matching):

```
python3 -m agent.main roles --json     # {"resolved":{...},"missing":[...],"complete":bool}
                                       # exit 0 if all required roles found, 1 otherwise
```

Added at `main.py:302-318` alongside `serve`/`once`/`health`, using `RoleResolver`.

`capture.sh` then replaces the monolithic block at `capture.sh:69-82` with:

```bash
ROLES_JSON=$(env "${ENV_EXTRA[@]}" python3 -m agent.main roles --json)
have(){ python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d["resolved"].get(sys.argv[1],{}).get("pids") else 1)' "$1" <<<"$ROLES_JSON"; }

case "$COND" in
  s0) have du && die "s0 requires no DU"; have cu-up && die "s0 requires no CU" ;;
  s1) have cu-up || die "s1 requires the CU-UP running"; have du && die "s1 requires the DU stopped" ;;
  s2|s3) have cu-up || die "s2/s3 require the CU-UP"; have du || die "s2/s3 require the DU" ;;
esac
```

Two further guards, both aimed at the failures in Task 5:

1. **Pid stability** — capture the resolved pid set before run 1 and re-check after
   run 3. Any change → the NF restarted mid-ladder → mark the rung invalid rather
   than averaging across a restart.
2. **Same-node role check** replaces the "other stack" guard at `capture.sh:72-74`:
   abort if any process from the *other stack's* role set is on this node.

### 3.3 Kill the filename-ordinal workaround at the root

The label is a human convenience. The machine-readable truth goes in the manifest.
Add `--meta '<json>'` to `agent.once` (`main.py:309-312`); it flows to
`Run.meta` (`core/run.py:26,33`) and is written verbatim to `manifest["meta"]`
(`core/run.py:59`) — the mechanism already exists, it is just under-used
(`main.py:277` passes only `{"mode": "once"}`).

`capture.sh` emits, per run:

```json
{"mode":"once","stack":"ocudu","deployment":"split","rung":"s2",
 "condition_desc":"CU+DU up, no UE","offered_rate":null,"direction":null,
 "replicate":2,"of":3,"expected_roles":["du","cu-up"],
 "operator_confirmed":["no UE attached"],"run_group":"20260902T1900Z-ocudu-split-ladder"}
```

With `rung` and `replicate` in the manifest, ordering never has to be recovered from
filenames again, and `analyze.sh` can group on `meta.rung` instead of the string
surgery at `analyze.sh:29`.

### 3.4 Run identification — no more glob

Replace `capture.sh:110-114`:

```bash
out=$(env "${ENV_EXTRA[@]}" python3 -m agent.once --label "$LABEL" \
        --meta "$META" --window "$WINDOW" 2>/tmp/cap.err) || die "capture failed on run $i"
rid=$(python3 -c 'import json,sys;print(json.load(sys.stdin)["run_id"])' <<<"$out")
```

`cmd_once` already prints the summary JSON to stdout (`main.py:281`) — today
`capture.sh:111` throws it away with `>/dev/null 2>&1`. Then:

* `case " ${SEEN[*]} " in *" $rid "*) die "duplicate run id $rid";; esac` — Finding #4.
* Delete the dead `before=` at `capture.sh:110` (computed, never used).

### 3.5 OCUDU vs OAI split — one model, co-located

**Decision: (A) co-locate OAI CU+DU on joule.** Both stacks are then same-node,
multi-pid deployments, covered by one agent reading one `/proc`. The remote-role /
`missing_by_design` path from revision 1 is **deleted** — OAI split is never shipped
as DU-node-only, and no run in which a declared role is absent is reported complete.

#### 3.5.1 Why (A) is feasible, and what it costs

* **It is a values-file change, not chart surgery.** Every OAI chart already exposes
  `nodeSelector: {}` and an unset `nodeName:` (`oai-cu-up/values.yaml:127-129`,
  `oai-du-fhi-72/values.yaml:123-125`, `oai-cu-cp/values.yaml:129-131`). Setting
  `nodeName: joule` (or a `nodeSelector` on joule's label) co-locates all three.
* **Only the DU is hardware-bound.** `oai-du-fhi-72` needs joule's fronthaul VF and
  isolated cores; CU-CP and CU-UP are ordinary pods with no fronthaul, no SR-IOV and
  no hugepage dependency in their charts. Nothing pins them off-node today — they
  landed on worker-0/worker-1 by default scheduling, not by requirement. (Verified
  2026-09-02: the OAI CU deployments currently in the cluster all sit on
  worker-0/worker-1, most in `CrashLoopBackOff`, none on joule.)
* **It keeps the comparison honest.** The OCUDU split measured in `finding.md` Part V
  is same-node (CU-UP + DU + `ocudu-f1-br` all on joule). An OAI split spread across
  nodes would differ from it in *two* variables — stack and topology — and F14-style
  per-socket attribution would not be comparable. Co-location holds topology fixed
  so the only variable is the stack, which is the point of `finding.md:617-634`.
* **Cost to acknowledge:** co-locating adds the CU's load to joule, so the OAI split
  ladder is *not* directly comparable to the OAI **monolithic** ladder measured
  earlier unless the same node hosted everything then too (it did — OAI mono was
  one process on joule). The s0 rung re-establishes the floor per session, which is
  why `finding.md:747` item 4 asks for a per-session A anyway.
* **Prerequisite, not a blocker:** joule must have room for two more pods'
  housekeeping threads on socket 0. Socket 0 is not isolated
  (`topology.py:102` reports `isolated` = the odd cores on socket 1), so this is a
  scheduling question, not a capacity one — but it must be checked at s1 time, and
  §4 now measures it rather than assuming it.

#### 3.5.2 What still differs between the stacks

| | OCUDU split | OAI split |
|---|---|---|
| Role matching | `comm` alone (`odu`/`ocuup`/`ocucp`) | `comm` **+ `cmdline~`** (`du.conf`/`cucp.conf`), because DU and CU-CP are both `nr-softmodem` |
| CU-UP binary | `ocuup` | `nr-cuup` (a genuinely different binary) |
| Pids per role | 1 observed | **≥1** — OAI monolithic already runs two `nr-softmodem` pids in one container |
| User-plane hop | F1-U over `ocudu-f1-br` kernel bridge | F1-U between pods; bridge/CNI path to be recorded at s2 time, not assumed |
| PMU | perf + uncore on | perf off (OAI monopolises the PMU, F7). **Change:** split `ENABLE_UNCORE` into `ENABLE_UNCORE_FREQ` / `ENABLE_UNCORE_MEMBW` so aperf/mperf (`uncore.py:174-178`) survives — otherwise the OAI split ladder has no throttle-proofing (Finding #9) |
| Config provenance | `GNB_CONFIG_PATH=/mnt/gnb-runtime/gnb-config.yml` | **must be set explicitly** — today it inherits the OCUDU default and archives the wrong file while asserting success (Finding #8). Split needs one path *per role*: `ROLE_CONFIG_PATHS="du=/tmp/du.conf,cu-up=/tmp/cuup.conf"` |

**The F1 bridge is not a process.** `ocudu-f1-br` (still present on joule, `DOWN`,
verified 2026-09-02) is kernel forwarding: its cost appears as `softirq`/`irq` in
`procstat.py:64-70`, already written per core by `main.py:122-123`. Declare it
`kind=bridge` and attribute it as **socket-0 softirq on non-isolated cores** — never
as a pid set. Unchanged from revision 1, as instructed.

#### 3.5.3 Cross-node federation — future work only, NOT built

If a future experiment genuinely requires split-across-nodes, option (B) is: per-node
agents; a shared `run_group` id; `t0_epoch` (`core/run.py:57-58`) corrected by the PTP
offset already collected in `health.py`; and a report that **sums both nodes' RAPL into
one `node_total`**. The schema carries `run_group` from Phase 1 so the data is ready,
but no federation code is written and no OAI ladder depends on it. A role that is
declared and not found is `missing` — never `missing_by_design`.

---

## Task 4 — pkg0 as a measurement, not a control

### 4.1 Where socket accounting lives today

| Layer | Location | State |
|---|---|---|
| RAPL domain → socket | `rapl.py:70-76` `_socket_of()`; emitted per row at `rapl.py:113-120` | **Correct and already per-socket.** Both DRAM domains survive (`rapl.py:5-8`, test at `tests/test_correctness.py:86-97`) |
| cpu → socket | `topology.py:23-30` `_sockets()`; archived in `manifest["node"]["topology"]` | Present, **unused at runtime** |
| memory bw → socket | `uncore.py:186-201` via `perf --per-node` | Correct |
| thread → socket | — | **Missing.** `last_cpu` exists (`threads.py:135`), the map exists, the join does not |
| Reporting | `capture.sh:120-138`, `analyze.sh:25-26,64-65`, `analysis/load.py:40-58` | pkg0 hard-coded as a control |

So the raw data is *nearly* sufficient: per-socket watts are recorded every sample.
What is missing is the **role→socket→watts join**, which needs the thread-side socket
column from Task 2.

### 4.2 Changes

1. **`threads.py:120-141`** — add `socket` per thread row and `per_socket` per role
   (§2.3). This is the enabling change; everything else is reporting.
2. **`analysis/load.py:54`** — `ab_delta(run_a, run_b, socket=1)` currently answers
   only for the DU socket. Change the default to `socket=None` → return per-socket
   *and* total deltas:
   `{"per_socket": {0: {...}, 1: {...}}, "total": {...}}`. Old callers passing
   `socket=1` keep today's behaviour.
3. **`analysis/load.py`** — new `socket_attribution(run)`: join `roles.csv`
   (`cpu_pct_sock{0,1}`) against `power.csv` per-socket watts, plus the manifest's
   `roles.resolved[*].sockets_seen`, and return per-socket watts alongside which
   roles ran there and their occupancy share. This is what turns F14 from an
   inference into a measurement.
4. **`analyze.sh`** — read `manifest.json:meta.deployment`; when `split`, print
   pkg0 and pkg1 as **two equal columns with Δ-vs-s0** and replace the assertion at
   `analyze.sh:64-65` with:
   * mono: "pkg0 (control) should stay flat — flag if range > 1 W"
   * split: "pkg0 is a measurement; roles on socket 0: cu-up, f1(softirq)"
5. **`capture.sh:138`** — same conditional; the unconditional
   `pkg0 (control) should be ~64 W in every condition` is actively misleading for
   split (the split ladder shows pkg0 rising to 71.26 W, `finding.md:690-694`).
7. **Both stacks, one accounting.** Because OAI is co-located (§3.5), the per-role +
   per-socket accounting is *identical* for OCUDU and OAI — same `roles.csv`, same
   `socket_attribution()`, same two-socket ladder table. The OAI split report must
   answer the same question F14 asked of OCUDU: **does the OAI CU-UP's user-plane
   cost land on socket 0, and does it scale with load?** That is a measurement now,
   not an assumption, and it is only answerable because `roles.resolved["cu-up"]`
   records `sockets_seen` from real thread placement. Two outcomes are both
   publishable: if OAI's CU-UP lands on socket 1 alongside the DU, the F14 socket
   relocation is an OCUDU-deployment artefact rather than a property of splitting.
8. **Guard against the assumption itself.** `socket_attribution()` must report
   per-socket **unattributed** watts — socket power minus the power explainable by
   resolved roles' occupancy. A large unattributed socket-0 rise means something
   *other* than the CU is on that socket (the agent itself, Finding #7; other pods;
   the bridge softirq) and the F14-style claim must not be made from that run.
6. **DRAM** — add per-socket `dram` columns to both `capture.sh:123-124` and
   `analyze.sh:25-26` (`$5=="dram" && $6==0/1`). Under split the user-plane copies
   through the kernel bridge are a DRAM-traffic story and it is currently discarded.

---

## Task 5 — the four gaps you listed

### 5a. Duplicate / re-emitted capture (s2 vs s3 same run id)

**Severity: Critical (#4).** Note first: `new_run_id()` (`core/run.py:84-87`) is
timestamp + 6 hex chars of uuid4 — the *agent* cannot emit the same id twice. So a
duplicated run id can only come from the **selection layer**: `capture.sh:113` picks
the run directory with `ls -dt "$RUNS_DIR"/*"$LABEL"* | head -1`. When two rungs share
a label (which they did, per `finding.md:645-651`), a run captured under s2 is the
newest label match again when s3 is reported. **UNVERIFIED against artefacts** — the
runs are not on this host — but this is the only code path that can produce the symptom.

**Fix locations:** `capture.sh:110-114` (parse `run_id` from the agent's own stdout,
§3.4); duplicate-id guard on the accumulated `SEEN` list; unique labels per rung
(§3.1); `rung`+`replicate` in the manifest meta (§3.3) so downstream can detect it too.

**Can the framework detect a re-emitted or short capture?** Not today — nothing
compares run ids, sample counts, or durations. After the fix, three independent
guards: unique-id assertion in `capture.sh`, `n_samples` floor in `summary.json`
(5b), and an `analyze.sh` check that each label group has distinct run ids.

### 5b. Empty / 0-byte run files (D-900M) written silently

**Severity: Critical (#5).** The chain:

* `filesink.py:57-59` — `write()` returns early on empty rows, so the CSV is **never
  created**. A run that produced no RAPL rows has no `power.csv` at all.
* `main.py:275-285` — `cmd_once` always `return 0`, whatever happened. Sampler errors
  are recorded (`main.py:250`) but never affect the exit code.
* `capture.sh:123-130` — a missing `power.csv` prints `n/a`, and `if [ -n "${p1:-}" ]`
  simply excludes it from the mean. **n silently drops from 3 to 2.**
* `analyze.sh:22` — `[ -f "$D/power.csv" ] || continue`.

**Fix location: `agent/core/run.py`.** Add `Run.completeness(expected)`:

```python
{"tables": {"power":  {"present": True, "rows": 28, "min_rows": 21, "ok": True},
            "cores":  {...}, "threads": {...}},
 "n_samples": 28, "expected_samples": 30, "ok": False,
 "reasons": ["threads.csv absent but roles resolved"]}
```

* Expected tables derive from what was actually enabled: `power`/`cores` always;
  `threads`/`roles` iff `roles.complete`; `perf`/`membw` iff those collectors are in
  `collectors_active` (`main.py:216-218`).
* Row floor: `0.7 * window / interval`, mirroring the reasoning already applied to
  `STALE_RATIO` (`cpuidle.py:21-23`).
* Write it into `summary.json` at `run.py:68-81`, and have `cmd_once` **return 1**
  when `ok` is false (`main.py:285`) — `capture.sh:112` already dies on nonzero, so
  the rung fails loudly instead of quietly averaging fewer runs.
* Additionally, `FileSink` should write headers for required tables at run start so
  "0 rows" is distinguishable from "never written".

### 5c. Optional achieved-rate input, without breaking RAN-agnosticism

**Severity: High for the thesis (#12), zero risk to independence if done as
declared-input + archive.**

The independence claim (`README.md:24-31`) is: the agent reads `/proc`, `/sys`, PMU,
Redfish, and takes exactly one RAN-specific env var. An *operator-declared number*
plus an *archived file* does not weaken that — it is precisely the pattern already
used for `gnb-config.yml` (`config.py:27-28` → `main.py:203` → `run.archive()`,
`run.py:43-51`). The agent parses nothing RAN-specific and talks to nothing.

**Three attach points, in order of preference:**

1. **Declared, in the meta** (`run.py:26,33,59` via the new `--meta`, §3.3):
   `"load": {"offered_mbps": 500, "direction": "DL", "tool": "iperf3",
   "achieved_mbps": null}`. Costs nothing, always available.
2. **Archived, as a file** — new `LOAD_LOG_PATH` env alongside `GNB_CONFIG_PATH`
   (`config.py:27-28`); `main.py:203` copies it into the run dir as `load.json`.
   The operator points it at the **iperf3 receiver's** `--json` output. The agent
   copies bytes; it does not interpret them.
3. **Parsed, in `analysis/` only** — `analysis/load.py` gains
   `achieved_mbps(run)` reading `load.json`
   (`end.sum_received.bits_per_second / 1e6`) and
   `efficiency(run_loaded, run_idle)` → Mbit/s per W, per socket and total. Parsing
   lives in the analysis layer, off the node, out of the measurement path.

Then `finding.md`'s Mbit/s-per-W tables become reproducible from the run directory
instead of hand-assembled.

### 5d. `analyze.sh` reads only package-0/1, drops DRAM and split labels

**Severity: Medium (#15)** — reporting-layer only; `power.csv` retains DRAM
(`rapl.py:63-68`) and the raw dumps show it (`toolview/show.py:30`).

**Fixes, all in `scripts/analyze.sh`:**

* `:23` — the `*A-*|*B-*|*C-*|*D-*` filter would **silently exclude every `s0..s3`
  run**. Replace with a manifest-driven filter (`meta.rung` present) and fall back to
  the glob for pre-change runs.
* `:25-26` — add `dram` per socket (`$5=="dram" && $6==N`) and `psys` if present.
* `:29` — replace `sed` label surgery with `meta.rung` + `meta.replicate` from
  `manifest.json`; keep the sed path as fallback for old runs.
* `:47-50` — group stats per socket; warn when `n < RUNS`; warn when spread exceeds a
  threshold (Finding #13, the D-100M case at `finding.md:104`).
* `:64-65` — deployment-aware checks (§4.2).
* Also: `analysis/load.py:16` `TABLES` must gain `"roles"` (and `"membw_socket"`,
  `"cstate_hw"`, `"freq_delivered"`, `"thermal"`, `"cpufreq"` — currently the loader
  ignores six of the ten tables `filesink.py:13-35` writes).

---

## Task 6 — gaps you did not list (ranked; details in §0)

Ordered by how badly each distorts an energy result. Numbers refer to §0.

1. **#7 Agent self-placement.** No pinning, no self-accounting. Under mono this
   cancelled out on socket 0; in split, socket 0 *is* the signal. Fix: `taskset -c`
   in `capture.sh` onto a fixed housekeeping core recorded in the manifest, plus a
   `role=_agent` self-row from the resolver (the agent's own pid) so its cost is
   visible and subtractable.
2. **#8 OAI config provenance.** `capture.sh:52-54` sets no `GNB_CONFIG_PATH`; the
   OCUDU default is archived and `gnb_config_archived: true` is asserted
   (`main.py:220`). Fix: per-stack config path in the stack table, and make the
   manifest record a **hash** of the archived file, not just a boolean.
3. **#9 OAI PMU/uncore blackout.** `capture.sh:54` kills delivered-frequency evidence
   along with perf. Fix: split the uncore enable flag (§3.5 item 4) so aperf/mperf and
   hw C-states survive on OAI. Without it, no cross-stack watt claim is throttle-proof.
4. **#10 perf/uncore serialisation.** `sampler.py:74-85` — sample cadence and sample
   count differ by stack and by config, inside a fixed 30 s window. Fix: move
   perf/uncore to their own thread on their own cadence, and stamp them with their own
   measured window rather than the RAPL sample's.
5. **#11 Influx 1-second timestamps.** `util.py:63-68` + `influx.py:60-68` — same
   tags + same second = overwrite. Fix: emit `t_utc` with sub-second precision, or
   have `influx.py` derive the point timestamp from `t0_epoch + t_offset_s`
   (`run.py:57` + the per-row offset already in every CSV).
6. **#13 Replication not enforced.** `capture.sh:24`, `analyze.sh:47-50`. Fix: fail
   the rung when fewer than `RUNS` complete runs land (depends on 5b), and flag groups
   whose spread exceeds a stated threshold.
7. **#14 Placement not asserted.** `threads.py:10-14` documents that grouped `--lcores`
   makes pinning non-reproducible; nothing checks it. Fix: a `placement_fingerprint`
   in the manifest — sorted `(role, tid_comm, allowed_cpus)` hashed — and an
   `analyze.sh` warning when two runs in a group differ. Under split this matters
   twice over: CU and DU have independent pinning and only one config is archived today.
8. **#16 Provenance gaps.** `topology.py:100-121`: add RAPL `constraint_*_power_limit_uw`
   (a changed cap silently changes watts), `intel_pstate/no_turbo`, uncore freq limits;
   and read idle-state `disable` **per core**, not just cpu0 (`topology.py:36`).
9. **#17 Health once, never gates.** `main.py:226-232`. Fix: re-check at run end and
   diff; set `summary["health_changed"]`. Cheap (~40 ms, `health.py:22`).
10. **#18 Classifier is boolean.** `run_campaign.sh:55-62,112-148`. Fix: rebuild
    `classify()` on the same `agent.main roles --json` output, emitting split labels;
    extend `tools/test_classify.sh` (its mock at `:14` must become a role-set stub).
11. **#19 threads never reach Influx.** `influx.py:118-182`. Fix: ship the new
    `roles.csv` as `ocloud_role_cpu` tagged `role`,`socket` — the per-NF series the
    O-Cloud-ES argument at `finding.md:702-708` needs. (Add `deployment`/`rung` tags
    from `meta` rather than string-parsing the label at `influx.py:102-106`.)
12. **#20 /proc walk cost.** `threads.py:85` + `sampler.py:51,58`. Fix: resolver
    caching (§2.2) — required *before* adding cmdline/cgroup matchers, not after.
13. **#21 `show_threads.sh:4` stray `s`.** One-character fix.

---

## Exact files and functions to change

| File | Change |
|---|---|
| **`agent/roles.py`** *(new)* | `RoleSpec`, `parse_roles()`, `RoleResolver.resolve/status/complete`, pid-churn detection via `starttime` |
| `agent/config.py:22-24` | add `self.roles` (falls back to a one-role spec from `GNB_COMM`); add `self.load_log_path`; split `enable_uncore` into freq/membw flags |
| `agent/collectors/threads.py:27-141` | role-aware ctor; drop global `exact or loose` (`:50`); `role`+`socket` on rows; `by_role` aggregate; role-aware `available()`/`unavailable_reason()` |
| `agent/collectors/topology.py:23-30,36,100-121` | expose the cpu→socket map for reuse; per-core idle-state `disable`; RAPL caps, `no_turbo` |
| `agent/sinks/filesink.py:13-35` | `threads` += `role`,`socket`; new `roles` table; write headers for required tables at run start |
| `agent/core/run.py:53-66,68-81` | `roles` + `load` + `run_group` blocks in the manifest; `completeness()` into `summary.json` |
| `agent/main.py:48-49,141-144,203,214-222,275-285,302-318` | pass roles + socket map; write `roles` rows; archive `LOAD_LOG_PATH`; manifest blocks; **non-zero exit on incomplete run**; `--meta`; new `roles` subcommand |
| `agent/core/sampler.py:74-85` | (Finding #10) move perf/uncore off the RAPL cadence |
| `scripts/capture.sh:39-63,69-82,104-138` | `s0..s3` rungs + split `D`; role-set state checks via `agent.main roles`; unique labels; run id from stdout; duplicate guard; per-stack config path; deployment-aware report incl. DRAM and pkg0-as-measurement |
| `scripts/analyze.sh:22-29,47-50,64-65` | manifest-driven grouping; DRAM + per-socket; replication and spread warnings; deployment-aware checks |
| `analysis/load.py:16,40-58` | `TABLES` += `roles` (+ the five other unread tables); `ab_delta` per-socket; new `socket_attribution()`, `achieved_mbps()`, `efficiency()` |
| `influxDB/influx.py:102-106,118-182` | tags from `meta` not label-parsing; ship `roles.csv`; sub-second timestamps |
| `tools/run_campaign.sh:55-62,112-148` | role-set classifier |
| `toolview/show.py:29-40`, `toolview/show_threads.sh:4` | add `roles` metric; fix the stray `s` |

---

## Test plan

`tests/test_correctness.py` is a plain script with a `check()` helper
(`:15-20`) and a driver at `:259-268`; it already monkeypatches module attributes
(`:140-146`, `:198-205`). New tests follow that style — no pytest, no new deps.

**Unit — role resolution (fake `/proc` via monkeypatched `util.proc_pids`/`read_text`):**

1. mono OCUDU: 1 pid `comm=gnb` → one role `gnb`, `complete=True`; thread rows carry
   `role="gnb"` — **the no-regression test**.
2. mono OAI: 1 pid `comm=nr-softmodem`, `GNB_ROLES` unset → identical behaviour.
3. OCUDU split, **both comms exactly `gnb`**, different cmdlines → two roles, correct
   pid per role. Regression test for `threads.py:50`.
4. OCUDU split where one role matches exactly and one only loosely → **both** resolve
   (today the loose one is discarded).
5. DU absent while `required=1` → `complete=False`, `missing=["du"]`, and
   `unavailable_reason()` names the missing role.
6. `location=remote` role absent → `missing_by_design`, `complete=True`.
7. pid recycled (same pid, new `starttime`) → `churn` non-empty.

**Unit — attribution:**

8. threads on cpus {0,2} and {3,5} with a cpu→socket map → `per_socket` splits
   correctly and sums to the role total.
9. `socket_attribution()` on a synthetic run reproduces the §18 shape: socket-0
   occupancy present only when a `cu-up` role exists.

**Unit — completeness:**

10. `power.csv` missing → `completeness.ok=False`; `cmd_once` returns 1.
11. `power.csv` with 4 rows for a 30 s / 1 s window → below the floor → not ok.
12. All tables present → ok, exit 0.

**Shell — labels and role sets** (`tools/test_labels.sh`, mirroring
`tools/test_classify.sh`'s source-and-stub trick at `:4`):

13. Each of `A,B,C,D 500M,s0,s1,s2,s3,D 500M(split)` emits its expected unique label.
14. Each rung's required/forbidden role set matches §3.1, with a stubbed
    `agent.main roles` returning synthetic states (no DU, CU-only, CU+DU).
15. Two consecutive runs returning the same run id → `capture.sh` dies.

**Unit — measured-fixture replay (added in revision 2).** The archived manifests give
real `(comm, cmdline, container)` triples; the resolver is tested against those exact
strings rather than invented ones:

R1. OCUDU mono fixture `('gnb','gnb -c /tmp/gnb-config.yml')` + `gnb-adapter` present
    → role `gnb` resolves to the gnb pid **only**; `gnb-adapter` is never matched.
R2. The 2026-08-27 split fixture (`odu`, `ocuup`, `gnb-adapter`, no `gnb`) under the
    **old** `GNB_COMM=gnb` config → resolver reports `complete=False`, `missing=[gnb]`,
    and matches **nothing**. This is the regression test for the campaign failure:
    the old code returned `gnb-adapter` and called it the workload.
R3. Same fixture under the OCUDU split spec → `du`→`odu` pid, `cu-up`→`ocuup` pid.
R4. OAI split fixture — two `nr-softmodem` pids differing only in `-O /tmp/du.conf`
    vs `-O /tmp/cucp.conf`, plus `nr-cuup` → three roles resolve correctly.
R5. OAI mono fixture — **two** `nr-softmodem` pids, same container → one role, two
    pids, `expect≥1` satisfied, aggregates sum over both.
R6. Truncation: configured `nr-softmodem-extra` (17 chars) vs kernel comm
    `nr-softmodem-ex` → matched by the truncation rule, **not** by substring.

**Integration on joule (gate before any split re-run):**

16. **Mono regression:** re-run the OCUDU A–D ladder and reproduce
    `finding.md:98-107` within the documented intra-group spread (≤0.27 W,
    `finding.md:458`). If mono moves, stop.
17. Same for OAI A–D (`finding.md:89-96`).
18. `capture.sh --check-only s2` prints resolved roles, pids, sockets, and the label
    without capturing — run this **first** on joule to settle the UNVERIFIED comm
    question in §1.2.
19. Full split ladder `s0→s3→D`, then confirm `roles.csv` puts `cu-up` on socket 0 and
    `du` on socket 1, and that `socket_attribution()` reproduces the pkg0 rise at
    `finding.md:690-694` — this is the measurement that upgrades F14 from inference.
20. Overhead check: agent CPU% (self-row) before/after the role change, and samples
    per 30 s window unchanged for mono — baseline is now **measured**: 6 for OCUDU,
    29 for OAI over 30 s. A change in those numbers is a regression signal.
21. **OAI split full-ladder integration test (mirrors #19).** Co-locate CU-CP, CU-UP
    and DU on joule (`nodeName: joule`), then run the complete ladder
    `s0 → s1 → s2 → s3 → D-100M … D-1000M`, 3 runs per rung. Assert:
    * `roles.resolved` names all three OAI roles with non-empty pid sets at s2+, and
      `complete=true` at every rung — **no `missing_by_design` anywhere**;
    * `du` resolves to the `nr-softmodem` pid whose cmdline contains `/tmp/du.conf`
      and `cu-up` to the `nr-cuup` pid — i.e. cmdline disambiguation works live, which
      is the one thing OCUDU's fixtures cannot exercise;
    * `roles.csv` carries per-socket occupancy for every role, and
      `socket_attribution()` produces the same two-socket table as OCUDU's #19, with
      unattributed watts reported per socket (§4 item 8);
    * s1 (CU only, no DU) yields a *measurable* delta over s0 — this is the rung that
      proves co-location actually placed the CU on joule;
    * `nof_ues == 0` at s2 and `> 0` at s3, from the metrics gate, with
      `ue_source: "metrics"` in both manifests;
    * delivered-frequency data is present despite `ENABLE_PERF=false`
      (`ENABLE_UNCORE_FREQ=true`), so the OAI ladder is throttle-proofed.
22. **Cross-stack comparability check.** OCUDU-split and OAI-split runs must agree on
    node, topology fingerprint, isolated set and RAPL caps; `analyze.sh` flags any
    difference before the two ladders are compared.

---

## Risk / regression notes for the working monolithic path

| Risk | Mitigation |
|---|---|
| `ThreadCollector` ctor signature change | Only caller is `main.py:49`. Keep `comms=` accepted; `GNB_ROLES` unset → one role named `gnb`. Test #1/#2 are the gate |
| New CSV columns break existing analysis | `DictWriter(extrasaction="ignore")` (`filesink.py:50`) makes writing safe; `pandas.read_csv` (`load.py:29-32`) tolerates extra columns. **Old runs lack the new columns** — analysis code must use `.get`/`reindex`, never positional indexing. `toolview/show.py:87,91,96,98` *does* use positional fallbacks (`idx.get("cpu_pct", 6)`) — those defaults must be re-checked when the threads schema grows |
| New labels vanish from reports | `analyze.sh:23` and `influx.py:106` both parse labels; they must change **in the same commit**. Mono labels are unchanged, so mono dashboards are unaffected |
| Role matching slows the sample loop | Resolver caching + slow refresh (§2.2) **must land before** cmdline/cgroup matchers. Measure with test #20 against `filesink.py:5-8`'s standing warning |
| A stricter state check blocks a working capture | New checks apply to `s*` rungs only; `A|B|C|D` keep `capture.sh:69-82` semantics verbatim |
| Non-zero exit on incomplete runs breaks existing scripts | Behaviour change to `agent.once`. Gate it behind `--require-complete` (default **on** in `capture.sh`, **off** for bare `agent.once`) so ad-hoc use is unaffected |
| Manifest schema growth breaks consumers | All additions are new keys. `influx.py:91-99` and `load.py:20-27` read defensively already |

## 7. Implementation status (revision 2)

**Phase 0 and Phase 1 are implemented and verified.** Phases 2–3 remain planned.

### Shipped

| File | What landed |
|---|---|
| `agent/roles.py` *(new, 300 lines)* | `RoleSpec` / `parse_roles()` / `RoleResolver`. Per-role matching, `comm=`/`comm~`/`cmdline~`/`cgroup~`/`pid=`, truncation-aware comm rule, one cached `/proc` walk per `refresh_s`, restart detection via `starttime`, `report()` with complete/missing/churn |
| `agent/config.py:22-33,58` | `GNB_ROLES` → `self.roles`; unset falls back to `mono_roles(GNB_COMM)`; `deployment`, `role_refresh_s`, `min_samples`; `as_dict()` serialises specs |
| `agent/collectors/threads.py` | Role-aware throughout: `(role, pid, tid)` snapshot keys, `role` + `socket` on every row, `by_role` per-(role, socket) aggregate, role-aware `available()`/`unavailable_reason()`, bounded affinity cache, both manifest shapes in `static()` |
| `agent/sinks/filesink.py:20-27,57-68` | `threads` gains `role`,`socket`; new `roles` table; `ensure()` writes headers up front |
| `agent/core/run.py:68-124` | `completeness()` — structural, not statistical (an interval-derived expectation would fail every OCUDU run); records `samples_per_s` so the 6-vs-29 asymmetry is visible per run |
| `agent/main.py` | `cpu_socket_map()`; roles wired into the collector; `roles` block in the manifest + `completeness`/`roles_complete`/`roles_missing`/`roles_restarted` in `summary.json`; `--meta`, `--require-complete`, `--require-roles`, `--min-samples`; new `roles` subcommand; **`log()` moved to stderr** |
| `scripts/capture.sh:104-140` | run id parsed from the agent's stdout, duplicate-id guard, per-run `--meta`, `--require-complete`, empty-power refusal, dead `before=` removed |
| `toolview/show_threads.sh:4` | stray `s` fixed |
| `tests/test_correctness.py` | 8 new test groups, 45 new assertions, all fixtures measured |

### Verified

* **Unit: 88/88 assertions pass**, including every pre-existing one — the mono
  regression gate (test #1/R1/R5) is green on this machine and on joule (Python 3.9.2).
* **Live on joule**, non-root, against real processes:
  `roles` resolves `ptp4l`/`phc2sys` by comm and by `cmdline~ptp-fh`
  (`comm-exact+cmdline`); the OCUDU split spec with nothing deployed reports both
  roles MISSING and **exits 1** (the rung gate works); the legacy `GNB_COMM=gnb`
  spec exits 0 with the role optional and unmatched (the A-condition path, unchanged).
* **A real capture on joule** produced `roles.csv` and `threads.csv` with correct
  `role`/`socket`/`allowed` columns, `meta` (`rung`, `replicate`) in the manifest,
  pure-JSON stdout, and `completeness.ok=false` with reason `power.csv has no data
  rows` — exiting 0 without the gate and **1 with `--require-complete`**.
  (`power.csv` was header-only because RAPL is `0400 root:root` and I have no root
  on joule; under `capture.sh`, which runs as root, RAPL reads normally. This is
  the one thing the live test could not exercise.)
* Two defects were found *by* the live run and fixed: `log()` was writing to stdout
  and corrupting the JSON `capture.sh` now parses, and `deployment` was derived from
  "is `GNB_ROLES` set" rather than the role count.

### Intentional behaviour changes (call these out in review)

1. **`log()` now writes to stderr.** Required for stdout to be machine-readable.
   Operator-visible output is unchanged in a terminal.
2. **The A/no-gNB condition no longer records `gnb-adapter` threads.** The
   substring fallback is replaced by the truncation rule, so a sidecar can never
   be mistaken for the workload. This is a correctness fix, not a regression:
   energy figures are unaffected (threads never fed RAPL), and under B/C/D the
   exact match won anyway, so those runs are byte-identical.
3. **`manifest.node.threads` changed shape** — now `{"by_role": …, "by_pid": …,
   "roles": …}`. `by_pid` preserves the old content exactly; anything that walked
   the old top-level pid map needs a one-line change.
4. **`agent.once` can now exit non-zero**, but only under the new opt-in flags.
   Bare `agent.once` behaves exactly as before.

### Not yet done (Phases 2–3, unchanged from the plan)

`capture.sh` split rungs + the `nof_ues` s2/s3 gate; `analyze.sh` and
`analysis/load.py` deployment-aware reporting, DRAM, `socket_attribution()`;
the load/throughput input; Influx role series and sub-second timestamps;
the classifier; provenance additions; perf/uncore decoupling; agent self-pinning.

**The integration gates (#16, #17, #19, #21) cannot run yet:** no gNB of either
stack is deployed anywhere on the cluster right now (verified 2026-09-02 — joule
has no workload pods, and the OAI CU deployments that exist sit on
worker-0/worker-1, mostly in `CrashLoopBackOff`). They are the first thing to run
once a stack is back up, and the mono ladder must reproduce `finding.md:98-107`
before any split rung is captured.

## Suggested sequencing

1. ~~**Phase 0:** completeness check + non-zero exit (5b), run id from stdout +
   duplicate guard (5a), `--meta`, `show_threads.sh` fix.~~ **DONE** (§7).
2. ~~**Phase 1:** `agent/roles.py`, threads role+socket, `roles.csv`, manifest `roles`
   block, `agent.main roles`.~~ **DONE** (§7). Unit gate green; joule integration
   gate (#16/#17) blocked on a deployed stack.
3. **Phase 2:** `capture.sh` split rungs + role-set state checks; `analyze.sh` and
   `load.py` deployment-aware reporting; DRAM.
4. **Phase 3:** load/throughput input (5c), Influx role series and timestamps,
   classifier, provenance additions (#16), perf/uncore decoupling (#10).
