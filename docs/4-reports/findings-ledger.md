# Findings ledger

> This ledger holds platform facts (F), method rules (M), early results (R), standards findings (S) and health notes (H). The energy campaign results are in [findings.md](findings.md). Both files use F numbers: they are separate lists.

Measured on **joule** (StarlingX 24.09, kernel 6.6.0-1-rt-amd64, dual-socket
Xeon) unless noted. Each row is evidence, not inference.

## Platform facts

| # | Finding | Evidence |
|---|---|---|
| F1 | `intel_idle.max_cstate=0`; only **POLL** and **C1** exist. No C6. | `/proc/cmdline`, `cpuidle/state*/name` |
| F21 | **kepler, 2026-12-18:** the same idle states as joule (F1, F16). Driver `acpi_idle` with only **POLL** and **C1** on all 32 CPUs. No C3 or C6, so a core is in C0 (running) or C1. joule: the same driver and states on all 32 CPUs (V, 2026-12-18). | `cpuidle/current_driver`, `cpuidle/state*/name` on both nodes (Ravi) |
| F2 | `intel_pstate=none` on cmdline, but `scaling_driver=intel_cpufreq`, governor `performance`, `scaling_setspeed` present. Something re-enabled it (StarlingX ships `host-cpu-max-frequency-modify`). | `cpu0/cpufreq/*` |
| F3 | RAPL exposes `package-0`, `package-1`, `dram`×2. **No `core` (PP0), no `uncore`, no `psys`.** | `ls /sys/class/powercap` |
| F4 | `max_energy_range_uj = 262143328850` (≈2^38), not 2^32. | sysfs |
| F5 | `energy_uj` is 0400 root:root (CVE-2020-8694). | permission denied as non-root |
| F6 | `perf_event_paranoid = 2` → per-CPU events blocked without CAP_PERFMON. | `/proc/sys/kernel/...` |
| F7 | Clock is **UTC**: `phc2sys -O -37 -w`, PHC−REALTIME = **36.99 s**, `currentUtcOffset 37`, `currentUtcOffsetValid 1`, `ptpTimescale 1`, `timeSource 0x20` (GNSS), `master_offset -3` ns. | `pmc -d 24`, bracketed `date` |
| F8 | StarlingX declares `cmdline_opts=-a -r -r` but the running phc2sys is `-s enp202s0f0 -c CLOCK_REALTIME -O -37 -w`. Config drift; both yield UTC. | `system ptp-instance-show`, `ps` |
| F9 | joule cannot route to its own BMC. 192.168.8.78 → HTTP 200. | `ping`, `curl -w %{http_code}` |
| F10 | gNB is confined to **socket 1** (all isolated CPUs are odd; all odd CPUs are NODE 1). package-0 is a free control group. | `lscpu -e`, `/sys/.../isolated` |
| F11 | `nproc` returns **5** of 32 (`kthread_cpus=0-1,4,8,12` confines the shell). | `nproc` vs `ls -d cpu[0-9]*` |
| F12 | Mitigations off: `nopti nospectre_v1 nospectre_v2`. Materially affects IPC. | `/proc/cmdline` |

## Measurement-method findings

| # | Finding |
|---|---|
| M1 | **cpuidle `time` counters go stale.** They advance only on state *exit*. A deeply idle core (nohz_full + rcu_nocbs) leaves them quantised: exactly `28.000s` / `32.000s` across unrelated cores, sometimes exceeding the wall-clock window (negative "busy"). Confirmed on 3 independent runs. → `STALE_RATIO` guard. |
| M2 | **All idle states count.** `busy = 100 − C1%` counts POLL as work. |
| M3 | **The window must be measured**, midpoint-to-midpoint. `sleep 10` + two 32-core read loops = ~10.35 s. |
| M4 | **RAPL must be keyed by sysfs dir.** `dram` appears twice; keying by `name` loses socket 0. |
| M5 | **`/proc/stat` is not namespaced** → host-wide from inside a container, no hostPID needed for it. Self-normalising, so immune to M3. Use it to cross-check cpuidle. |
| M6 | **DPDK lcore placement is not reproducible.** `--lcores (0-13)@(3,5,...)` is *group* syntax: one shared mask across all 14 lcores, no 1:1 pinning. Hot pair moved cpu13/25 → cpu5/17 between deployments. Fix: `--lcores 0@3,1@5,...`. |

## Results

| # | Result |
|---|---|
| R1 | **Idle node floor: package-1 = 66.275 W** (6 runs, 66.218 to 66.364). package-0 = 64.15 W. Packages total ≈ 130.4 W. |
| R2 | **DU static cost, deployment B: +20.83 W** (87.104 / 87.109 W, two runs). 14 EAL lcores active, mean 26.4%. |
| R3 | **DU static cost, deployment C: +10.71 W** (76.993 / 76.984 W). Only 2 lcores active (cpu5 52.8%, cpu17 39.0%); the other 12 stale-idle. Cell verified up: `nof_prbs=273`, `ether_tx=882.08 Mbps`. |
| R4 | B and C ran **different cell configs** (C picked up a stale `gnb-config.yml` from hostPath after the o1-adapter timed out: `dl_ul_tx_period: 10 / 7 / 2`, not the intended DDDSU 5/3/1). **This is why every run archives its rendered config.** |
| R5 | **package-0 never moves** (64.15 → 64.31 W) across all states. Control group intact; rules out drift/thermal/background load. |
| R6 | **The OFH does not busy-poll.** Two hot cores; the rest ≤24% or idle. Nothing near 100%, in either deployment. |
| R7 | cpu9 (isolated but absent from `--lcores`) stays idle while all EAL cores light up. Instrument validation. |

## Standards findings

| # | Finding |
|---|---|
| S1 | **ES TR Use Case 3 is unimplementable on a conformant O-DU node.** UC3 selects per-NF between C6 and C1; F1 shows no C6 exists. The Low-Latency profile an O-DU *requires* forecloses the choice UC3 says the O-Cloud should offer. UC3 §5.3.3.2 also states "no measurement data required", yet C-state residency is the only thing that proves the config took effect. |
| S2 | **ES TR Table 6.2-2 names EC_node,core** as the metric for CPU-bound workloads. F3: server-class Xeons do not expose PP0. The TR recommends an unavailable counter. |
| S3 | **The report format chain never closes.** O2IMS TS §3.7 specifies PM job/subscription lifecycle but §3.7.6.2.5 leaves notification/file/stream formats unspecified; §3.7.5 says the API specifies no notifications while `NOTIFICATION` is a mandatory delivery enum. O-Cloud IM defers content to a WG10 `PerformanceMeasureDictionary`; ES TR §6.2.2.1 says the dictionary is *vendor-provided*. Two conformant O-Clouds can emit mutually unintelligible reports. |
| S4 | **ES TR §6.2.2.2 explicitly does not address exposing EC_node,* over O2.** The TR defines the metrics; the TS defines the pipe; nothing connects them. |
| S5 | **O-RAN cites the DPDK PMD polling problem on the control side** (ES TR ref [5], Intel "User Wait Instructions Power Saving for DPDK PMD Polling Workloads"; §4.2.2.2.2 waitpkg / C0.1 / C0.2) while specifying **CPU Time** as the power-estimation input on the measurement side (Table 6.3-2). |
| S6 | **TS 28.554 §6.7.3.1.4** estimates NF energy as node energy × (NF mean vCPU usage ÷ Σ all NFs' mean vCPU usage). Under co-location a workload with constant vCPU usage has a *falling* share as neighbours get busier. Single-NF case is degenerate (ratio = 1). |
| S7 | `O2ims_InfrastructurePerformance` is fully specified (TS §3.7, API v2.2.0, all resources M) and **not implemented** by StarlingX `oran-o2 24.09-25`, which ships Inventory + Monitoring(alarms) only. |
| S8 | ES TR §6.5.2 expects the SMO to compute EE = Perf/EC from O-Cloud measurements and flags WG10 collaboration, i.e. the **O1 (data volume) ↔ O2 (energy) join is acknowledged but unspecified**. |

## Retracted

Claims made during investigation and **disproven by measurement**. Kept so they
are not re-derived.

| Claim | Status |
|---|---|
| "DPDK O-DU busy-polls → occupancy saturates at 100%" | **Disproven.** R6: 26.4% mean, two deployments. |
| "CLOCK_REALTIME is TAI, 37 s skew" | **Disproven.** F7: `-O -37`, measured 36.99 s. |
| "The `-O` change is causing `rx_total=0`" | **Unsupported.** No evidence of an epoch change. |
| "Kepler is structurally blind to load" | **Unproven.** ES TR Annex A.1 says bare-metal Kepler counts *instructions*, not CPU time. Must be measured. |
| "`intel_pstate=none` means no P-state driver → UC2 unimplementable" | **Wrong.** F2. |

## Added 2026-07-18 (frequency / thermal / uncore)

| # | Finding | Evidence |
|---|---|---|
| F13 | Fronthaul VF `0000:ca:01.3` is on **NUMA node 1**, same socket as the isolated (odd) cores. Fronthaul path is NUMA-aligned; no forced UPI crossing for FH traffic. | `cat /sys/bus/pci/devices/0000:ca:01.3/numa_node` = 1 |
| F14 | **RETRACTED.** Earlier claim "uncore PMU absent" was a wrong event *name* (`uncore_upi`, correct: `uncore_upi_0`). joule exposes the full fabric: `uncore_imc_0..15`, `uncore_upi_0..2`, `uncore_cha_0..15`, `uncore_pcu`, `uncore_m3upi_*`. | `perf list`, `ls /sys/devices \| grep uncore` |
| F15 | `scaling_cur_freq` = requested P-state, not delivered. Delivered ratio = `msr/aperf/ ÷ msr/mperf/`; measured 1.48 at one instant. Both readable. Recorded so the sweep's energy comparison can be shown free of thermal throttling. | `perf stat -e msr/aperf/,msr/mperf/,msr/tsc/` |
| F16 | **Hardware C-state counters exist and validate the stale-sysfs finding (M1).** `cstate_core/c1-residency`, `/c6-residency` readable per-core. cpu5: c1=22316784, **c6=0**: C6 genuinely never entered, confirming F1 from an independent counter path. | `perf stat -e cstate_core/... -C 5` |
| F17 | **Memory bandwidth is per-socket via `perf --per-node`.** The sysfs `cpumask` does NOT give the socket -- all 12 IMCs report `cpumask 0-1` (it names the *reader* CPU, not the IMC's socket). `perf stat -a --per-node` uses perf's own authoritative IMC->node map. Measured idle-with-gNB: N0 (idle socket) ~200 MiB read, N1 (gNB socket) ~294 MiB read. | `perf stat -x , -a --per-node -e uncore_imc/cas_count_read/` |
| F18 | UPI cross-socket traffic is countable (`uncore_upi_0`, nonzero+varying) but **deferred**: VF is NUMA-aligned so cross-socket pressure may be minor; confirm it matters under load first. | `perf stat -e uncore_upi_0/event=0x2,umask=0x0f/` |
| F19 | AVX-512 frequency-clipping counter exists (`uncore_pcu`), reads **0 at idle**. Probe-only until nonzero under the sweep. | `perf stat -e uncore_pcu/event=0x74/` = 0 |
| F20 | perf runs unprivileged but userspace-only (`:u`) at `perf_event_paranoid=2`. Full counters need CAP_PERFMON (the DaemonSet has it) or root. | `perf stat -e instructions` shows `instructions:u` |

## Hardware validation (2026-07-18, full agent on joule)

First run of the complete 10-collector agent on real hardware. gNB was up (28h),
so this is a gNB-idle capture, not baseline A. All values reproducible across 6
samples.

| Metric | Value | Note |
|---|---|---|
| package-1 (gNB socket) | **76.93 W** | matches deployment C (76.99 W) to 0.06 W |
| package-0 (control) | 64.62 W | idle socket, unchanged |
| delivered freq ratio | **1.4762**, steady | aperf/mperf; throttle baseline for the sweep |
| C6 residency | **0** everywhere | F16 confirmed on hardware: C6 never entered |
| C1 residency | ~25.3e9 cyc/window | cores park in C1 |
| mem BW socket 1 (gNB) | ~294 MiB read / 226 write | via --per-node (F17 fix) |
| mem BW socket 0 (idle) | ~200 MiB read / 90 write | control |
| IPC | **0.61** | low at idle (poll spinning); expect rise under load |
| MPKI | 0.70 | cache-miss rate baseline |

The IPC-rises-while-occupancy-stays-flat prediction now has its idle anchor.

## Capture-framework detection (2026-07-18)

| # | Finding | Evidence |
|---|---|---|
| D1 | gNB metrics port **8001 not reachable from host** (pod netns only). ESTAB `:8001` connections are StarlingX pmond/collectd, unrelated. | `ss -tlnp \| grep 8001` empty; curl times out |
| D2 | **No host metrics log file.** gNB metrics go to pod stdout; `nof_ues` read via `kubectl logs`, or host log if METRICS_LOG is set. | `ls /mnt/debugging-logs/*.log` empty |
| D3 | **gNB liveness = pod Running AND pgrep gnb.** Pod-alone reads Running during the O1-timeout restart loop. Disagreement = restart-loop signal; framework reports rather than mislabels. | classifier design |
| D4 | **iperf is r-App-driven only.** Framework never generates traffic; detects iperf3 and labels C. Keeps the agent observational / RAN-agnostic. | design decision |

## Detection correction (2026-07-18, cont.)

| # | Finding | Evidence |
|---|---|---|
| D5 | **Workload on joule, orchestration on the KVM.** `kubectl` on joule sees no pod (`default` ns, wrong context); the same pod is `3/3 Running 30h` from the KVM. The gNB PROCESS runs on joule: `pgrep -ax gnb` → `212895 gnb -c /tmp/gnb-config.yml`, alongside o1_adapter and entrypoint scripts. | `pgrep -ax gnb` on joule; `kubectl get pod` on KVM |
| D6 | **Liveness must be pgrep-primary.** kubectl absence on the workload node is normal, not a fault. Classifier rewritten: process = ground truth; pod phase only enriches and only STOPs on an *explicit* bad phase (Running-but-no-process, or process-but-Failed). | classifier v2, 7 tests |
| D7 | **gNB tees stdout to a host file** (`<cwd>/<timestamp>/gnb.stdout`), so `nof_ues` is readable without kubectl. Classifier auto-discovers the newest `gnb.stdout`. | `pgrep -af` shows `tee -a ./20260717-120458/gnb.stdout` |

## Metrics-log path (2026-07-18)

| # | Finding |
|---|---|
| D8 | gNB stdout lives at `/var/rootdirs/mnt/debugging-logs/<timestamp>/gnb.stdout` (ostree prefixes `/var/rootdirs`). The `<timestamp>` dir is per-restart, so auto-discovery picks the NEWEST and requires it be modified within 2 min (`-mmin -2`), because 40+ stale files exist and must not drive classification. No config change needed: the existing `tee` is reused, no extra writer, no disk cost. |

## Health heartbeat (2026-07-19)

| # | Finding / decision |
|---|---|
| H1 | iptables backend is **nft** (`xtables-nft-multi`, `iptables-save v1.8.7`). `iptables-save` reads it fine. |
| H2 | PTP health thresholds taken from operator's joule guide: master_offset <100ns, gmPresent true, gmIdentity=e8c57a.fffe.9053e9 (OcNOS GM), state SLAVE, PHC<->REALTIME <100ns. |
| H3 | Health is **poll, not push**: agent exposes GET /health + a summary in /status; the r-App polls at its own cadence. Agent never needs the r-App address. Remember this when building the r-App. |
| H4 | Health runs on a **120s timer, off the sample loop** -> ~0.03% of one housekeeping core, zero cost to energy measurement. Not a gate; never fails a capture. |
| H5 | iptables/route use **baseline-on-first-run + report change** (N2/N3 not up yet, so "correct" ruleset unknown -- snapshot current, flag drift, refine later). |
