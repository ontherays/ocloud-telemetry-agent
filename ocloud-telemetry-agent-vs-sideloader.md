# Data-collection methods: `ocloud-telemetry-agent` vs `nino-sideloader-service`

**Scope.** A source-grounded comparison of how each repository *collects* telemetry
for a Split 7.2x O-DU on an O-Cloud. Every claim below cites a file and line in a
pinned commit. Where a claim could not be verified from source it is marked
**UNVERIFIED** and the reason is given.

**Revisions compared (pinned):**

| Repo | Ref | SHA | Date |
|---|---|---|---|
| `ocloud-telemetry-agent` | `origin/main` (canonical) | `1a463adcad7d3f65339190cba086a31a984b1dfe` | 2026-07-31 |
| `ocloud-telemetry-agent` | local working tree | `fb7665f8723284391d10a69410c79e9b15abc32f` | — |
| `nino-sideloader-service` | `origin/main` (canonical, `origin/HEAD`) | `e7b42e1c8bf2341bf6560e80fa91542520ead187` | — |
| `nino-sideloader-service` | `origin/revised` (divergent side branch) | `f6aa6ea8301f0eabbbbabcd58b90e3f6c92aa6da` | — |

Citations are written `<short-sha>:<path>:<line>`. Both repos are judged at their
canonical branch: `1a463ad` and `e7b42e1`.

> **Branch selection.** `nino-sideloader-service` has a second branch,
> `origin/revised` (`f6aa6ea`), which forked at `9799ee2` — *before* the
> relicensing commit `e7b42e1` — and drops `LICENSE` and `NOTICE`
> (`git diff main origin/revised`: 6 files, −226/+402). `origin/HEAD` resolves to
> `main`, so `e7b42e1` is treated as canonical. One defect below is fixed on
> `revised` and is flagged as such rather than charged against the project.

---

## Executive summary

Both tools sample a 5G O-DU node over HTTP-triggered windows, and both read
`/proc`, `/sys` and RAPL — but they are built for different jobs, and the
difference in method follows from that. `nino-sideloader-service` is a **breadth-first
node inspector and fault injector**: 14 collector classes plus an active
stress/fault-injection suite spanning memory, disk, network, DPDK, PTP and IRQ,
reachable as individual REST endpoints and auto-registered with an r-App.
`ocloud-telemetry-agent` is a **narrow, metrology-grade instrument for one
question** — whether scheduler-visible CPU occupancy tracks offered load, and what
that costs in joules — and it buys precision on that axis by giving up breadth.
The agent's decisive mechanical advantages are a *measured* sampling window
(`1a463ad:agent/core/sampler.py:62`), RAPL domains keyed by sysfs directory rather
than name, explicit counter-wrap correction, a stale-counter guard on tickless
cores, and a per-run manifest that archives the rendered gNB config. Measured
against the canonical sideloader code, its power path reports **−9.3 % at the
default 10 s duration** and the error is *duration-dependent* (−19.4 % at 5 s,
−0.95 % at 60 s), which makes cross-duration energy comparisons unsound. That said,
the sideloader's `/proc/stat` CPU percentages are mathematically immune to the same
window bug, and it collects throughput, PTP offset, SR-IOV/DPDK inventory and
fault injection that the agent has no path to at all. Neither dominates; they
answer different questions.

---

## Method: `ocloud-telemetry-agent` (`1a463ad`)

A DaemonSet or one-shot CLI (`1a463ad:agent/main.py:275` `cmd_once`,
`:288` `cmd_serve`) that owns a *run* as the unit of measurement. A run is opened
via `POST /experiment/start` (`1a463ad:agent/api/rest.py:32`) or the `once`
subcommand, which immediately archives the rendered `gnb-config.yml`
(`1a463ad:agent/main.py:203`), writes an immutable `manifest.json` capturing kernel
cmdline, topology, isolated set, idle states, cpufreq driver, `phc2sys`/`ptp4l`
argv, RAPL domain inventory and which collectors were skipped and why
(`:214`), and warns loudly if the config was absent (`:223`). A single background
`Sampler` thread then runs one loop for all collectors: snapshot → wait → snapshot,
with the window computed **midpoint-to-midpoint from `time.monotonic()`**
(`1a463ad:agent/core/sampler.py:50-62`), and every collector's `delta(s0, s1, dt)`
dividing by that measured `dt`. Collectors are pure-stdlib direct file reads —
no shell, no `nsenter` — reaching host state via `hostPID: true`
(`1a463ad:deploy/daemonset.yaml:18`) and a read-only `/sys` hostPath (`:75`).
Two collectors that cannot fit snapshot/delta bracket their own windows via
`perf stat` subprocesses (`1a463ad:agent/collectors/perf.py:61`,
`1a463ad:agent/collectors/uncore.py:169`). Output is append-only CSV, one file per
entity type, opened once and flushed per write
(`1a463ad:agent/sinks/filesink.py:57-63`), declared authoritative over the
optional InfluxDB path (`1a463ad:influxDB/influx.py`), which is a separate
off-node shipper that rsyncs run directories and converts them to line protocol.

## Method: `nino-sideloader-service` (`e7b42e1`)

A privileged Flask pod (`e7b42e1:Charts/templates/deployment.yaml:39-45`,
`privileged: true` + `hostPID`/`hostNetwork`/`hostIPC`) exposing ~25 REST
endpoints (`e7b42e1:app.py`), each of which constructs a collector, blocks for the
requested duration, and returns aggregated JSON. There is no run concept, no
persistence, and no manifest: results exist only in the HTTP response. All
collectors inherit `BaseCollector.gather()`
(`e7b42e1:collectors/base.py:18-33`), which loops `for _ in range(duration)`,
calls `collect_sample()`, appends a `time.time()` wall-clock stamp, then
`time.sleep(1)` — so `duration` is a **sample count**, the inter-sample period is
never measured, and rates are derived as if it were exactly 1.000 s. Nearly every
read shells out through `nsenter -t 1 -m -u -n -i <cmd>`
(`e7b42e1:utils/nsenter.py:18-21`) wrapping `subprocess.run(..., shell=True)`
(`:8`), i.e. two `fork`+`exec` per datum. Aggregation is min/max/avg plus an
optional full per-sample timeseries (`e7b42e1:collectors/base.py:40-49`). On
startup a background thread registers the pod's IPs, port and an RT-configuration
report with an r-App (`e7b42e1:utils/registration.py:66-109`,
`e7b42e1:app.py:480-482`). Beyond observation it ships active
`actions/` — `stress-ng` load, VLAN/link-down fault injection and `ptp4l` stop —
which the agent deliberately does not.

---

## Coverage matrix

Rows are signals; cells give the interface and the citation. "—" = no code path found.

| Signal | `ocloud-telemetry-agent` (`1a463ad`) | `nino-sideloader-service` (`e7b42e1`) |
|---|---|---|
| Per-core CPU % | **Two independent paths.** `/proc/stat` direct read, 8 fields incl. `steal` `agent/collectors/procstat.py:41,59-62`; **and** `/sys` cpuidle residency with stale guard `agent/collectors/cpuidle.py:71-92` | One path. `/proc/stat` via `nsenter cat`, 7 fields — `steal` omitted `collectors/cpu.py:32`; idle excludes `iowait` `:74` |
| Per-core busy math | `1 − Σ(all idle states)/dt`, all states counted `cpuidle.py:77-90` | `(Δtotal − Δidle)/Δtotal` `cpu.py:75` |
| Per-thread CPU | `/proc/<pid>/task/<tid>/stat` utime+stime, direct read `agent/collectors/threads.py:84-118` | `pidstat -t -p <pid> 1 1` under `nsenter`, positional parse `collectors/process.py:51,80-81` |
| Thread affinity vs actual core | **Both.** `Cpus_allowed_list` (configured) + field 39 `processor` (last run on) + `migrated` flag `threads.py:98-99,136` | `primary_core` = modal core + `core_distribution` `process.py:127,136`; affinity/RT prio separately via `taskset`/`chrt` `process.py:167-168` |
| RAPL package energy | sysfs `energy_uj`, keyed by **directory** `agent/collectors/rapl.py:63`, wrap-corrected `:106-112` | sysfs `energy_uj` via `cat`, keyed by **name** `collectors/power.py:74-75`, no wrap handling `:219` |
| RAPL DRAM energy | Both sockets preserved `rapl.py:63` (regression-tested `tests/test_correctness.py:86`) | **Socket 0 silently lost** to name collision `power.py:74-75` |
| Chassis / platform power | Redfish `PowerConsumedWatts`, stdlib urllib, off-node by design `agent/collectors/redfish.py:67-91`; standalone prober `tools/redfish_probe.py` | iDRAC Redfish inline, every 5th sample `collectors/power.py:234`; `requests` `:159` |
| IPMI power | — | Endpoint exists but **import fails**, see Defects `app.py:276` |
| IPC | `perf stat` instructions/cycles `agent/collectors/perf.py:80-82` | — |
| MPKI | `1000×cache-misses/instructions` `perf.py:83-85` | — |
| Memory bandwidth | `uncore_imc/cas_count_{read,write}` via `perf --per-node` `agent/collectors/uncore.py:189-201` | — |
| C-state residency (sysfs) | Per-state, per-core, stale-guarded `cpuidle.py:84-91` | Config only: `state*/disable`, not residency `collectors/cpu.py:277` |
| C-state residency (hardware) | `cstate_core/c1-residency`, `/c6-residency` — independent cross-check `uncore.py:36,180-184` | — |
| Delivered frequency | `msr/aperf` ÷ `msr/mperf` `uncore.py:174-177` | — |
| Requested frequency | `scaling_cur_freq` + thermal zones `agent/collectors/cpufreq.py:85-92` | Governor string only, `sort -u` across cores `collectors/cpu.py:265-267` |
| NUMA alignment | Node CPU/mem/hugepages + `aligned_with_du` verdict for watched PCI addrs `agent/collectors/numa.py:129-140` | — |
| Network throughput | — | `/sys/class/net/*/statistics` → Mbps/pps `collectors/network.py:24-40,128` |
| SR-IOV VF stats | — | Per-VF via `virtfn*` `network.py:43-73` |
| DPDK device inventory | — | `vfio-pci` bindings, IOMMU group, vendor/device `network.py:75-106` |
| PTP offset / GM / port state | Static `ptp4l`/`phc2sys` argv in manifest `agent/collectors/topology.py:85-98`; live health check on a 120 s timer `agent/collectors/health.py:73-106` | Live `pmc` sampling + grandmaster + port state + sync-quality grading `collectors/ptp.py:16-32`, `actions/ptp_actions.py:44-107,202-231` |
| Memory / hugepages | Static hugepage counts in manifest `topology.py:70-83` | Full timeseries, per size, plus OOM scan `collectors/memory.py:25-54,150-181,231-244` |
| Disk I/O | — | `/proc/diskstats` deltas + `df` `collectors/disk.py:15-67,104-135` |
| IRQ affinity | — | `/proc/irq/*/smp_affinity_list` `collectors/cpu.py:287` |
| Scheduler latency | Context switches / migrations via `perf` `perf.py:86-88` | `perf sched record` + `latency` `process.py:231-268` |
| Fault injection / stress | — (deliberate; observe-only, `tools/run_campaign.sh:7`) | `stress-ng`, VLAN fault, link down, PTP stop `actions/` |
| r-App registration | — (r-App drives the REST API instead) | Auto-register w/ retry `utils/registration.py:66-120` |
| Node health / config drift | PTP sync, iptables + route hash drift, FH NIC/VF state `health.py:132-173` | RT-config report at registration only `registration.py:40-63` |

---

## Axis 1 — Collection mechanism

| | Agent (`1a463ad`) | Sideloader (`e7b42e1`) |
|---|---|---|
| Primary access | Direct file I/O, stdlib only `agent/util.py:8-13` | `subprocess.run(shell=True)` → `nsenter` `utils/nsenter.py:8,20` |
| Host namespace | `hostPID: true`; `/proc` already host-wide `deploy/daemonset.yaml:18` | `nsenter -t 1` into PID 1's namespaces `utils/nsenter.py:20` |
| Privilege | Targeted: `runAsUser: 0` + `PERFMON`/`SYS_PTRACE`/`SYS_ADMIN` `daemonset.yaml:29-35` | `privileged: true` + same caps `Charts/templates/deployment.yaml:40-45` |
| Third-party deps | None for collection; Flask optional `pyproject.toml:6,9` | `requests` + Flask `requirements.txt` |
| Parsing | Structured field indexing, `)`-anchored `stat` parse `agent/util.py:82-98` | Regex / `split()` over CLI text `process.py:70-81`, `power.py:143` |

The agent's `/proc/stat` collector notes that the file is *not namespaced*, so it
is host-wide from inside a container with no `hostPID` and no `nsenter` at all
(`1a463ad:agent/collectors/procstat.py:3-5`) — the sideloader nonetheless routes
the same read through `nsenter` (`e7b42e1:collectors/cpu.py:17`).

A concrete parsing consequence: the agent anchors `/proc/<pid>/stat` on the **last**
`)` because `comm` may contain spaces or parentheses
(`1a463ad:agent/util.py:92-98`), and regression-tests that a naive `split()` gives
the wrong answer (`fb7665f:tests/test_correctness.py:113`). The sideloader parses
`pidstat` output positionally with a `len(parts) < 11` guard
(`e7b42e1:collectors/process.py:71`) — see Defects for what that costs.

## Axis 2 — Metric coverage

See the matrix. Summarised:

- **Agent-only:** IPC, MPKI, memory bandwidth, delivered frequency (aperf/mperf),
  hardware C-state residency, per-state sysfs C-state residency, NUMA alignment
  verdict, per-socket DRAM energy, thermal zones, config-drift detection.
- **Sideloader-only:** network throughput, SR-IOV VF stats, DPDK/vfio inventory,
  live PTP offset and grandmaster identity, disk I/O, memory/hugepages timeseries,
  OOM events, IRQ affinity, RT scheduling class, `perf sched` latency, active
  fault injection and stress.
- **Both:** per-core CPU %, per-thread CPU, RAPL package energy, Redfish chassis
  power, context switches, governor/idle-state configuration.

The coverage split is not accidental. The agent's README frames its question as
whether poll-mode DU cores saturate occupancy
(`1a463ad:README.md`), and IPC/MPKI/memory-bandwidth are precisely the counters
that discriminate a spinning loop from useful work. The sideloader's question is
"is this RT worker healthy and what breaks it", and its coverage follows.

Note that the agent's own findings ledger cites `ether_tx=882.08 Mbps` as evidence
that a cell was up (`1a463ad:docs/findings.md:40`) — a throughput figure it has no
collector for. The sideloader measures exactly that
(`e7b42e1:collectors/network.py:128`).

## Axis 3 — Experimental design

This is the sharpest divergence, and it is a difference in *kind*.

**The sideloader samples whatever is running.** `gather()` has no notion of
experimental condition, no label, no before/after, and no state assertion
(`e7b42e1:collectors/base.py:18-33`). The caller is responsible for knowing what
was happening.

**The agent encodes a controlled protocol and aborts on mismatch.**
`1a463ad:sripts/capture.sh` implements an A/B/C/D energy ladder — A: no gNB,
B: gNB up no UE, C: UE attached no traffic, D: UE + iperf at a stated rate
(`:5-10`) — and *verifies the declared condition before capturing*:

- refuses to run if the other RAN stack is alive, because mixing stacks
  invalidates the ladder (`sripts/capture.sh:72-74`);
- condition A dies if a gNB process exists; B/C/D die if it does not (`:76-82`);
- conditions B and C die if `iperf3` is running locally (`:95,99`);
- conditions C and D require interactive confirmation of UE/traffic state
  (`:92,96,100`).

It then takes `RUNS=3` repeats by default (`:24`) and reports per-run and mean
package watts, with the explicit expectation that **package-0 is a control group**
that should not move (`:138`). That control is used as evidence in the findings
ledger: package-0 stayed at 64.15→64.31 W across all conditions, ruling out drift
and thermal confounds (`1a463ad:docs/findings.md:42`, finding R5).

A second script auto-detects the current state and labels the run accordingly,
with an explicit commitment that the framework observes and never generates
traffic (`1a463ad:tools/run_campaign.sh:7-8`).

The sideloader has the opposite stance by design — it *causes* conditions
(`e7b42e1:actions/stress.py:128`, `actions/network_actions.py`,
`actions/ptp_actions.py:152`). That is a legitimate and different experimental
posture: fault-injection testing rather than controlled energy differencing.

## Axis 4 — Precision and accuracy

### 4a. The measurement window — quantified

The agent measures the window; the sideloader assumes it.

```python
# 1a463ad:agent/core/sampler.py:50-62
ta0 = time.monotonic();  s0 = self._snap_all();  ta1 = time.monotonic()
if self._halt.wait(self.interval): break
tb0 = time.monotonic();  s1 = self._snap_all();  tb1 = time.monotonic()
dt = ((tb0 + tb1) / 2.0) - ((ta0 + ta1) / 2.0)      # midpoint-to-midpoint
```

```python
# e7b42e1:collectors/base.py:23-31
for _ in range(duration):
    ts = time.time()
    sample = self.collect_sample()     # <-- energy read happens HERE
    if sample is not None:
        self.timestamps.append(ts); self.samples.append(sample)
    time.sleep(1)                      # <-- fixed 1 s, AFTER the read
```

**Where the RAPL read sits.** `collect_sample()` reads every domain's `energy_uj`
at the *top* of each iteration (`e7b42e1:collectors/power.py:211-217`), then the
loop sleeps a fixed 1 s. For any given domain, consecutive reads are therefore
separated by `T_collect + 1.0 s`, where `T_collect` is the wall time of one
`collect_sample()`. The delta is converted with

```python
# e7b42e1:collectors/power.py:219-220
delta_uj = energy - self.prev_energy[domain]
power_watts = delta_uj / 1_000_000        # joules, labelled watts => assumes dt = 1.000 s
```

so `reported = P_true × (1 + T_collect)`, an overestimate of `100 × T_collect` %.

`T_collect` for the power path is three `run_cmd("cat …")` calls — the two DRAM
domains collapse into one key, so joule's four RAPL domains become three
(`power.py:74-75`). Benchmarking that exact call pattern (`subprocess.run` with
`shell=True`, per `utils/nsenter.py:8`) on the available host gives:

| Collector | Calls / sample | Measured `T_collect` | Window bias on rates |
|---|---|---|---|
| CPU (`cpu.py:17`) | 1 | 3.66 ms | +0.37 % — **but immune, see below** |
| Power (`power.py:211`) | 3 | 7.29 ms | **+0.73 %** on every watt |
| Network, 4 ifaces (`network.py:36`) | ~40 | 131.8 ms | **+13.2 %** on Mbps/pps |
| Network, 10 ifaces | ~94 | 221.3 ms | **+22.1 %** |
| Network, 20 ifaces | ~184 | 421.3 ms | **+42.1 %** |

*(Measured on the workstation running this analysis, not on `joule`; `fork`+`exec`
cost is hardware-dependent. The formula `bias% = 100 × T_collect` holds regardless,
so substitute a measured `T_collect` for the target node. The network figures scale
with interface count because `_read_interface_stats` issues one `nsenter` per
metric per interface — 8 metrics — plus a VF probe.)*

**`/proc/stat` CPU % is immune to this**, and this is worth stating plainly in the
sideloader's favour: `usage = (Δtotal − Δidle)/Δtotal` (`e7b42e1:collectors/cpu.py:75`)
is a ratio of deltas over the same interval, so the interval cancels exactly. The
agent's own source makes the same observation about why it keeps `/proc/stat` as a
cross-check (`1a463ad:agent/collectors/procstat.py:6-8`). The window bug damages
watts, Mbps, IOPS and context-switch rates — not CPU percentages.

### 4b. The priming sample — the larger power error

`PowerCollector` emits `0.0` W for every domain on its first call
(`e7b42e1:collectors/power.py:226`) and that sample **is** recorded, because
`sample["rapl"]` is a non-empty dict and passes the truthiness gate at `:245`,
so `base.py:27` appends it. The average at `:274` then includes a zero.

Running the **canonical `e7b42e1` `PowerCollector` and `BaseCollector` unmodified**
against a synthetic source emitting exactly 100.0 W per domain, with the virtual
clock advanced by the real per-iteration period (`1.0 + T_collect`, `T_collect` =
7.3 ms as measured above):

```
per-sample watts : [0.0, 100.73, 100.73, 100.73, 100.73, 100.73, 100.73, 100.73, 100.73, 100.73]
```

Each genuine sample reads 100.73 W for a true 100 W — the +0.73 % window bias,
exactly as predicted. But the retained zero pulls the mean down, and the net error
is **duration-dependent**:

| `duration` (samples) | Reported package-0 | Error | Reported `total_cpu_dram_watts` | Error |
|---|---|---|---|---|
| 5 | 80.58 W | **−19.42 %** | 241.74 W | −19.42 % |
| 10 *(app.py default)* | 90.66 W | **−9.34 %** | 271.98 W | −9.34 % |
| 30 | 97.37 W | **−2.63 %** | 292.11 W | −2.63 % |
| 60 | 99.05 W | **−0.95 %** | 297.15 W | −0.95 % |

Net error is `100 × ((1 + T_collect)(n−1)/n − 1)` %. The default duration is 10
(`e7b42e1:app.py:247`), so **the default power reading is ~9.3 % low**.

Two consequences matter more than the headline number:

1. **Cross-duration comparison is unsound.** A 10 s capture and a 30 s capture of
   the *same steady load* differ by 6.7 percentage points from instrument error
   alone. Nothing in the output signals this — `duration` is reported
   (`power.py:263`) but the priming zero is not distinguishable in the aggregate.
2. **Equal-duration A/B differencing is scaled, not cancelled.** Both arms are
   multiplied by the same `k = (1 + T)(n−1)/n`, so a true +20.83 W DU static cost
   (`1a463ad:docs/findings.md:39`, R2) would read as +18.88 W at `duration=10` —
   a −1.95 W error on the headline figure.

The agent's sampler has no priming sample at all: each loop iteration takes both
snapshots and emits exactly one differenced result
(`1a463ad:agent/core/sampler.py:50-66`), so every emitted row is a genuine
measurement over a measured window.

**In fairness, this is a bug in one collector, not the sideloader's philosophy.**
`CPUCollector` primes correctly — its first `collect_sample()` returns `None`
(verified by executing `e7b42e1:collectors/cpu.py` directly), which
`base.py:27` then drops. `DiskCollector` has the same zero-priming pattern as
power (`e7b42e1:collectors/disk.py:59-64`). The base class simply does not
prescribe priming behaviour, so collectors diverge.

### 4c. RAPL domain keying

```python
# 1a463ad:agent/collectors/rapl.py:63 — keyed by sysfs directory
self.domains[e] = {"name": read_text(...), "path": ep, "max": ..., "socket": ...}
```
```python
# e7b42e1:collectors/power.py:74-75 — keyed by the name file
domain_name = self._read_domain_name(subdomain_path)
domains[domain_name] = subdomain_path
```

On a dual-socket Xeon, `intel-rapl:0:0` and `intel-rapl:1:0` both report
`name = "dram"` (`1a463ad:docs/findings.md:12`, F3). Dict assignment by name means
**socket 1's DRAM overwrites socket 0's**; only one DRAM domain survives, and
`total_cpu_dram_watts` (`power.py:286`) silently under-counts by one DRAM domain.
The agent keys by directory and regression-tests that both survive with distinct
sockets (`fb7665f:tests/test_correctness.py:86-96`).

### 4d. Counter wraparound

```python
# 1a463ad:agent/collectors/rapl.py:106-112
if d < 0:
    mx = self.domains[k]["max"]
    if not mx:
        continue              # uncorrectable without the range: drop, never guess
    d += mx; wrapped = True
```

The wrap constant is read from `max_energy_range_uj` per domain
(`rapl.py:66`), measured at 262143328850 ≈ 2^38 on the target
(`1a463ad:docs/findings.md:13`, F4) — using the common 2^32 constant would be wrong
by ~64×, which the test suite asserts (`fb7665f:tests/test_correctness.py:81`).
Wrapped samples are flagged in the output rather than hidden (`rapl.py:119`).

`e7b42e1:collectors/power.py:219` performs a bare subtraction with no wrap
handling. A wrap emits a large negative wattage, which then propagates into
`min`/`avg` at `base.py:45-48`. At ~130 W package draw and a 2^38 µJ range the
counter wraps roughly every ~33 minutes per domain, so this is reachable in
normal operation, though not in a 10-sample capture.

### 4e. Stale idle counters on tickless cores — occupancy ≠ utilisation

This is the agent's most specific piece of metrology, and it exists because of a
measured failure. The `cpuidle` `time` counter only advances when a core *exits*
an idle state; a `nohz_full` isolated core with no wakeups leaves it frozen, which
on `joule` produced suspiciously round constants — exactly 28.000 s or 32.000 s
across unrelated cores, sometimes *exceeding* the wall-clock window and yielding
negative "busy" (`1a463ad:agent/collectors/cpuidle.py:8-15`, and
`docs/findings.md:27`, M1, across three independent runs). The guard:

```python
# 1a463ad:agent/collectors/cpuidle.py:84-91
stale = (dt <= 0) or (total >= dt * STALE_RATIO)     # STALE_RATIO = 0.93, :23
...
"busy_pct": None if stale else round(100.0 * (1.0 - total / dt), 3),
"stale": stale,
```

A stale core reports `busy_pct = None` and `stale = True` rather than a fabricated
number, the flag is carried into the CSV schema
(`1a463ad:agent/sinks/filesink.py:14-17`, `idle_stale`), the analysis loader
refuses to average stale rows (`1a463ad:analysis/load.py:8-9,50`), and the InfluxDB
shipper drops the field for stale rows (`1a463ad:influxDB/influx.py:138-139`).
The rule is enforced at four layers so it cannot be forgotten downstream.

Two further correctness rules in the same collector:

- **All idle states count.** `busy = 100 − C1%` counts `POLL` (state0) as work;
  the collector sums every state (`cpuidle.py:77-83`), and the test asserts the
  difference is 10 % vs 70 % on the same input (`fb7665f:tests/test_correctness.py:58-63`).
- **Independent hardware cross-check.** `cstate_core/c1-residency` and
  `/c6-residency` are read via `perf` (`1a463ad:agent/collectors/uncore.py:36,180-184`)
  precisely because they do not share the sysfs counter's failure mode
  (`uncore.py:12-15`); this confirmed C6 is never entered
  (`docs/findings.md:79`, F16).

The sideloader reads `cpuidle/state*/disable` — configuration, not residency —
and only for `cpu0` (`e7b42e1:collectors/cpu.py:277`), so it has no exposure to
this failure mode and no visibility into it either.

**Why this matters for a poll-mode DU.** A DPDK lcore that spins is 100 % *occupied*
but may be doing no useful work; CPU-time-proportional energy estimators
(TS 28.554 §6.7.3.1.4) cannot tell the difference. The agent's answer is to collect
IPC and MPKI alongside occupancy (`1a463ad:agent/collectors/perf.py:80-85`) and
delivered frequency (`uncore.py:174-177`), so "busy" can be decomposed. Its own
ledger records that this hypothesis was tested and **disproven** on this platform —
EAL lcores ran at 26.4 % mean, not saturated (`1a463ad:docs/findings.md:39,43,66`,
R2/R6, listed under "Retracted"). The sideloader collects occupancy only and
therefore cannot pose the question.

### 4f. Averaging and aggregate fidelity

The agent writes **every sample** to CSV as a row (`agent/main.py:129-196`) and
leaves aggregation to analysis, so the raw distribution survives. The sideloader
returns min/max/avg (`e7b42e1:collectors/base.py:40-49`) with the full timeseries
*optional* but on by default for CPU, memory, power and threads
(`e7b42e1:app.py:53,94,258`). Where it does not retain the series, information is
irrecoverable — and in one place it takes the **last** sample rather than
aggregating: iDRAC min/max/avg are lifted from `self.idrac_samples[-1]`
(`power.py:307-313`), and DPDK info from `self.samples[-1]` (`network.py:207-208`).

One sampling-alignment artefact worth flagging: iDRAC is polled every 5th sample
(`power.py:234`) but its timestamps are reconstructed by striding the CPU timestamp
list (`power.py:300`), which assumes the two cadences stayed in phase.

### 4g. Per-thread CPU: duty cycle

`ThreadCPUCollector.collect_sample()` runs `pidstat -t -p <pid> 1 1`
(`e7b42e1:collectors/process.py:51`), which itself blocks ~1 s, and then
`base.py:31` sleeps a further 1 s. Per-thread CPU is therefore measured over
roughly **half** of wall-clock time, in ~1 s bursts separated by ~1 s blind gaps.
For a DU with 500 µs deadlines and periodic slot processing, anything periodic can
alias. The agent reads `utime+stime` from `/proc/<pid>/task/<tid>/stat` at both
window edges and divides by the measured `dt`
(`1a463ad:agent/collectors/threads.py:126-134`), covering the window continuously.

*(The agent's own loop is near-contiguous but not perfectly gap-free: consecutive
windows are separated by roughly one snapshot duration — on the order of 1 % of a
1 s interval. The values themselves are unbiased; only coverage is marginally
incomplete.)*

## Axis 5 — Provenance and reproducibility

| | Agent (`1a463ad`) | Sideloader (`e7b42e1`) |
|---|---|---|
| Run identity | `<UTC>-<label>-<uuid6>` `agent/core/run.py:84-87` | None |
| Manifest | `manifest.json`: node facts, cmdline, topology, isolated set, idle states, cpufreq, hugepages, `ptp4l`/`phc2sys` argv, `perf_event_paranoid` `agent/collectors/topology.py:100-121` | None |
| Workload config archived | `gnb-config.yml` copied per run; loud warning if absent `agent/main.py:203,223-225` | None |
| Collector availability recorded | Active **and** skipped-with-reason in manifest `agent/main.py:216-222` | Not recorded |
| Time base for correlation | Monotonic offset from `t0` `agent/core/run.py:37-38`, never wall clock | `time.time()` wall clock `collectors/base.py:24` |
| Persistence | Append-only CSV + `summary.json` incl. sampler errors `agent/main.py:247` | HTTP response only |
| State verification | Abort-on-mismatch before capture `sripts/capture.sh:72-102` | None |
| Config drift detection | iptables + route hashes vs first-run baseline `agent/collectors/health.py:187-198` | RT report at registration only `utils/registration.py:40-63` |

The manifest exists for a documented reason: two deployments differed by 20.83 W
and 10.71 W over the same baseline, and the cause was only recoverable because the
rendered config was archived — deployment C had picked up a stale `gnb-config.yml`
with a different TDD pattern (`1a463ad:agent/core/run.py:3-12`,
`docs/findings.md:41`, R4). The sideloader's outputs cannot be reconstructed after
the fact: nothing records which kernel, which isolation, which gNB build, or even
which node produced a given JSON body.

## Axis 6 — Overhead and intrusiveness

| | Agent | Sideloader |
|---|---|---|
| Processes spawned per sample | 0 for `/proc`+`/sys`+RAPL+threads; 1 `perf` for optional PMU `agent/collectors/perf.py:63-67`, 3 for uncore `uncore.py:174,180,189` | 1 shell + 1–2 execs **per datum** `utils/nsenter.py:8,20` |
| Thread sampling cost | `open`/`read` per TID; `Cpus_allowed_list` cached after first read `agent/collectors/threads.py:104-111` | 1 `nsenter` + `pidstat` per sample `process.py:51` |
| Network sampling cost | n/a | 8 `nsenter` per interface + VF probe + DPDK scan `network.py:36,46,80` |
| Pod privilege | `runAsUser: 0` + 3 capabilities `deploy/daemonset.yaml:29-35` | `privileged: true` `Charts/templates/deployment.yaml:40` |
| Sink cost growth | Open once, append, flush; explicitly avoids load-and-rewrite `agent/sinks/filesink.py:8,50-63` | In-memory accumulation, returned once |
| Health-check cost | ~40 ms per 120 s, documented `agent/collectors/health.py:19-20` | n/a |

The agent's architecture document states the `hostPID`-over-`nsenter` decision
explicitly and attributes ~80 `fork`+`exec` per sample to the predecessor
(`1a463ad:docs/architecture.md:49-55`). That figure is consistent with the code:
`_read_interface_stats` alone issues 8 `nsenter` calls per interface
(`e7b42e1:collectors/network.py:35-40`).

**PMU contention is a real shared-resource risk**, and the agent's own tooling
acknowledges it: for OAI runs `capture.sh` disables both `perf` and `uncore`
collectors because "OAI monopolises the PMU with its own `perf stat`"
(`1a463ad:sripts/capture.sh:53-54`). Running both tools simultaneously on one node
would contend for the same counters — the sideloader also invokes `perf stat` and
`perf sched record` (`e7b42e1:collectors/process.py:198,238`).

## Axis 7 — Output and standards exposure

| | Agent (`1a463ad`) | Sideloader (`e7b42e1`) |
|---|---|---|
| Primary sink | Append-only CSV per run, declared authoritative `agent/sinks/filesink.py:1-8` | JSON HTTP response |
| Tables / schemas | 10 declared schemas: `cores`, `power`, `threads`, `perf`, `redfish`, `cpufreq`, `thermal`, `freq_delivered`, `cstate_hw`, `membw_socket` `filesink.py:13-36` | Ad-hoc per endpoint |
| Dashboards | InfluxDB line protocol via off-node shipper: `ocloud_power`, `ocloud_cpu`, `ocloud_perf`, `ocloud_freq`, `ocloud_cstate`, `ocloud_membw`, `ocloud_thermal` `influxDB/influx.py:127-181` | None |
| Standards exposure | PM Dictionary (proposed) `pm-dictionary/ocloud-du-pm-dictionary.json`; O2 `InfrastructurePerformance` data-model skeleton `o2/measurement_job.py:14-52`; ICS with declared deviations `docs/ics.md:39-46` | None |
| Suspect-data signalling | `isSuspect` in the O2 record model `o2/measurement_job.py:41`; `idle_stale`/`wrapped` in CSV | None |

The agent's standards work is honest about its own status: the O2 directory is
labelled a skeleton not wired to `pti-o2`, with a four-step verify-before-build
checklist (`1a463ad:o2/README.md:7-24`), and the ICS declares six deviations
including FILE-only delivery and a locally authored PM dictionary
(`docs/ics.md:39-46`). Its findings ledger argues the O2 report-format chain never
closes (`docs/findings.md:52`, S3). **UNVERIFIED:** no code in either repo
implements a live O2 endpoint or writes to a real O2 service; the O2 module
constructs dictionaries only.

The InfluxDB shipper's topology note — `joule` cannot reach InfluxDB, so `galileo`
rsyncs and ships (`1a463ad:influxDB/influx.py:4-9`) — mirrors the Redfish
constraint (the node cannot route to its own BMC, `docs/findings.md:18`, F9).
Both are handled by moving the collector off-node and joining on `run_id`, which
is only possible *because* runs have identity.

---

## Why the agent is more precise (specifically on energy and CPU attribution)

Restated as a ranked list, each grounded in code and, where possible, quantified:

1. **The window is measured, not assumed.** `dt` is midpoint-to-midpoint from a
   monotonic clock (`1a463ad:agent/core/sampler.py:62`) and every rate divides by
   it. The sideloader divides by a constant 1.0 (`e7b42e1:collectors/power.py:220`),
   biasing watts by `+100 × T_collect` % — measured at **+0.73 %** for power and
   **+13 % to +42 %** for network throughput depending on interface count.
2. **No priming sample in the average.** Each agent loop iteration emits exactly
   one differenced sample (`sampler.py:50-66`). The sideloader records a `0.0` W
   first sample (`power.py:226,245`), producing a *duration-dependent* net error of
   **−19.4 % / −9.3 % / −2.6 % / −0.95 %** at 5/10/30/60 samples — verified by
   running the canonical code against a 100 W synthetic source.
3. **RAPL domains keyed by directory, not name** (`agent/collectors/rapl.py:63`
   vs `collectors/power.py:74-75`), so both sockets' DRAM survive instead of one
   silently overwriting the other.
4. **Counter wrap corrected from `max_energy_range_uj`, or the sample is dropped**
   (`rapl.py:106-112`) — never guessed, never emitted as a negative watt.
5. **Stale idle counters are detected and refused** (`cpuidle.py:84-91`), with the
   flag propagated into the CSV schema, the pandas loader and the InfluxDB shipper
   so downstream code cannot average a non-measurement.
6. **All idle states counted**, not `100 − C1%` (`cpuidle.py:77-83`) — a 60-point
   error on the test's input.
7. **Two independent paths for the same quantity.** `/proc/stat` (ratio-based,
   window-immune) cross-checks `cpuidle` (absolute, window-sensitive), and the
   source states which to disbelieve on disagreement
   (`agent/collectors/procstat.py:6-8`). Hardware C-state counters cross-check the
   sysfs ones (`uncore.py:12-15`).
8. **Occupancy is decomposed, not conflated with utilisation.** IPC/MPKI
   (`perf.py:80-85`), delivered vs requested frequency (`uncore.py:174-177` vs
   `cpufreq.py:85`), and hardware C-states let "100 % busy" be distinguished from
   "100 % useful" — the central question for a poll-mode DU.
9. **Continuous per-thread coverage** rather than ~50 % duty cycle
   (`threads.py:126-134` vs `process.py:51` + `base.py:31`).
10. **Correlation on monotonic offset, not wall clock** (`agent/core/run.py:37-38`),
    so a PTP step or `phc2sys` `-O` change cannot corrupt intra-run alignment.

These advantages are confined to energy and CPU attribution. They say nothing
about throughput, PTP or network state, where the agent collects less or nothing.

---

## Where the sideloader is better, simpler, or collects more

Stated plainly, not as balance for its own sake:

- **Throughput.** `/sys/class/net/*/statistics` → Mbps and pps per interface
  (`e7b42e1:collectors/network.py:24-40,128`). The agent cannot measure this, yet
  its own findings quote `ether_tx=882.08 Mbps` as evidence
  (`1a463ad:docs/findings.md:40`). For an energy-efficiency KPI of bits per joule,
  the sideloader supplies the numerator and the agent the denominator.
- **SR-IOV and DPDK inventory.** Per-VF statistics (`network.py:43-73`) and
  `vfio-pci` bindings with IOMMU group and vendor/device IDs (`network.py:75-106`).
  The agent records only the NUMA node of a configured PCI address
  (`1a463ad:agent/collectors/numa.py:129-140`).
- **Live PTP.** Offset from master, mean path delay, grandmaster identity and
  clock class, port state, and a graded sync-quality verdict
  (`e7b42e1:collectors/ptp.py:16-32`, `actions/ptp_actions.py:44-107,202-231`).
  The agent archives `ptp4l` argv statically (`topology.py:85-98`) and added a
  120 s health check (`health.py:73-106`), but does not sample offset as a
  timeseries. For a 7.2x fronthaul this is a first-class signal.
- **Fault injection and stress.** `stress-ng` CPU/VM/cache/hugepage load, VLAN
  corruption, link-down, PTP service stop (`e7b42e1:actions/`). This enables
  causal robustness testing the agent explicitly forgoes
  (`1a463ad:tools/run_campaign.sh:7-8`).
- **Broader node surface.** Disk I/O, memory and hugepages as timeseries, OOM
  events, IRQ affinity, RT scheduling class, `perf sched` latency — none of which
  the agent collects.
- **Operational simplicity.** No run lifecycle, no manifest, no persistent state:
  one HTTP call returns a complete answer. For interactive triage this is a real
  advantage, and it is why the endpoint surface is browsable.
- **Auto-registration.** The pod finds and registers with the r-App, including an
  RT-configuration report, with retry (`utils/registration.py:66-120`). The agent
  must be pointed at manually.
- **Dynamic RAPL discovery.** Enumerates up to 8 sockets × 8 subdomains
  (`power.py:44-89`) rather than relying on directory listing; more tolerant of
  unusual topologies, notwithstanding the name-keying flaw.
- **Timeseries retention is on by default** for CPU, memory, power and threads
  (`app.py:53,94,258`), so callers get the distribution, not just min/max/avg.

---

## Defects found (both repos)

Reported symmetrically. Each was checked against the repo's canonical branch.

### `nino-sideloader-service` @ `e7b42e1`

| # | Defect | Evidence | On `origin/revised`? |
|---|---|---|---|
| S1 | RAPL keyed by `name`; socket 0 DRAM lost | `collectors/power.py:74-75` | Not fixed |
| S2 | No RAPL wrap handling; negative watts possible | `collectors/power.py:219` | Not fixed |
| S3 | Window assumed = 1.000 s; rates biased `+100×T_collect` % | `collectors/power.py:220`, `collectors/base.py:31` | Not fixed |
| S4 | `0.0` W priming sample included in average; −9.3 % at default duration | `collectors/power.py:226,245` | Not fixed |
| S5 | `/power/ipmi` imports `IPMIPowerCollector`, which does not exist — `power.py` defines only `PowerCollector`; endpoint raises on every call | `app.py:276-277` vs `collectors/power.py:11` | **Not fixed** (verified present on both branches) |
| S6 | `pidstat` parsed by fixed column index; assumes a 12-hour AM/PM timestamp. Under the C/POSIX locale a data row has 11 tokens, so `parts[4]` is `%usr` (never `"-"`, defeating the guard at `:77`) and `parts[10]` is the command name, so `int()` raises and **every thread row is skipped** → `"no samples collected"`. The image sets no `LANG` (`Dockerfile`), so containers default to C. | `collectors/process.py:71,75-81`; verified against `pidstat` output under `LC_ALL=C` | **FIXED on `revised`** (`f6aa6ea:collectors/process.py:80-81` uses `parts[8]`/`parts[9]`) |
| S7 | `_discover_pid` does not cache the single-PID case, re-running `pgrep` under `nsenter` every sample | `collectors/process.py:37-38` (returns before `:42` sets `cached_pid`) | Not fixed |
| S8 | iDRAC timestamps reconstructed by striding the CPU timestamp list, assuming cadences stay in phase | `collectors/power.py:300` | Not fixed |
| S9 | `run_cmd` uses a bare `except:` and returns `None`, so a failed read is indistinguishable from a zero/absent value | `utils/nsenter.py:14` | Not fixed |
| S10 | `debug=True` in production entrypoint | `app.py:485` | Not fixed |

Per the standing instruction, S6 is reported as a canonical-branch defect but is
**already corrected on `origin/revised`** and should not be read as an unaddressed
design flaw. All others are present on both branches.

### `ocloud-telemetry-agent`

| # | Defect | Evidence |
|---|---|---|
| A1 | **Local working tree is not runnable.** `agent/main.py` imports `collectors.cpufreq`, `.numa`, `.uncore`, `.health`, none of which exist at `fb7665f`. `python3 -m agent.main` fails with `ModuleNotFoundError: No module named 'agent.collectors.cpufreq'`. Fixed in the sense that all four exist at `1a463ad`. | `fb7665f:agent/main.py:19,21,28` vs `git ls-files` |
| A2 | **Stale test at `fb7665f`.** `test_imc_socket_sum` imports `agent.collectors.uncore` and tests a sysfs-`cpumask` IMC→socket map. That method was abandoned: `1a463ad:agent/collectors/uncore.py:87-89` records that every IMC reports `cpumask 0-1` (the reader CPU, not the socket) and switches to `perf --per-node`. The test suite exits 1. | `fb7665f:tests/test_correctness.py:126-159` |
| A3 | `RedfishCollector._parse_subsystem` assigns `watts` from `Members@odata.count` — a count of power supplies, not a wattage — and the code's own `note` admits it must drill into `/Metrics`. If a BMC exposes only `PowerSubsystem`, `watts` is silently a device count. | `1a463ad:agent/collectors/redfish.py:94-100` |
| A4 | `GET /snapshot` constructs a `Sampler`, `join(timeout=6)`, then calls `stop()` *after* the join — if the sampler is still running it is not reliably halted before the response returns. | `1a463ad:agent/api/rest.py:58-61` |
| A5 | `perf` and `uncore` each spawn their own `perf stat -- sleep W` per sample; at `SAMPLE_INTERVAL=1.0` with `PERF_WINDOW=1.0` and `UNCORE_WINDOW=1.0` (`deploy/daemonset.yaml:40,50,56`) the sampler's effective period is materially longer than 1 s. Correctness is preserved (each `dt` is measured) but the nominal rate is not achieved. | `1a463ad:agent/core/sampler.py:74-85` |

Credit where due on secret handling: the agent redacts the Redfish password from
the archived config (`1a463ad:agent/config.py:53-54`) and takes it from the
environment rather than argv, noting argv is world-readable in `ps`
(`1a463ad:tools/redfish_probe.py:11`). The sideloader accepts `idrac_pass` in a
POST body (`e7b42e1:app.py:252`) and echoes no secrets, but does not redact.

---

## Limitations and threats to validity

### `ocloud-telemetry-agent`

- **Two-revision problem.** The working tree (`fb7665f`) and the canonical branch
  (`1a463ad`) disagree by 24 files and +3665 lines. Anyone reading the checkout
  sees a non-runnable subset. This report judges `1a463ad`.
- **Findings are single-node.** Every quantitative result is from `joule`
  (`1a463ad:docs/findings.md:3`). `intel_idle.max_cstate=0`, no PP0/psys RAPL
  domain, mitigations off (F1/F3/F12) — the correctness rules generalise, the
  numbers do not.
- **`perf`-dependent metrics are conditional.** IPC, MPKI, memory bandwidth,
  delivered frequency and hardware C-states all require `CAP_PERFMON` or
  `paranoid ≤ 0` (`agent/collectors/perf.py:43-46`) and are disabled wholesale for
  OAI runs (`sripts/capture.sh:53-54`), so the OCUDU-vs-OAI comparison is *not*
  on identical instrumentation despite the README's framing.
- **`STALE_RATIO = 0.93` is empirically tuned** to one platform
  (`agent/collectors/cpuidle.py:22-23`); a core legitimately 93 %+ idle is
  indistinguishable from a frozen counter and is discarded, biasing the retained
  population toward busier cores.
- **Redfish is off-node and joined by `run_id`** (`docs/architecture.md:42`), so
  platform power alignment depends on two clocks agreeing to within a sample.
- **Sampling is near-contiguous, not gap-free** (~1 % of wall time between windows
  at `interval=1`).
- **O2 exposure is unimplemented.** Data-model skeleton only (`o2/README.md:7`).
- **UNVERIFIED:** no run outputs, CSVs or manifests are present in either
  checkout, so the documented results (R1–R7) could not be re-derived from data —
  only the code paths that would produce them were checked.

### `nino-sideloader-service`

- **No provenance whatsoever.** No run ID, manifest, node record or config
  archive. Results cannot be attributed to a system state after the fact — the
  precise failure the agent's manifest was built to prevent
  (`1a463ad:agent/core/run.py:3-12`).
- **Quantified power error at default settings:** −9.3 %, duration-dependent
  (§4b). Cross-duration comparisons are not sound.
- **DRAM under-counted by one socket** (S1), so `total_cpu_dram_watts` is
  structurally low on any dual-socket node.
- **`duration` is a sample count, not seconds** (`collectors/base.py:23`), and is
  reported as `"duration"` in every response (`e.g. power.py:263`), which invites
  misreading.
- **Wall-clock timestamps** (`base.py:24`) are vulnerable to PTP steps on a node
  whose clock is actively disciplined — the same node whose PTP it monitors.
- **Blocking synchronous endpoints:** a `duration=60` request holds a Flask worker
  for ≥60 s; `debug=True` (`app.py:485`) implies the default single-threaded
  server.
- **Measurement overhead is load-bearing.** Hundreds of `fork`+`exec` per sample
  on the measured node perturbs the thing being measured — acute when the metric
  is per-core CPU on isolated cores.
- **`nsenter` results are unvalidated:** `run_cmd` swallows all exceptions and
  returns `None` (`utils/nsenter.py:14`), which callers treat as "absent".
- **Two divergent branches** with no clear successor relationship: `revised`
  (`f6aa6ea`) fixes the `pidstat` parse but drops `LICENSE`/`NOTICE` and never
  received the relicensing commit.
- **UNVERIFIED:** the r-App counterpart is not in scope, so the registration
  contract (`utils/registration.py:80-89`) and whether any consumer aggregates
  these JSON bodies could not be checked.

---

## Conclusion

These are complementary instruments, not competing ones, and the comparison is
only fair when read that way.

`ocloud-telemetry-agent` is a **metrology-grade instrument for a single question**:
what a Split 7.2x O-DU costs in joules, and whether scheduler-visible occupancy is
a valid proxy for the work it is doing. On that axis it is materially more precise,
and for reasons that are visible in the code rather than asserted: the window is
measured rather than assumed, RAPL domains are keyed so neither socket is lost,
counter wrap is corrected or the sample is dropped, stale tickless-core counters
are refused rather than averaged, and occupancy is decomposed against IPC, MPKI,
delivered frequency and hardware C-states. Against the canonical sideloader code
the difference is quantifiable: −9.3 % on power at default settings, growing to
−19.4 % at short durations. Its run manifest, config archiving and abort-on-mismatch
state verification make a result defensible months later, which is what a thesis or
a conformance claim requires.

`nino-sideloader-service` is the **better tool for a genuinely different job**. It
is the only one of the two that measures throughput — without which an energy
figure yields no bits-per-joule KPI at all. It is the only one that samples PTP
offset and grandmaster state as a timeseries, which for a 7.2x fronthaul with
500 µs deadlines is a first-class correctness signal, not a nice-to-have. It alone
enumerates SR-IOV VFs and DPDK/vfio bindings, injects faults and stress to test
robustness causally, and registers itself with the r-App so an operator does not
have to wire it up. Its breadth across memory, disk, IRQ and scheduler latency
makes it the right instrument for triage, and its `/proc/stat` CPU percentages are
mathematically immune to the window bug that damages its watts — so its CPU data is
sound even where its energy data is not.

The honest summary is that each is weakest exactly where the other is strongest.
The agent cannot see the network; the sideloader cannot defend a joule. The
strongest configuration is both, on separate nodes or separate windows to avoid
PMU contention (`1a463ad:sripts/capture.sh:53-54`), joined on a shared run
identifier — the pattern the agent already uses for off-node Redfish and InfluxDB.
Two changes would make that join trustworthy: give the sideloader a run identity
and manifest, and fix the four power-path defects (S1–S4), of which S3 and S4 are
each a handful of lines.
