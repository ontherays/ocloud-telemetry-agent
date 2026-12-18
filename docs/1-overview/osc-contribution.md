# O-Cloud Energy Telemetry for a Split 7.2x O-DU
## Planning and Contribution Document for the O-RAN Software Community

**Submitted to:** OSC Technical Oversight Committee
**Projects addressed:** INF (Infrastructure / O-Cloud, `pti/o2`), Non-RT RIC (rApp), OAM, Integration & Testing
**Authors:** BMW Lab, Department of Electrical and Computer Engineering, National Taiwan University of Science and Technology (NTUST)
**Date:** 2026-09-04
**Supersedes:** the internal *Research Baseline and Planning Document*, which predates the measurement campaign (see §0.2)

> **Status of this file.** This is the OSC planning document of 2026-09-04. Only its punctuation and the `scripts/` folder name changed in the docs restructure of 2026-12-14. Sections 13 and 14 (contribution and roadmap) predate the decisions in [design.md](design.md) and the rounds in [plan.md](plan.md). Where they differ, design.md and plan.md apply.
>
> File names in the text are the names of 2026-09-04:
>
> | Name in this document | Location now |
> |---|---|
> | `finding.md` | [../4-reports/findings.md](../4-reports/findings.md) |
> | `docs/findings.md` | [../4-reports/findings-ledger.md](../4-reports/findings-ledger.md) |
> | `docs/ics.md` | [standards.md](standards.md), section 3 |
> | `docs/architecture.md`, `docs/BLUEPRINT.md` | [architecture.md](architecture.md) and [design.md](design.md) |
> | `docs/split-support-plan.md` | [design.md](design.md), [architecture.md](architecture.md) and [plan.md](plan.md), section 4 |
> | `o2/README.md` | [standards.md](standards.md), section 3, and [plan.md](plan.md), round R3 |
> | `influxDB/readme.md` | [../3-operations/influx-shipper.md](../3-operations/influx-shipper.md) |
> | `Installation and Running guide.md` | [../3-operations/run-a-measurement.md](../3-operations/run-a-measurement.md) and [../3-operations/influx-shipper.md](../3-operations/influx-shipper.md) |

---

## 0. How to read this document

### 0.1 Everything is tagged with its epistemic status

The previous planning document presented completed work as future work. This one
does not. Every claim in this document carries one of three tags, and the tag is
load-bearing:

| Tag | Meaning |
|---|---|
| **[M] MEASURED** | Produced by an instrument on real hardware, present in a run artefact or an analysis report in this repository, and traceable to a named file. |
| **[I] IMPLEMENTED** | Code exists, is unit-tested, and has been exercised, but has **not** produced a validated hardware measurement under that code path. |
| **[P] PLANNED** | Designed and specified; no code, or code that has not run. |
| **[U] UNVERIFIED** | Asserted somewhere (a slide, a summary, a conversation) but **not** substantiated by any artefact in this repository. Retained and flagged rather than quietly repeated. |

A number without a tag is a mistake. Please report it.

### 0.2 The four corrections applied to the prior planning document

1. **Completed work was presented as future work.** Restructured throughout into
   MEASURED / IMPLEMENTED / PLANNED (§4, §5, §11, §13).
2. **RQ2 was too narrow** ("is Kepler suitable?") and duplicated Bellal et al.
   Reframed in §3 as a claim about the *metric class*, not about one tool, and
   scoped down to exactly what our two instruments support (§3.3), because one of
   the two is not yet substantiated in this repository.
3. **Its §18 "Baseline A to D" conflicted with our actual convention.** Rewritten in
   §8 to the convention the capture scripts and the findings ledger actually use
   (A/B/C/D for monolithic, s0 to s3 for split), with every rung defined precisely.
4. **The CU+DU split dimension was absent entirely.** It is now §9, and it is the
   differentiator against the two closest pieces of related work (§5.4, §5.6).

### 0.3 The prior planning document itself could not be located

**[U]** The *Research Baseline and Planning Document* is referenced as
"attached/in repo" but is **not present** anywhere in `ocloud-telemetry-agent/`,
`nino-sideloader-service/`, `telemetry-analysis/`, or the author's Drive. The four
corrections above are therefore applied to the document as *described in the
request*, not as read. The closest surviving artefact is the 10-slide deck
`ocloud-telemetry-agent-slides` (Drive, 2026-09-02), which shares its framing and
is treated here as the proxy. **Ask of the committee: none. Ask of the author: see
Open Question 1.**

---

## 1. Executive summary

We built and ran an instrument that measures what a Split 7.2x O-DU actually costs
in joules on a conformant O-Cloud, and used it to test whether the CPU-utilisation
input that 3GPP TS 28.554 §6.7.3.1.4 and every CPU-keyed energy estimator depend on
is a valid proxy for that cost.

**It is not, and it fails differently on every implementation we measured.** [M]

- On **OAI**, two DPDK fronthaul threads sit at 100.0 % CPU in *every* loaded run
  from condition B (no UE, no traffic) through D-600M. Occupancy is pinned; energy
  moves by 5.4 W over the same span. Worse, mean per-active-core occupancy **falls**
  from 53.0 % to 42.4 % as offered load rises from 100 to 600 Mbit/s, because work
  spreads onto more cores: the Pearson correlation between mean per-core occupancy
  and package power is **−0.362**.
- On **OCUDU monolithic**, occupancy is not pinned (it rises 22.2 % → 37.3 %) but
  it rises **2.40× faster** than the dynamic package power it is supposed to
  predict.
- On **OCUDU CU+DU split**, the same ratio is **4.21×**, and 37.6 % of the
  package-level traffic energy relocates to the *other socket*, where no DU-socket
  measurement and no per-NF vCPU model can see it.

A CPU-keyed estimator, given the same node, would therefore under-read, over-read,
or mis-attribute, depending only on which vendor's O-DU is running.

We are asking the OSC to take three concrete artefacts (a PM Dictionary profile for
an O-Cloud node hosting a 7.2x O-DU, an ICS documenting six unavoidable deviations
from `O2ims_InfrastructurePerformance`, and a role-aware per-NF/per-socket energy
collector), and to consider one specification-level finding: **the O1↔O2 join that
the EE KPI requires is acknowledged by O-RAN and left unspecified**, and we have a
working two-tool instantiation of it. The full ask is §13.5.

---

## 2. Goal and gap

### 2.1 Goal

Produce **defensible per-socket and per-network-function energy ground truth** for a
Split 7.2x O-DU on a conformant O-Cloud, expose it through the standard O2 path
rather than a private dashboard, and use it to test the estimator that the
standards actually specify.

### 2.2 The gap, stated against measured evidence

| # | Gap | Our evidence |
|---|---|---|
| G1 | **3GPP TS 28.554 §6.7.3.1.4 estimates NF energy as node energy × (NF mean vCPU usage ÷ Σ all NFs' vCPU usage).** The input is scheduler-visible CPU time. | [M] §4: the input is a non-proportional and sometimes sign-inverted predictor of package power on all three deployments we measured. |
| G2 | **Every open tool converts RAPL through a model keyed on CPU usage** (Kepler, Scaphandre, powerstat, POET). | [M] §5: verified from each tool's own documentation. Our instrument reads RAPL directly and takes controlled differences instead. |
| G3 | **O-RAN ES TR Table 6.2-2 names `EC_node,core` as the metric for CPU-bound workloads.** | [M] `docs/findings.md` F3/S2: server-class Xeons expose no PP0 RAPL domain. The TR recommends a counter that does not exist on the target hardware. |
| G4 | **The O2 report-format chain never closes.** O2IMS TS §3.7 specifies the PM job lifecycle; §3.7.6.2.5 leaves notification/file/stream formats unspecified; the O-Cloud IM defers content to a WG10 dictionary; ES TR §6.2.2.1 says the dictionary is vendor-provided. | [M] `docs/findings.md` S3. Two conformant O-Clouds can emit mutually unintelligible reports. |
| G5 | **The O1(data volume) ↔ O2(energy) join required for the EE KPI is acknowledged but unspecified.** ES TR §6.5.2 expects the SMO to compute EE = Perf/EC and flags WG10 collaboration. | [M] `docs/findings.md` S8. §6 of this document is a working instantiation. |
| G6 | **Disaggregation moves energy across the measurement boundary.** No published O-RAN energy study we found measures a *same-node* CU+DU split with per-socket attribution. | [M] §9. TENORAN co-locates CU+DU behind Kepler; ONF/Rutgers put the CU on AWS. |

---

## 3. Research questions, restated against measured evidence

### RQ1: What does a Split 7.2x O-DU cost, decomposed?

*Can the energy of a running O-DU be decomposed into platform floor, NF static
cost, UE-attach cost, and traffic cost, with each term isolated by a controlled
difference rather than inferred from a model?*

**Status: [M] ANSWERED for three deployments.** §4.1 to §4.3. The decomposition is
stable across two independent campaigns and two RAN stacks. The dominant term is
the NF static cost (62 % of the total at 1 Gbit/s on OCUDU), the UE-attach cost is
indistinguishable from run-to-run noise on every stack measured, and the traffic
term is strongly sub-linear.

### RQ2: Is the CPU-usage metric class a valid energy proxy for a poll-mode O-DU?

**This replaces the prior document's "is Kepler suitable?", which was too narrow
and duplicated Bellal et al. (§5.5).** The question is not about one tool. Kepler,
Scaphandre, powerstat, POET and TS 28.554 §6.7.3.1.4 all take *the same input*
(scheduler-visible CPU time) and the question that matters to a standards body is
whether that input class is sound for this workload class.

*Restated:* **Is scheduler-visible CPU utilisation a proportional predictor of
package power for a Split 7.2x O-DU, and is the direction and magnitude of its
error implementation-independent?*

**Status: [M] ANSWERED: no, and no.** See §4.4. The honest form of the finding,
which is narrower than the framing we have used on slides, is in §3.3.

### RQ3: Where does the energy of a *disaggregated* gNB land, and can it be attributed?

*When the CU-UP is split from the DU on the same node, does the user-plane energy
relocate, and can a per-NF telemetry agent attribute it?*

**Status: [M] PARTIALLY ANSWERED: relocation measured, attribution not yet.**
The relocation is measured twice, independently (§9.1). The *attribution* (tying
socket-0 watts to the CU-UP **process** rather than to socket-0 placement) is
**[I] IMPLEMENTED but unvalidated**: the per-role collector exists and its unit
tests pass, but it has never run against a deployed split gNB (§11.2).

### RQ4: Can this be exposed conformantly over O2, and what breaks when you try?

*Can per-socket and per-role energy be carried over
`O2ims_InfrastructurePerformance`, and which clauses obstruct it?*

**Status: [M] for the gap analysis (eight findings, §7.2); [P] for the
implementation.** The O2 module is a data-model skeleton and is documented as such
in `o2/README.md`. Nothing in this repository writes to a live O2 service.

### 3.3 The precise form of the RQ2 claim, and one instrument we cannot yet stand behind

We have been describing RQ2 as *"the CPU-usage input is structurally load-invariant
for a poll-mode O-DU, and we have two independent instruments showing it."* That
framing is stronger than our artefacts support, in two specific ways. Both are
stated here rather than in a footnote.

**Instrument 1: CPU occupancy pinned by busy-poll. [M] MEASURED, but only for OAI.**
`fh_main_poll-13` (tid 443696, affinity `13`) and `fh_rx_bbdev-15` (tid 443697,
affinity `15`) read 99.9 to 100.2 % in *every* loaded run of the 2026-08-27 OAI ladder:
B, C, and D-100M through D-600M
(`telemetry-analysis/TELEMETRY_ANALYSIS.md` §3.5). That is genuine, textbook
load-invariance and it is measured. **But OCUDU does not do this.** No OCUDU thread
and no OCUDU core reaches 90 % in any of 26 monolithic and split runs; its busiest
core mean is 45.3 %. OCUDU's occupancy *rises* with load: it simply rises 2.40×
(monolithic) to 4.21× (split) faster than the watts it is meant to predict.

The claim our data supports is therefore:

> **Scheduler-visible CPU utilisation is not a proportional predictor of package
> power for a Split 7.2x O-DU, and the direction and magnitude of its error are
> implementation-dependent: pinned and load-invariant under DPDK busy-poll (OAI),
> and 2.4 to 4.2× over-sensitive under a duty-cycled worker pool (OCUDU).**

That is a weaker sentence than "structurally load-invariant", and it is a stronger
argument for a standards body: an estimator whose error direction depends on the
vendor cannot be normatively specified.

**Instrument 2: fronthaul bytes pinned by constant IQ, invariant to within 0.03 %
across 300/600/1000 Mbit/s. [U] UNVERIFIED IN THIS REPOSITORY.**
We can find no artefact supporting this. Concretely:

- The agent has **no throughput or interface-counter collector at all**. The
  coverage matrix in `ocloud-telemetry-agent-vs-sideloader.md` lists "Network
  throughput" as `-` for the agent and `collectors/network.py:24-40,128` for the
  sideloader.
- No `run_dump*` in `telemetry-analysis/results/` contains any interface-byte or
  throughput field; `TELEMETRY_ANALYSIS.md` §3.8 states this explicitly and refuses
  to compute Mbit/s-per-watt for that reason.
- No 0.03 % figure, and no 300/600/1000 comparison of fronthaul bytes, appears in
  `finding.md`, `docs/findings.md`, or the analysis report.

The claim is *mechanically plausible* (a 7.2x fronthaul carries fixed-rate IQ
whose volume is set by numerology and antenna count, not by user-plane load) and
if substantiated it would be the strongest single argument in this document,
because it shows the invariance is a property of the **split**, not of one vendor's
threading model. It is not, today, evidence. Substantiating it requires the
sideloader's `/sys/class/net/*/statistics` reads on the fronthaul interface, taken
inside the same run window as the energy capture. That is Phase 2 work (§14) and
Open Question 2.

---

## 4. The measured evidence base

Three campaigns exist. **They are not interchangeable** (different radios,
different UEs, different reporting rails) and mixing them has already produced one
retracted finding (`finding.md` §5). Each is reported separately.

Node throughout: **joule**, StarlingX RT worker, dual-socket Xeon,
`intel_idle.max_cstate=0`, mitigations off, gNB confined to socket 1 (odd cores).
`docs/findings.md` F1, F10, F12.

### 4.1 Campaign A: July 2026, state-verified ladders (`finding.md`)

Captured through `scripts/capture.sh`, which verifies the declared condition before
capturing and aborts on mismatch. 3 runs per condition, 30 s windows. Values are
**package-1 watts** (the DU socket); package-0 is reported as a control.

**A.1: Pegatron RU 4×4 + Samsung UE, OCUDU, full sweep (2026-07-27).**
The most complete dataset in the campaign. Intra-group spread ≤ 0.27 W at every
point; pkg0 stays 64.26 to 64.82 W across all 39 runs.

| Rung | offered | **achieved DL** | loss % | pkg1 (W) | Δ prev |
|---|---|---|---|---|---|
| A: no gNB | - | - | - | 66.30 | - |
| B: gNB, no UE | - | - | - | 86.80 | **+20.50** |
| C: UE attached | 0 | 0 | - | 87.04 | **+0.24** |
| D | 100 M | 100 | 0 | 92.01 | +4.97 |
| D | 300 M | 300 | 0 | 94.66 | +1.48 |
| D | 500 M | 500 | 0 | 96.48 | +0.85 |
| D | 700 M | 700 | 0 | 97.50 | +0.38 |
| D | 900 M | 900 | 0.048 | 99.34 | +0.93 |
| D | 1000 M | **919** ⚠ | **8.1** | 99.57 | +0.23 |

Total A → delivered ceiling = **+33.27 W**. Peak efficiency **27.6 Mbit/s per
incremental watt** at 919 Mbit/s, against **3.9** at 100 Mbit/s: a **~7× swing**
purely from amortising the fixed cost.

**A.2: Same radio and UE, OAI (2026-07-28).** Intra-group spread ≤ 0.19 W.

| Rung | offered | achieved DL | loss % | pkg1 (W) | Δ prev |
|---|---|---|---|---|---|
| A | - | - | - | 66.30 | - |
| B | - | - | - | 80.55 | **+14.25** |
| C | 0 | 0 | - | 80.56 | **+0.01** |
| D | 700 M | 698 | 0.37 | 87.29 | +0.76 |
| D | 800 M | **721** ⚠ | **9.8** | 87.65 | +0.36 |

Peak efficiency **33.8 Mbit/s/W** at its 721 Mbit/s ceiling. On identical hardware
OAI runs ~6 W cheaper static and is more efficient per delivered bit, but saturates
~200 Mbit/s lower than OCUDU (`finding.md` F11 to F13).

**A.3: OCUDU CU+DU split, F1-U over a Linux kernel bridge (2026-07-31).** See §9.

### 4.2 Campaign B: August 2026, three-scenario sweep (`TELEMETRY_ANALYSIS.md`)

36 dumps, 35 parsed, generated by `telemetry-analysis/parse_telemetry.py`. This
campaign reports **`node_total` = pkg0 + pkg1 + dram0 + dram1**, so its absolute
numbers are not comparable with Campaign A's package-1-only figures. RAPL wrap did
not occur in any run (§4.6 of that report).

| Scenario | runs | DU static (B−A, node) | Traffic cost at top rung |
|---|---|---|---|
| OCUDU-monolithic | 14 | **+20.90 W** (132.31 → 153.22) | +14.46 W at D-1000M over C |
| OAI-monolithic | 9 | **+12.65 W** (131.85 → 144.50) | +7.39 W at D-600M over C |
| OCUDU-split(cu+du) | 12 | **+22.30 W** (s2 − s0 floor) | +18.17 W at D-800M over s3 |

The two campaigns agree on the *shape* and on the OCUDU/OAI static-cost ratio
(20.90 / 12.65 = 1.65× in August; 20.50 / 14.25 = 1.44× in July on the same radio),
which is the useful cross-check. They disagree in absolutes for the reasons above.

### 4.3 The four robust decomposition findings [M]

Independent of campaign, radio, UE and stack:

1. **The NF's static cost dominates.** 62 % of the total serving cost at 1 Gbit/s
   (OCUDU, A.1); 87 to 88 % at 100 Mbit/s (Campaign A Part I/II).
2. **Attaching an idle UE is energetically free.** +0.01 W (OAI), +0.24 W and
   +0.31 W (OCUDU): all within or below the run-to-run spread of the conditions
   they are differenced from. Mechanistically consistent: the DU transmits the full
   downlink frame structure regardless.
3. **Traffic energy is strongly sub-linear.** First 100 Mbit/s costs ~5 W; every
   subsequent 100 Mbit/s costs ≤ 1.5 W (A.1). Marginal cost is not perfectly
   monotonic: a ~0.5 W wobble around 700 to 900 Mbit/s is reported rather than
   smoothed.
4. **The top-end plateau is throughput saturation, not energy saturation.** At
   1000 Mbit/s offered, OCUDU delivers 919 Mbit/s with 8.1 % UDP loss and the
   energy step is +0.23 W: consistent with the +19 Mbit/s actually delivered. This
   was an open question in the earlier analysis and is resolved by recording
   achieved rate alongside offered rate.

### 4.4 The RQ2 evidence, in full [M]

From `TELEMETRY_ANALYSIS.md` §3.1, measured against each scenario's own platform
floor so that only the *dynamic* part of package power is compared:

| Scenario | occupancy across D sweep | Σ busy change | dynamic pkg1 change | **CPU work grew this much faster than watts** | r(Σbusy, pkg1) | r(mean occ, pkg1) |
|---|---|---|---|---|---|---|
| OCUDU-monolithic (100M→1000M) | 22.2 % → 37.3 % | +73.4 % | +30.6 % | **2.40×** | +0.988 | +1.000 |
| OAI-monolithic (100M→600M) | **53.0 % → 42.4 %** | +35.7 % | +38.7 % | 0.92× | +0.977 | **−0.362** |
| OCUDU-split (100M→800M) | 14.4 % → 33.7 % | +197.7 % | +46.9 % | **4.21×** | +0.977 | +0.998 |

Three distinct failure modes of the same metric class, on one node, in one
afternoon:

- **OCUDU-monolithic:** occupancy is *directionally* right and *proportionally*
  wrong by 2.4×.
- **OAI:** mean per-active-core occupancy is **sign-inverted** against power,
  because load spreads from 5 to 8 active cores while two fronthaul threads stay
  pinned at 100 %. Only the *aggregate* Σ busy tracks power (r = +0.977), and an
  aggregate is exactly what a per-NF vCPU-share model does not use.
- **OCUDU-split:** proportionality fails by 4.2×, *and* the metric is blind to
  37.6 % of the traffic energy (§9.1).

**What does track:** RAPL, directly. And IPC: measured on OCUDU-monolithic to rise
0.607 → 0.994 from condition B to D-900M while per-core occupancy moves 14.8 % →
37.3 %, which is the mechanism (more useful work per cycle, not merely more cycles
occupied). PMU counters are unavailable on OAI for the reason in §4.5.

### 4.5 An interoperability finding worth the committee's attention [M]

**OAI's O1 telemetry monopolises the hardware PMU.** Launched with
`--telnetsrv.shrmod o1`, OAI continuously spawns `perf stat -e instructions -C
3,5,7,…,31` against the isolated DU cores; 3 to 6 zombie `perf` processes were
observed, respawning after being killed. Consequently the agent's `perf` and
`uncore` collectors hang during their availability check and must be disabled for
every OAI capture (`scripts/capture.sh:53-54`).

This is a concrete, reproducible interoperability limitation: **PMU-based O-Cloud
telemetry cannot coexist with OAI's perf-based O1 monitoring without contention.**
It is not an OAI defect: it is an unowned resource. It also means our OAI-vs-OCUDU
comparison is *not* on identical instrumentation, which we state as a limitation
(§11.5) rather than in a footnote.

---

## 5. Related work

Each entry gives **Methodology / Findings / Gap**, where "Gap" means what it leaves
open that this work addresses.

### 5.1 Kepler (CNCF), including the 2026 re-architecture

- **Link:** https://sustainable-computing.io/ · re-architecture announcement:
  https://www.cncf.io/blog/2026/06/30/kepler-re-architected-improved-power-accuracy-and-a-community-call-to-action/
- **Methodology:** reads RAPL (and cgroup/eBPF counters), then *attributes* node
  power to pods/containers through a model. The default attribution distributes
  dynamic power in proportion to resource utilisation: a container using 75 % of
  CPU is assigned 75 % of dynamic CPU power.
- **Findings:** the project's own maintainers, in the 2026 re-architecture post,
  state that the previous ML-based model attributed data against a *"non-existent
  ground truth"*, and re-architected toward a simpler, more auditable ratio model
  with a community call for validation data.
- **Gap:** the attribution key is still CPU utilisation. Our §4.4 shows that key is
  non-proportional by 2.4 to 4.2× and sign-inverted per-core on a 7.2x O-DU. Kepler is
  also pod-scoped, not socket-scoped, so it cannot express the split's socket-0
  relocation. **We are a candidate producer of exactly the validation data the
  re-architecture post asks for.**

### 5.2 Scaphandre and powerstat

- **Links:** https://github.com/hubblo-org/scaphandre ·
  https://github.com/ColinIanKing/powerstat · context:
  https://www.rcrwireless.com/20240828/5g/5g-energy-efficiency-metrics-models-and-system-tests-reader-forum
- **Methodology:** Scaphandre reads RAPL and divides package power among processes
  by CPU-time share. powerstat estimates from battery/RAPL over a sampling window.
- **Findings:** both are accurate at the *package* level, which is where RAPL is
  accurate (≈1 %, https://arxiv.org/pdf/2209.04317). Both become models the moment
  they attribute below the package.
- **Gap:** same CPU-time key as Kepler; process-scoped rather than socket- or
  role-scoped; no notion of an experimental condition, so no controlled difference
  is possible.

### 5.3 POET: Platform for O-RAN Energy Efficiency Testing (ONF / Rutgers WINLAB / ORCID)

- **Links:** https://www.researchgate.net/publication/386272941_POET_A_Platform_for_O-RAN_Energy_Efficiency_Testing ·
  https://www.rcrwireless.com/20241106/open_ran/5g-energy-efficiency-o-ran
- **Methodology:** correlates PDU, IPMI, Scaphandre and Kepler measurements across
  a Kubernetes O-RAN deployment; estimates 5G Core, O-CU and O-DU power separately
  via Kepler. Delivers a large open multi-vendor O-RU power dataset and a validated
  component-level energy model.
- **Findings:** the multi-vendor O-RU dataset is, as far as we can tell, the most
  comprehensive public one; the platform demonstrates that PDU/IPMI/Kepler can be
  cross-correlated.
- **Gap:** the per-NF split inherits Kepler's CPU-keyed model, so it inherits the
  error we measure. POET's strength is the **RU**; ours is the **O-Cloud node** and
  the **CU/DU boundary**. These are complementary, not competing, and we would
  rather feed POET than duplicate it.

### 5.4 Shankaranarayanan et al. (2026): commercial O-RAN energy efficiency

- **Link:** https://arxiv.org/abs/2603.04435
- **Methodology:** an energy test campaign on a deployment replicating a carrier's
  production O-RAN network, **O-CU hosted on AWS**, O-DU on a dedicated server,
  six multi-band O-RUs. Joint ORCID Lab T&E / ONF / Rutgers WINLAB work.
- **Findings:** identifies dominant factors in O-RAN stack power and quantifies
  variation across operational and traffic scenarios. Positions itself against "a
  lack of publicly-available, quantitative data characterizing commercial-grade
  O-RAN systems".
- **Gap, and why it is our differentiator:** with the **CU on AWS**, the CU/DU
  energy boundary is a *billing* boundary, not a measurable one: the socket-level
  relocation we measure (§9.1) is structurally invisible to that topology. We
  measure a **same-node** CU+DU split, where both halves sit on RAPL domains we can
  read. **[U] Caveat:** the abstract does not state the instrumentation used, and we
  have not read the full text; the methodology summary above should be confirmed
  before it is quoted (Open Question 3).

### 5.5 Bellal et al. (2026): Kepler for power observability (IEEE TGCN)

- **Citation:** Bellal, Lahlou, Kara, Murphy, Phat Nguyen, Ahmed, Perez-Jimenez,
  *"Investigating the Potential of Kepler Toward Power Observability for
  Sustainable Cloud Computing"*, IEEE Trans. Green Communications and Networking,
  vol. 10, pp. 2118 to 2135, 2026. Preprint:
  https://www.techrxiv.org/doi/pdf/10.36227/techrxiv.175825680.03395162/v1
- **Methodology:** systematic evaluation of Kepler as a power-observability tool in
  cloud-native environments, against RAPL as ground truth.
- **Findings:** RAPL is reliable ground truth *at the socket*, but its granularity
  stops there: it cannot attribute to processes, containers or VMs. Kepler's
  proportional attribution model is characterised and its limits identified.
- **Gap, and why RQ2 was reframed:** **this paper already answers "is Kepler
  suitable?" for general cloud workloads.** Re-asking it would duplicate their
  contribution. What is *not* answered there is whether the metric class survives a
  **poll-mode, real-time, fronthaul-bound network function**: a workload whose CPU
  behaviour is pathological by design. That is our RQ2 (§3.2), and it is a
  RAN-specific question a cloud-computing venue would not ask.

### 5.6 TENORAN (2026): automated O-RAN energy-efficiency profiling

- **Link:** https://arxiv.org/html/2602.13085 · related digital-twin power work:
  https://arxiv.org/pdf/2507.00928
- **Methodology:** automated EE profiling across an O-RAN testbed, using Kepler for
  per-component power; **CU and DU co-located**.
- **Findings:** independently reports **no linear PRB↔power relationship** on a
  separate O-RAN testbed, a corroboration of our sub-linearity finding (§4.3.3)
  from an instrument and testbed we share nothing with.
- **Gap:** with CU+DU co-located there is no split boundary to measure, and with
  Kepler as the power source the per-component numbers are CPU-keyed. We claim no
  priority over TENORAN on "measuring split power": we claim the *disaggregated,
  same-node, per-socket* case, which their topology does not contain.

### 5.7 Hoffmann et al. (2026): a unified E2E EE testing framework for Open RAN

- **Link:** https://arxiv.org/abs/2606.01931 (Hoffmann, Dryjański, Kliks, Gladisch,
  Pulyaar Keerthi, Razmi, Lehmann; Rimedo Labs / Poznań UT / i14y / T-Labs) ·
  lab context: https://www.i14y-lab.com/article/testing-vnf-power-consumption-a-step-towards-the-i14y-e2e-energy-efficiency-testing-framework
- **Methodology:** proposes a unified O-RAN E2E EE testing framework, evaluated on
  an xApp/rApp pair performing cell on/off switching, using a commercial RAN
  emulator (Keysight), RICs from Juniper, and real operator topology data from
  Deutsche Telekom. Reports up to 57 % EE improvement over baseline.
- **Findings:** the field's central methodological problem is that "EE improvements
  are usually demonstrated in vendor-specific scenarios avoiding broader comparisons
  and benchmarking", i.e. the results are not comparable across vendors.
- **Gap, and how we use it:** their framework is *emulation-first and
  xApp/rApp-centric*; ours is *bare-metal-first and O-Cloud-centric*. They are the
  right methodological authority for §10, and we adopt their framing. **[U]
  Caveat:** our summary of their "four views of EE testing" comes from a
  machine-summarised PDF and a lab blog post, not from a careful read of the full
  paper; §10 states our own methodology explicitly rather than claiming conformance
  to theirs (Open Question 3).

### 5.8 The internal sideloader: `nino-sideloader-service`

- **Repository:** local, NTUST-owned, **Apache-2.0** (`LICENSE`, `NOTICE`,
  relicensed at `e7b42e1`).
- **Methodology:** a privileged Flask pod exposing ~25 REST endpoints; ~14
  collector classes plus an active stress/fault-injection suite; each endpoint
  constructs a collector, blocks for the requested duration and returns aggregated
  JSON. Nearly every read shells out through `nsenter -t 1`. Auto-registers with the
  rApp on startup.
- **Findings (what it is good at):** it is the **only** one of the two tools that
  measures **throughput** (`collectors/network.py:24-40,128`), **live PTP** offset,
  grandmaster identity and port state (`collectors/ptp.py`), **SR-IOV VF and
  DPDK/vfio inventory** (`network.py:43-106`), disk/memory/IRQ/scheduler-latency,
  and **causes** conditions via `stress-ng`, VLAN corruption and link-down
  (`actions/`).
- **Gap (why we built a second tool rather than extending it):** four
  power-path defects, each verified in source and quantified:
  RAPL keyed by `name` so socket-0 DRAM is silently lost (`collectors/power.py:74-75`);
  no counter-wrap handling (`:219`);
  the sampling window is *assumed* to be 1.000 s rather than measured (`:220`,
  `collectors/base.py:31`); and a `0.0 W` priming sample included in the average
  (`:226,245`), producing a **duration-dependent** power error measured at
  **−19.4 % / −9.3 % / −2.6 % / −0.95 %** at 5/10/30/60 samples against a 100 W
  synthetic source. Cross-duration energy comparisons are therefore unsound. There
  is also no run identity, manifest or config archive, so a result cannot be
  attributed to a system state after the fact.

**These are complementary instruments, and the two-tool architecture in §6 is the
consequence, not a compromise.** The sideloader's CPU percentages are
*mathematically immune* to its own window bug (they are ratios), so its CPU data is
sound where its watts are not. Two changes would make the join fully trustworthy:
give the sideloader a run identity and manifest, and fix the four power-path
defects, two of which are a handful of lines.

---

## 6. The two-tool architecture, and the O1↔O2 join

### 6.1 Why two tools

An energy-efficiency KPI is a ratio. **The agent measures the denominator; the
sideloader measures the numerator.** Neither can produce the KPI alone, and neither
should be extended to do the other's job:

- The agent's precision comes from doing very little, in-process, with zero
  subprocesses on the measured cores. Adding a throughput collector that shells out
  per interface would import exactly the overhead its architecture exists to avoid
  (`docs/architecture.md`: the predecessor cost ~80 `fork`+`exec` per sample).
- The sideloader's value comes from breadth and from *causing* conditions. Making
  it metrology-grade would mean rewriting its collection core.

### 6.2 Division of responsibility

| | `nino-sideloader-service` | `ocloud-telemetry-agent` |
|---|---|---|
| **Role** | RAN and platform performance; load and fault generation | Energy metrology and CPU attribution |
| **Primary metric** | Throughput (Mbit/s, pps), PTP offset, CPU % | RAPL energy (W), per socket and per role |
| **Signals** | `/sys/class/net/*/statistics`, SR-IOV VF stats, DPDK/vfio inventory, live `pmc` PTP, disk, memory, hugepages, IRQ affinity, `perf sched` latency | RAPL package + DRAM per socket, `/proc/stat`, cpuidle residency, per-thread `/proc/<pid>/task`, PMU (IPC/MPKI/memBW/aperf-mperf/hw C-states), Redfish (off-node), NUMA alignment |
| **Active capability** | `stress-ng`, VLAN corruption, link-down, PTP stop | **None, deliberately**: observe-only |
| **Window** | `duration` is a sample count; inter-sample period assumed 1.000 s | Measured, midpoint-to-midpoint from `time.monotonic()` (`agent/core/sampler.py:50-62`) |
| **Experiment design** | Samples whatever is running | Controlled A/B/C/D + s0 to s3 ladder with abort-on-mismatch state verification |
| **Provenance** | None | `run_id`, `manifest.json`, archived rendered `gnb-config.yml`, collector-skip reasons, completeness verdict |
| **Licence** | Apache-2.0, NTUST | **None yet**: see §13.3 |

### 6.3 The join, and how it instantiates the unspecified O1↔O2 join

O-RAN acknowledges this join and leaves it unspecified. `docs/findings.md` S8:
ES TR §6.5.2 expects the SMO to compute EE = Perf/EC from O-Cloud measurements and
flags WG10 collaboration, but the TR defines the metrics, the TS defines the pipe,
and **nothing connects them** (S4: ES TR §6.2.2.2 explicitly does not address
exposing `EC_node,*` over O2).

Our instantiation, and the interface each leg belongs on:

```
   O1 (SMO <-> Managed Element)              O2 (SMO <-> O-Cloud)
   gNB PM: data volume, PRB, MCS             O2ims_InfrastructurePerformance
   + sideloader: achieved throughput,        + agent: RAPL per socket per role,
     PTP offset, DPDK/SR-IOV state             occupancy, IPC, validity guards
            |                                            |
            |  keyed by cell + measured window           |  keyed by run_id
            +---------------------+----------------------+
                                  |
                    rApp  (ETHOS, Non-RT RIC / SMO)
        the ONLY component that knows both keys and both windows
                                  |
                  EE KPI = achieved Mbit/s per watt
                  (= Mbit per joule), with the subtracted
                  baseline rung always reported alongside
```

Three design points are worth the committee's attention because each was a bug
before it was a design rule:

1. **The join key is asymmetric and must stay that way.** O2 data is keyed by
   `run_id` (the agent's own identity, monotonic-offset internally). O1 data is
   keyed by cell and time. The rApp holds both. Nothing in the agent depends on
   wall-clock agreement with the RAN.
2. **Rates must be derived from the *measured* spacing between PM points**, never
   from `GranularityPeriod`. In our deployment the bucket reports 900 s as a
   hardcoded default; using it would under-report throughput by 20 to 45×.
3. **Achieved, never offered.** The EE KPI numerator is the iperf3 *receiver*
   rate. Our own data shows why: at 1000 Mbit/s offered, OCUDU delivers 919 with
   8.1 % loss, and the energy step matches the delivered +19 Mbit/s, not the
   offered +100.

**Status:** the rApp (`ethos-rApp`, Energy & Throughput Harmonised O-RAN test
Suite, Python 3.11 / FastAPI, SMO `nonrtric` namespace) has the identity,
validation, archive, state-verification, traffic, O2-capture, O1 PM+CM read, join
and EE-KPI modules built, with seventeen endpoints wired to real logic. **[I]** It
has not yet produced a validated end-to-end EE KPI from a live campaign, because
the throughput leg is not yet ingested into the agent's run directory (§11.4).

---

## 7. Measurement boundary and standards clause mapping

### 7.1 The measurement boundary, stated explicitly

**Inside the boundary (measured):**

| Quantity | Source | Status |
|---|---|---|
| CPU package energy, socket 0 and socket 1 | RAPL `intel-rapl:N/energy_uj` | [M] |
| DRAM energy, both sockets | RAPL `intel-rapl:N:M name=dram`, **keyed by sysfs directory** so neither socket is lost | [M] |
| Per-core occupancy | `/proc/stat` and cpuidle residency, two independent paths | [M] |
| Per-thread CPU, placement, migration | `/proc/<pid>/task/<tid>/stat` | [M] |
| Per-role, per-socket CPU aggregate | `roles.csv` | **[I]** |
| IPC, MPKI, memory bandwidth, delivered frequency, hw C-states | PMU via `perf` | [M] on OCUDU, **unavailable on OAI** (§4.5) |
| Whole-chassis platform watts | Redfish `PowerConsumedWatts`, **off-node**: joule cannot route to its own BMC (`docs/findings.md` F9) | [M], joined by `run_id` |

**Outside the boundary (not measured, and not claimed):**

- **The O-RU.** The Pegatron RU's power appears in *no* number in this document.
  Every watt reported is server-side.
- **`EC_node,core` and `EC_node,uncore`.** No PP0/PP1 RAPL domain exists on this
  Xeon (`docs/findings.md` F3). This is a hardware fact, not an omission.
- **`psys`.** Absent, hence Redfish for the platform rail.
- The UE, the traffic generator, the core network, and the transport beyond the
  node's NIC.
- **Remote roles.** If a declared role runs on another node, it is `missing`,
  never "missing by design". Cross-node federation is explicitly *not built*.

### 7.2 Clause-level mapping: which finding bears on which clause

| Spec clause | What it says | Our finding | Bearing |
|---|---|---|---|
| **3GPP TS 28.554 §6.7.3.1.4** | NF energy = node energy × (NF mean vCPU ÷ Σ all NFs' vCPU) | **S6** [M] | The input is non-proportional by 2.4 to 4.2× and sign-inverted per-core (§4.4). Also: under co-location a workload with *constant* vCPU usage has a *falling* share as neighbours get busier; the single-NF case is degenerate (ratio ≡ 1). |
| **3GPP TS 28.554 §6.7** (EE KPI) | EE = performance ÷ energy consumption | §6.3 | We compute it as achieved Mbit/s per **incremental** watt over a *named* baseline rung. This is a documented deviation from a total-energy denominator: the baseline changes the answer by an order of magnitude, so it is always reported. |
| **O-RAN WG6 TR O-Cloud-ES, Table 6.2-2** | Names `EC_node,core` for CPU-bound workloads | **S2** [M] | Server-class Xeons expose no PP0. The TR recommends an unavailable counter. |
| **ES TR Use Case 3 §5.3.3.2** | Per-NF selection between C6 and C1; states "no measurement data required" | **S1** [M] | UC3 is **unimplementable on a conformant O-DU node**: `intel_idle.max_cstate=0` leaves only POLL and C1, C6 residency reads exactly 0 on every one of 26 measured runs, confirmed independently by hardware `cstate_core/c6-residency`. The low-latency profile an O-DU *requires* forecloses the choice UC3 offers. And C-state residency is the only thing that proves the config took effect, so "no measurement data required" is self-defeating. |
| **ES TR Table 6.3-2** | Specifies **CPU Time** as the power-estimation input | **S5** [M] | O-RAN cites the DPDK PMD polling problem on the *control* side (ref [5], Intel "User Wait Instructions…", §4.2.2.2.2 waitpkg/C0.1/C0.2) while specifying CPU Time as the estimation input on the *measurement* side. Our §4.4 measures the consequence. |
| **ES TR §6.2.2.1** | PM dictionary is provided by the O-Cloud Resource type vendor | **S3** [M] | No dictionary exists for this resource type. `pm-dictionary/ocloud-du-pm-dictionary.json` is our proposed profile: offered in §13.2. |
| **ES TR §6.2.2.2** | | **S4** [M] | Explicitly does **not** address exposing `EC_node,*` over O2. The TR defines the metrics, the TS defines the pipe, nothing connects them. |
| **ES TR §6.5.2** | SMO computes EE = Perf/EC; flags WG10 collaboration | **S8** [M] | The O1↔O2 join is acknowledged and unspecified. §6.3 is our instantiation. |
| **O2IMS TS §3.7 / §3.7.5 / §3.7.6.2.5** | PM job + subscription lifecycle; `NOTIFICATION` a mandatory delivery enum; formats unspecified | **S3** [M] | §3.7.5 says the API specifies no notifications while `NOTIFICATION` is mandatory. Two conformant O-Clouds can emit mutually unintelligible reports. Recorded as declared deviations D1/D2 in `docs/ics.md`. |
| **O2IMS `O2ims_InfrastructurePerformance` v2.2.0** | Fully specified; all resources M | **S7** [M] | **Not implemented** by StarlingX `oran-o2 24.09-25`, which ships Inventory + Monitoring(alarms) only. This is the concrete implementation gap §13.1 offers to close. |
| **O-Cloud IM** | References a WG10 `PerformanceMeasureDictionary`; constrains `WriteableExtensions` to jobs where `preInstalledJob` is False | `docs/ics.md` | Our `PollModeWorkload` measurement group is carried via `MeasurementJobRequest.extensions`; rApp-created jobs satisfy the constraint. |
| **3GPP TS 28.552 PEE** | PNF power measurements | `docs/architecture.md` | **Not the path for a containerised DU.** PEE assumes a box with a sensor; a CNF has none. ES TR §6.4 routes cloudified-NF energy through O-Cloud estimation instead. Stated so nobody re-derives it. |

---

## 8. Experimental convention: every rung defined

**This section replaces §18 ("Baseline A to D") of the prior planning document, whose
rung definitions conflicted with the ones our scripts and data actually use.**

### 8.1 The principle

A single "measure whatever is running" reading cannot produce a decomposition. Only
*differences between states that differ in exactly one thing* can. Every rung below
changes one variable relative to the rung beneath it, and the quantity of interest
is the difference, never the absolute.

### 8.2 Monolithic ladder: A / B / C / D [M]

| Rung | State | Required present | Required absent | The difference isolates | Label emitted |
|---|---|---|---|---|---|
| **A** | Node up, **no gNB process of either stack** | - | gNB, other stack's gNB, local `iperf3` | **Platform floor** | `A-<stack>-no-gnb` |
| **B** | gNB up, cell radiating, **no UE attached** | gNB | UE, local `iperf3` | **NF static cost = B − A** | `B-<stack>-noUE` |
| **C** | gNB up, **one UE attached, no user traffic** | gNB, UE | local `iperf3` | **UE-attach cost = C − B** | `C-<stack>-ue-noTraffic` |
| **D**\<rate\> | gNB up, UE attached, **iperf3 at offered rate R** | gNB, UE, traffic | - | **Traffic cost = D(R) − C**, and the marginal cost D(R₂) − D(R₁) | `D-<stack>-iperf-<rate>` |

Rates swept: 100M, 200M, …, 1000M. Direction: **downlink** for every measurement in
this document; uplink is not yet captured (§11.6).

**Enforcement [M]:** `scripts/capture.sh` verifies each of these before capturing
and **aborts** on mismatch, the other stack running aborts (mixing stacks
invalidates a ladder); A with a gNB process aborts; B/C/D with no gNB process
aborts; B/C with local `iperf3` aborts; C and D require explicit operator
confirmation of UE attachment and live traffic. This discipline exists because its
absence produced a retracted finding: a spurious "+9.9 W UE-attach cost" that was
in fact a configuration change between capturing B and C (`finding.md` §5).

### 8.3 Split ladder: s0 / s1 / s2 / s3, then D [P for capture, I for resolution]

| Rung | State | Roles present | Roles absent | The difference isolates |
|---|---|---|---|---|
| **s0** | Node up, **no CU, no DU** | - | du, cu-up, cu-cp | **Split-session platform floor.** Captured per session, not reused. |
| **s1** | **CU only** deployed (CU-UP, and CU-CP if declared); **DU not running** | cu-up (+cu-cp) | du | **CU static cost = s1 − s0.** Also proves the CU is actually on this node. |
| **s2** | **CU + DU up, cell radiating, no UE** | cu-up, du | - | **DU-in-split static cost = s2 − s1.** Gate: `nof_ues == 0`, *measured*, not asserted. |
| **s3** | CU + DU up, **UE attached, no traffic** | cu-up, du | - | **UE-attach cost in split = s3 − s2.** Gate: `nof_ues > 0`, measured. |
| **D**\<rate\> **(split)** | CU + DU + UE + iperf at R | cu-up, du | - | **Traffic cost = D(R) − s3**, per socket. Label `D-<stack>-split-iperf-<rate>`: the `D-` prefix preserves downstream grouping, `-split-` makes collision with monolithic D impossible. |

**Why s2 and s3 must be gated on a measured UE count and not on a label.** In the
2026-08-27 campaign they collapsed into a single capture emitted twice: same
`run:` id, same timestamp, same hash, with `node_total` differing by 0.69 W *in the
wrong direction*. The UE-attach cost for that campaign is therefore **unmeasured,
not negative**, and is reported as such. The gate makes that structurally
impossible to repeat: the rungs now differ by a *checked* condition, not only by a
string. `ue_source: "metrics"|"operator"` and `nof_ues` are recorded in the
manifest so a hand-asserted rung can never be mistaken for a measured one.

### 8.4 Correspondence with the recovered August data

The August split campaign predates the split rungs, so its ladder had to be
recovered from filename ordinals and validated against telemetry
(`TELEMETRY_ANALYSIS.md` §V: 8 of 12 rungs pass all four validation checks; four
carry flags). The mapping is `s0 ≡ no-CU`, `s1 ≡ CU only`, `s2 ≡ CU+DU idle`,
`s3 ≡ CU+DU + UE`. **That recovery is exactly what §8.3 exists to make unnecessary**,
with `rung` and `replicate` in the manifest, ordering never has to be recovered
from filenames again.

---

## 9. The CU+DU split dimension

**Absent from the prior planning document. It is our differentiator against the two
closest studies:** TENORAN co-locates CU+DU (no boundary to measure);
Shankaranarayanan et al. put the CU on AWS (boundary exists but is not a measurable
RAPL domain). We measure a **same-node, disaggregated** CU+DU where both halves sit
on readable per-socket energy rails.

### 9.1 The headline result: the CU-UP's cost appears on the control socket [M]

Measured **twice, independently**, in two campaigns.

**Campaign A, 2026-07-31** (OCUDU CU-UP as a separate pod, DU as a separate pod,
F1-U over a Linux kernel bridge `ocudu-f1-br`; package-1/package-0 watts):

| load | pkg1 (W) | **pkg0 (W)** | pkg0 rise over idle |
|---|---|---|---|
| CU+DU idle | 87.12 | 64.57 | - |
| 100 Mbit/s | 92.05 | 65.39 | +0.82 |
| 400 Mbit/s | 94.78 | 68.81 | +4.24 |
| 700 Mbit/s | 97.34 | 71.20 | +6.63 |
| 800 Mbit/s (737 achieved, 7.9 % loss) | 97.17 | 71.26 | **+6.69** |

**Campaign B, 2026-08-27** (node_total rails; independent capture, independent
analysis tooling): pkg0 climbs 64.58 W at s0 to **71.18 W at D-800M, +6.60 W**,
and the climb is matched by socket-0 core occupancy appearing from nothing
(Σ busy on even CPUs 0 % → 128 %). **Pearson r(Σ socket-0 busy, pkg0) = +0.876**,
so the rise is socket-0 cores doing work, not leakage or drift.

**In the two monolithic ladders, pkg0 never leaves 64.29 to 65.02 W: a span of 0.73 W
across 23 runs.** Socket 0 is idle silicon under monolithic operation and a
first-class measurement target under split.

Quantified: at D-800M the traffic delta over s3 is pkg1 +10.20 W and pkg0 +6.14 W,
so **37.6 % of the package-level traffic energy has relocated to the socket that a
DU-socket-only measurement does not read.**

### 9.2 What this costs the operator, and what it buys [M]

| Cost dimension | Monolithic (Campaign A.1) | CU + DU split (Campaign A.3) |
|---|---|---|
| Peak delivered DL | ~919 Mbit/s | ~737 Mbit/s (~19 % lower) |
| DU-socket idle | 86.80 W | 87.12 W (≈ same) |
| Control socket under load | flat ~64 W | rises to ~71 W (+6.7 W) |
| Peak **node** efficiency | 27.6 Mbit/s/W @ 919 M | **19.5 Mbit/s/W** @ 737 M |
| User-plane path | in-process on socket 1 | 2 pods + kernel-bridge forwarding on socket 0 |
| What it buys | simplicity, max throughput | standard F1/E1 multivendor interfaces, independent CP/UP scaling, fault isolation, **and per-function energy attribution the monolithic case structurally cannot provide** |

**Why the split tops out ~740 Mbit/s, and why it is not the air interface [M]:**
same MCS, RI and CQI, 0 % BLER, same grant rate as monolithic. The deficit is in
the newly exposed user-plane path: F1-U over a Linux kernel bridge with GTP-U
encap/decap, extra copies and context switches between pods, **not**
DPDK-accelerated unlike the fronthaul. The DU is fed in smaller, burstier chunks
(lower `dl_bs`), so the scheduler under-fills grants: same number of grants,
~20 % fewer bits each.

### 9.3 The implication for the standards, stated carefully

**Measuring only the DU socket understates a disaggregated gNB's true energy by the
CU-UP + F1-U cost: here up to +6.7 W, growing with load.** A per-NF energy model
(ES TR / TS 28.554 §6.7.3.1.4) must attribute the CU-UP's socket-0 consumption
separately, and a vCPU-share model keyed to the DU's cores misses it entirely.

**We are careful about one thing here.** Whether *splitting* relocates user-plane
energy to another socket, or whether *this OCUDU deployment happens to schedule the
CU-UP on socket 0*, is not decidable from OCUDU alone. That is precisely why the
OAI split ladder matters, and both outcomes publish: if OAI's CU-UP lands on socket
1 alongside the DU, the relocation is a deployment artefact rather than a property
of disaggregation. The role resolver records `sockets_seen` from real thread
placement to answer this: **[I]**, not yet run (§11.2, §11.3).

---

## 10. Reproducibility and benchmark methodology

Hoffmann et al. identify the field's core problem as vendor-specific scenarios that
avoid broader comparison. We adopt that framing and state our own methodology
concretely, so a third party can reproduce or refute any number in §4.

### 10.1 Controlled variables

Held constant within a ladder, and recorded per run in `manifest.json`:
node identity; kernel cmdline (`isolcpus`, `nohz_full`, `rcu_nocbs`,
`intel_idle.max_cstate`, mitigations); CPU topology and the isolated set; idle-state
inventory; cpufreq driver and governor; hugepages; `ptp4l`/`phc2sys` argv;
`perf_event_paranoid`; RAPL domain inventory; **the rendered `gnb-config.yml` the
gNB actually ran**; and which collectors were active versus skipped, with the
reason.

The config archive is not ceremonial. Two deployments differing by 10.7 W were
diagnosable *only* because the rendered config was archived: one had picked up a
stale `gnb-config.yml` with a different TDD pattern (`docs/findings.md` R4).

**Known provenance gaps [P]:** RAPL power caps (`constraint_*_power_limit_uw`),
`no_turbo`, uncore frequency limits, and per-core idle-state `disable` are **not**
yet in the manifest, idle states are read from cpu0 only. A changed power cap
moves watts and currently leaves no trace.

### 10.2 Repetitions

3 runs per rung, 30 s windows, by default. Per-run means and the group mean are both
reported; intra-group spread is reported and never smoothed. Achieved spreads:
**≤ 0.27 W** (Campaign A.1, 39 runs), **≤ 0.19 W** (A.2). One outlier is retained
and flagged rather than dropped: OCUDU D-100M runs of 90.36 / 90.40 / **88.66** W,
spread 1.74 W against 0.01 to 0.16 W everywhere else, most plausibly an iperf stream
that stalled inside the window.

### 10.3 Measured windows, and why this is not pedantry

- The sampling window is computed **midpoint-to-midpoint from `time.monotonic()`**
  and every rate divides by that measured `dt` (`agent/core/sampler.py:50-62`).
  `sleep 10` plus two 32-core read loops is ~10.35 s, not 10.000 s.
- All idle states count: `busy = 100 − C1%` wrongly counts POLL as work.
- cpuidle `time` counters advance only on state *exit*, so a deeply idle
  `nohz_full` core yields round constants (28.000 s) or values exceeding the
  window. Detected and reported as `STALE`, never averaged into a busy figure.
- RAPL wraps at `max_energy_range_uj` (≈2³⁸ on this platform, not 2³²) and is
  keyed by **sysfs directory**, not by `name`: `dram` appears once per socket, and
  name-keying silently loses one.
- Correlation is on monotonic offset from `t0`, never wall clock.

Each of these is a regression test, because each was a real bug first.

### 10.4 Provenance and identity

Run id = `<UTC timestamp>-<label>-<6 hex>`; append-only CSV per table; a
`summary.json` carrying duration, sample count and sampler errors; files declared
authoritative over InfluxDB, which is "for looking at". Off-node sources (Redfish,
InfluxDB shipping) join on `run_id`: possible only because runs have identity.

### 10.5 Completeness gates [I]

A run that produced nothing used to exit 0 and be counted. One August run directory
holds a `manifest.json`, `health.json` and `gnb-config.yml` and **no CSVs at all**;
another captured 3 samples. Downstream, a missing `power.csv` printed `n/a` and was
silently dropped from the mean, so replication degraded from n=3 to n=2 while the
report still printed a mean.

Now: `FileSink.ensure()` writes headers for required tables at run start, so "zero
rows" is distinguishable from "never written"; `Run.completeness()` checks table
presence, row floors and sample counts and writes the verdict into `summary.json`;
`agent.once --require-complete` returns non-zero; and `capture.sh` dies on a
non-zero exit, on a duplicate `run_id`, and on an empty `power.csv`. Verified by
unit test against the exact failed run directory.

### 10.6 Known measurement-cadence asymmetry [M], and why it is a comparability threat

The `perf` and `uncore` collectors each block a full window inside the sample loop
(`uncore` runs three separate `perf stat` calls). Measured consequence across the
2026-08-27 campaign, for the *same nominal 30 s window*:

> **OCUDU yields 6 samples per run (n=87 runs); OAI yields 29 (n=30 runs).**

Every published OCUDU per-run mean therefore rests on ~6 samples and every OAI mean
on ~29, because OAI runs with the PMU collectors disabled (§4.5). The RAPL means
are still correct (every sample is differenced over its own measured window), but
the *confidence* in an OCUDU mean is not the same as in an OAI mean, and the
perf/uncore values are written alongside a RAPL window they were not measured
during. Decoupling perf/uncore onto their own cadence is Phase 3 (§14).

### 10.7 Reproduction instructions

```bash
# one rung, three runs, with state verification:
sudo ./scripts/capture.sh ocudu B
sudo ./scripts/capture.sh ocudu D 500M

# resolve declared roles without capturing (exit 1 if a required role is missing):
python3 -m agent.main roles --json

# the correctness suite (stdlib only, no pytest):
python3 -m tests.test_correctness
```

**[M] Verified 2026-09-04 on this checkout:** the correctness suite runs clean,
**96 assertions, all passing**, covering RAPL wrap and directory keying, the stale
cpuidle guard, `)`-anchored `/proc/<pid>/stat` parsing, role resolution against
measured `(comm, cmdline)` fixtures from the archived manifests, per-socket thread
attribution, the completeness gate against the real zero-CSV run directory, and
PTP/health parsing against real `pmc` output. (`docs/split-support-plan.md` §7
records 88; the suite has grown since.)

---

## 11. Limitations

Stated first-person and plainly. These are the things that would make me hesitate
to defend a number.

### 11.1 I have not re-run the hardware regression under the role-aware code

The role-aware collector changed `threads.py` substantially. The gate for accepting
it is re-running the OCUDU and OAI A to D ladders and reproducing `finding.md` within
the documented intra-group spread (≤ 0.27 W). **That has not happened.** As of
2026-09-02 no gNB of either stack was deployed anywhere on the cluster: joule had
no workload pods and the OAI CU deployments sat on worker-0/worker-1, mostly in
`CrashLoopBackOff`. Until that regression is green, every number in §4 belongs to
the *pre-role* code path, and the role-aware code is [I], not [M].

### 11.2 The entire split campaign's per-thread attribution is void

This is worse than "the collector followed the wrong pid". All **52** split runs
recorded exactly one process in `manifest.node.threads`: `comm='gnb-adapter'`,
`cmdline='./gnb-adapter'`, **the O1 sidecar**. Never `odu`, never `ocuup`. The
mechanism: none of `odu`/`ocuup`/`ocucp` contains the substring `gnb`, so the
exact-match list was empty and the substring fallback matched the only process that
did. Twelve of the 52 recorded no process at all.

The consequence for RQ3 is precise: **F14 (the socket-0 rise being the CU-UP) is
currently an inference from placement, not a measurement.** Nothing in the dataset
ties socket-0 watts to the CU-UP *process*. The energy numbers are unaffected
(threads never fed RAPL) but the attribution claim is not yet earned.

The same fact also means the split runs' *state check passed while a full CU+DU
deployment was running and drawing 87 W on pkg1*, because `pgrep -x gnb` genuinely
found nothing. The monolithic guard did not merely fail to cover split; **it
certified the wrong state as correct.**

### 11.3 The OAI split has not been captured at all

No file in `telemetry-analysis/results/` maps to an OAI split deployment. The
monolithic-vs-split contrast in this document is **OCUDU-only**, so the question in
§9.3 (is the socket relocation a property of splitting or of this deployment?)
is open. The decision to **co-locate** OAI CU-CP/CU-UP/DU on joule is made and
justified (it is a values-file change; every OAI chart exposes `nodeSelector: {}`
and an unset `nodeName`), but it has not been executed.

### 11.4 Throughput is not ingested, so Mbit/s-per-watt is pending

No `run_dump` in the August campaign contains any achieved-rate field. The `D-<n>M`
token in a run id is the **offered** iperf target. Every "per 100 Mbit/s" figure in
`TELEMETRY_ANALYSIS.md` is per *offered* rate and **is not an efficiency number**.
The July efficiency tables (§4.1) *are* per achieved rate, but the achieved rates
were read from iperf3 receiver lines **by hand, outside the tool**, so they cannot
be reproduced from a run directory. Until `LOAD_LOG_PATH` archiving lands (§14
Phase 3), the EE KPI is not reproducible end-to-end, which also blocks the rApp
join from being demonstrated (§6.3).

### 11.5 The OCUDU-vs-OAI comparison is not on identical instrumentation

OAI runs with `ENABLE_PERF=false ENABLE_UNCORE=false` (§4.5), so OAI has **no** IPC,
MPKI, memory bandwidth, hardware C-state, or **delivered-frequency** data. The last
of these is the sharp one: an OAI-vs-OCUDU watt comparison **cannot currently rule
out a frequency difference**, because `aperf`/`mperf` is only available from the
uncore collector. Splitting the enable flag so `aperf/mperf` survives when the PMU
is disabled is a small, specific fix and it has not landed.

Separately, the two stacks were never configured identically. The July comparison
is between **two working deployments**, not two identically-tuned ones.

### 11.6 Sample-count asymmetry and other statistical caveats

- OCUDU per-run means rest on **~6 samples**; OAI on **~29** (§10.6).
- One condition-A capture is reused across both July ladders. It is justified:
  the platform floor is stack-independent and the value (66.36 W, spread 0.01 W)
  agrees with ~1600 earlier A-runs (66.32 to 66.44 W), but a per-session A is
  preferable and s0 exists to enforce it.
- Roughly **1600 condition-A runs** from a period of continuous `--watch`
  operation dominate the InfluxDB bucket and bury the deliberate captures. The
  bucket must be cleaned or the deliberate runs tagged distinctly before it drives
  a dashboard or an rApp query.
- **Uplink is not measured.** Every number here is downlink.
- The control socket is not perfectly inert under traffic even in monolithic runs:
  pkg0 rises ~0.2 W under load, plausibly kernel network-stack work. Small (0.8 %
  of the pkg1 change) but real.
- `STALE_RATIO = 0.93` is tuned to one platform; a core legitimately 93 %+ idle is
  indistinguishable from a frozen counter and is discarded, biasing the retained
  population toward busier cores.
- **All findings are single-node.** `intel_idle.max_cstate=0`, no PP0/psys, and
  mitigations off are properties of *this* node. The correctness rules generalise;
  the numbers do not.

### 11.7 Standards exposure is unimplemented

`o2/` is a data-model skeleton, explicitly not wired to `pti-o2`, with a
verify-before-build checklist. No code in this repository writes to a live O2
service. The ICS declares six deviations up front, which is the honest posture but
is still a declaration of non-conformance.

### 11.8 Conflicts between documents and code, flagged rather than resolved

Per the standing rule, where two sources disagree, both are reported.

| # | Conflict | Sources |
|---|---|---|
| C1 | **`README.md` headline answer is stack-specific but stated generally.** It says "Measured on joule, they do not saturate. The EAL lcores run at 26.4 % mean." That is true of OCUDU (`docs/findings.md` R6). It is **false of OAI**, where two threads pin at 100.0 % in every loaded run (`finding.md` F6; `TELEMETRY_ANALYSIS.md` §3.5). | `README.md:18` vs `finding.md` F6 |
| C2 | **The findings ledger's "Retracted" table blanket-retracts the busy-poll claim.** It records *"DPDK O-DU busy-polls → occupancy saturates at 100 %": **Disproven**, R6: 26.4 % mean.* That retraction is correct for OCUDU and **wrong for OAI**, where it is measured true. As written it would lead a reader to discard a real finding. | `docs/findings.md` Retracted vs `finding.md` F6 |
| C3 | **OCUDU idle occupancy disagrees between campaigns.** `finding.md` F6 reports OCUDU at "~0 % (cores park in C1)" at condition B; `TELEMETRY_ANALYSIS.md` §2.2 shows OCUDU-monolithic B with 13 active cores at 14.6 to 14.8 % mean, max 35.9 %. Different sessions and configurations. **Not resolved here**: resolving it requires reading both sessions' archived `gnb-config.yml`. | `finding.md` F6 vs `TELEMETRY_ANALYSIS.md` §2.2 |
| C4 | **A "next step" in `finding.md` is already done.** Item 6 asks to fix a `GNB_CONFIG_PATH` typo (`/mnt/gnb_runtime` vs `/mnt/gnb-runtime`); `agent/config.py:39` already uses the hyphen. Stale doc, not a defect. | `finding.md` §8 item 6 vs `agent/config.py:39` |
| C5 | **The two campaigns' absolute watts are not comparable and are sometimes quoted as if they were.** `finding.md` reports package-1 only; `TELEMETRY_ANALYSIS.md` reports `node_total` (pkg0+pkg1+dram0+dram1). The pkg0 relocation figures differ accordingly (+6.69 W vs +6.60 W): consistent, but from different rails and different sessions. | §4.1 vs §4.2 |
| C6 | **The docs describe a monolithic, single-`GNB_COMM` agent; the code is role-aware.** `README.md`, `docs/architecture.md` and `docs/BLUEPRINT.md` all present `GNB_COMM` as the sole RAN-specific input. `agent/config.py:31-34` adds `GNB_ROLES` and derives `deployment` from the role count. `capture.sh` has **not** caught up: it still exports `GNB_COMM` only, still uses `pgrep -x` with `head -1`, has no `s0..s3` rungs, and still prints *"pkg0 (control) should be ~64 W in every condition"*, which is actively misleading for split (measured: 71.26 W). | `README.md:29-31`, `docs/architecture.md` vs `agent/config.py:31-34`, `scripts/capture.sh:45-63,159` |

---

## 12. What is implemented but not validated [I]

Distinguished from §4 (measured) and §14 (planned). All of this exists, is
unit-tested, and has been exercised, but has not produced a hardware measurement.

| Component | State | Gate before it becomes [M] |
|---|---|---|
| `agent/roles.py` (398 lines): `RoleSpec`, `parse_roles()`, `RoleResolver` | Per-role matching on `comm=`/`comm~`/`cmdline~`/`cgroup~`/`pid=`; truncation-aware comm rule replacing the substring fallback that caused §11.2; one cached `/proc` walk per `refresh_s`; restart detection via `starttime`; complete/missing/churn report | The split ladder (§14 Phase 2 gate) |
| Role/socket columns on thread rows; `roles.csv` (per sample, role, socket) | Schema landed; `FileSink` writes headers up front | Same |
| `Run.completeness()` + `--require-complete` / `--require-roles` / `--min-samples` | Structural verdict in `summary.json`; non-zero exit; verified live on joule against a header-only `power.csv` | Already exercised; needs a full-root capture to exercise the RAPL path |
| `--meta` → `manifest["meta"]` (`rung`, `replicate`, `stack`, `deployment`) | Landed; `capture.sh` emits it per run | Same |
| `agent.main roles --json` subcommand | Landed; verified live on joule resolving `ptp4l`/`phc2sys` by comm and by `cmdline~`; correctly exits 1 for a missing required role | Verified against real processes; not yet against a deployed gNB |
| `capture.sh` Phase 0 hardening | Run id parsed from agent stdout (not a newest-label glob), duplicate-id guard, empty-`power.csv` refusal | Landed |
| `o2/measurement_job.py`: `O2ims_InfrastructurePerformance` data model | Skeleton; constructs dictionaries only; `isSuspect` modelled | §13.1 |
| ETHOS rApp: identity, validation, archive, state verification, traffic, O2 capture, O1 PM+CM read, join, EE KPI; 17 endpoints on real logic | Built | Blocked on §11.4 (throughput ingest) |

**Intentional behaviour changes worth review:** `log()` moved to stderr so stdout is
machine-readable; the A/no-gNB condition no longer records `gnb-adapter` threads
(correctness fix, energy figures unaffected, B/C/D runs byte-identical);
`manifest.node.threads` changed shape to `{by_role, by_pid, roles}` with `by_pid`
preserving the old content exactly; `agent.once` can now exit non-zero, but only
under the new opt-in flags.

---

## 13. Contribution to the O-RAN Software Community

**This section did not exist in the prior planning document.**

### 13.1 What is upstreamable, and to which project

| # | Artefact | Target OSC project | Status | Why it belongs there |
|---|---|---|---|---|
| **U1** | **PM Dictionary profile** for resource type `ocloud-node-odu-7.2x` (`pm-dictionary/ocloud-du-pm-dictionary.json`): measurement groups `OCloudNodeEnergy`, `OCloudNodePower`, `OCloudNodeCpu`, each carrying its ES TR clause reference and an explicit `available` / `UNAVAILABLE` / `derived` / `available-offnode` status per measurement | **INF** (O-Cloud), with a courtesy copy to **OAM** | [I] authored, [P] to contribute | ES TR §6.2.2.1 makes the dictionary vendor-provided and **no dictionary exists for this resource type**. An empty slot in a normative chain is the cheapest possible contribution to fill. |
| **U2** | **ICS for `O2ims_InfrastructurePerformance`** (`docs/ics.md`, per ISO/IEC 9646-7 as referenced by the O2IMS TS) declaring six deviations with rationale: FILE-only delivery, locally-authored dictionary, 1 s research interval, `EC_node,core`/`uncore` unavailable, platform energy off-node | **INF** | [I] | It documents *why* a conformant implementation cannot be fully conformant on real hardware. That is useful to the specification, not just to us. |
| **U3** | **`O2ims_InfrastructurePerformance` implementation on `pti-o2`**: StarlingX `oran-o2 24.09-25` ships Inventory + Monitoring(alarms) only; the Performance service is fully specified (all resources M) and absent | **INF** (`pti/o2`) | [P] | This is the single largest concrete implementation gap we found. |
| **U4** | **Role-aware per-NF / per-socket energy collector**: `agent/roles.py` plus the `roles.csv` schema; pure stdlib | **INF**, as an O-Cloud node agent or a reference DaemonSet | [I] | It is the only mechanism we know of that can tie an O-Cloud node's *socket* energy to a *specific NF* without a CPU-share model. |
| **U5** | **Benchmark methodology and the A/B/C/D + s0 to s3 rung convention** (§8, §10) with the validity guards | **Integration & Testing**, aligned with Hoffmann et al. | [M] for the monolithic rungs | Directly addresses the comparability problem Hoffmann et al. name. |
| **U6** | **The eight standards findings S1 to S8** (§7.2) | Feedback to **WG6** via the OSC↔WG liaison, not a code contribution | [M] | Especially S1 (ES TR UC3 unimplementable on a conformant O-DU node) and S3/S4/S8 (the report-format and O1↔O2 chain never closes). |
| **U7** | **EE-KPI join reference (ETHOS rApp)**: the O1(DV) ↔ O2(EC) join with asymmetric keys, measured PM spacing and achieved-rate discipline | **Non-RT RIC** / **SMO** | [I] | S8 says the SMO should compute EE and does not say how. This is a working how. |
| **U8** | **Validation dataset**, per-socket RAPL ground truth with matched CPU occupancy across three deployments and two stacks | Kepler / CNCF (**external**), and any OSC EE work | [M] | The Kepler re-architecture post is an explicit community call for exactly this. |

**U3 update, 2026-12-18:** the extension of `pti-o2` is again the plan. TD88 in `docs/1-overview/design.md` replaces TD8, our own adapter.

### 13.2 Licence and dependency posture

| | Status |
|---|---|
| **`ocloud-telemetry-agent` licence** | **None. There is no `LICENSE`, no `NOTICE`, no `CONTRIBUTING`, and no DCO sign-off convention in the repository.** This is a hard blocker for any OSC contribution and it is entirely within our control. |
| **`nino-sideloader-service` licence** | **Apache-2.0**, Copyright 2025-2026 NTUST, with `NOTICE`. Ready. |
| **Agent runtime dependencies** | **Zero for collection.** `pyproject.toml` declares `dependencies = []`; `requires-python = ">=3.9"`. Every collector is pure stdlib direct file I/O: no `requests`, no shell, no `nsenter`. Optional extras only: `flask>=2.0` (REST API) and `influxdb-client>=1.30` (dashboard shipping). |
| **External binaries** | `perf` (PMU collectors only, degrade cleanly to unavailable), `pmc`/`iptables` (health heartbeat only, never gates a capture). |
| **Privileges required** | `hostPID`, `runAsUser: 0` (`energy_uj` is 0400 root:root, CVE-2020-8694), `CAP_PERFMON`, `CAP_SYS_PTRACE`, read-only `/sys` hostPath, and PSA `enforce=privileged` on the namespace (StarlingX blocks the pod otherwise). Targeted capabilities, **not** `privileged: true`. |
| **Provenance** | Work of BMW Lab, ECE Dept, NTUST. Intended licence: **Apache-2.0**, matching the sideloader and OSC convention. Requires an institutional sign-off we have not yet obtained. |

### 13.3 Alignment with WG6 O2 and the O-Cloud IM

- **Collection is not standardised; exposure is.** No O-RAN or 3GPP document says
  how to read a CPU counter; a great deal is said about how the SMO consumes the
  result. Our agent therefore reads whatever is accurate, and the entire standards
  question lives in the sinks. This keeps U4 contributable independently of U3.
- **Interface split, stated explicitly because getting it wrong cost real time:**
  node/infrastructure CPU and energy → **O2**; gNB data volume (PDCP SDU) → **O1**;
  the EE KPI = DV ÷ EC → **rApp**, because it needs both and nothing specifies the
  join.
- **O-Cloud IM extension point:** our non-standard measurements ride in a
  `PollModeWorkload` measurement group carried via
  `MeasurementJobRequest.extensions`. The IM constrains `WriteableExtensions` to
  jobs where `preInstalledJob` is False; rApp-created jobs satisfy that.
- **Semantic transformation:** we capture at 1 Hz for research (spec default is
  300 s; the ES TR says intervals are typically minutes). Conformant export uses O2
  GA&P §3.9.10 semantic transformation to avg/min/max at a conformant interval;
  raw 1 Hz stays in files. Declared as deviation D4.

### 13.4 Proposed PM Dictionary contribution, concretely

`urn:ntust:bmw:pm-dict:ocloud-du:0.1.0`, resource type `ocloud-node-odu-7.2x`,
verified on joule / StarlingX 24.09 / kernel 6.6.0-1-rt-amd64. Three measurement
groups, each measurement carrying its ES TR clause reference **and its availability
status on real server hardware**, including the two the TR names that do **not
exist** (`ECnodeCore` / PP0 and `ECnodeUncore` / PP1), one that is only obtainable
**off-node** (`ECnodePlatform`, because the node cannot route to its own BMC), and
one that is **derivable only from both RAPL and Redfish together** (`ECnodeOther`).

That last point is the dictionary's real contribution: **neither source alone can
produce the TR's own metric set.** A dictionary that says so is more useful to an
implementer than one that lists metrics as though they were all readable.

### 13.5 The ask

**A1: Adopt the PM Dictionary profile (U1) as an OSC reference profile for an
O-Cloud node hosting a Split 7.2x O-DU.** We are not asking for normative status.
We are asking for a reference artefact to exist where the specification currently
points at an empty slot, so implementers stop inventing one privately.

**A2: Confirm the target project and mentor for U3 (`O2ims_InfrastructurePerformance`
on `pti-o2`).** We have a verify-before-build checklist and will not start until
we have confirmed against the running application whether stubs already exist. What
we need from the committee is a named reviewer in INF and a statement of whether
this belongs in `pti/o2` or as a separate component.

**A3: Accept the eight standards findings (U6) as feedback into WG6**, in
particular **S1**: ES TR Use Case 3 selects per-NF between C6 and C1, and on a
conformant O-DU node C6 does not exist: measured 0 residency on 26 runs, confirmed
by an independent hardware counter. If UC3 is to survive, it needs either a
different mechanism or an explicit statement that it does not apply to
low-latency profiles.

**A4: Tell us whether the two-tool split (§6) is the right shape for OSC**, or
whether the community would prefer one agent. Our position is that it is right and
that fusing them would degrade both, but this is a community architecture decision
and we will follow it.

**A5: Nothing yet on the code contributions (U4, U7).** We are not asking the
committee to take code that has not passed its own hardware regression gate
(§11.1). We will ask after Phase 2 (§14) is green. **This is deliberate**, and we
would rather say it than have it discovered.

---

## 14. Phased roadmap

Each phase names its **dependency**, the **gate** that closes it, and (the point
of the exercise) **what it proves**.

### Phase 0: Capture integrity ✅ DONE [I]

*Dependency:* none. *Landed:* completeness check with non-zero exit; run id parsed
from the agent's own stdout with a duplicate-id guard; `--meta` carrying
`rung`/`replicate` into the manifest; header-up-front file sink.
**Proves:** a run that produced nothing can no longer be silently counted, and one
physical run can no longer be reported under two rungs.

### Phase 1: Role model ✅ DONE [I]

*Dependency:* Phase 0. *Landed:* `agent/roles.py`; role-aware `threads.py` with
`role` and `socket` on every row; `roles.csv`; the manifest `roles` block;
`agent.main roles --json`. *Gate:* 96/96 unit assertions green, including the
mono no-regression tests and measured-fixture replay of the exact `(comm, cmdline)`
triples from the failed campaign.
**Proves:** the §11.2 failure (a sidecar being mistaken for the workload) cannot
recur silently. A declared-but-absent role is `missing`, loudly.

### Phase 2: Split rungs and the hardware regression 🔴 BLOCKED

*Dependency:* **a deployed gNB.** As of 2026-09-02 there is none: this is the
critical-path blocker for everything downstream.

*Work:* `capture.sh` gains `s0` to `s3` and split `D` rungs with role-set state checks
driven by `agent.main roles --json` (the shell must not re-implement matching); the
`nof_ues` gate making s2/s3 structurally distinct; `analyze.sh` and
`analysis/load.py` become deployment-aware, treat pkg0 as a measurement rather than
a control, and report per-socket DRAM; `socket_attribution()` joining `roles.csv`
against `power.csv`, **including per-socket *unattributed* watts**, so a large
socket-0 rise that the resolved roles cannot explain blocks the claim instead of
supporting it.

*Gates, in order:*
1. **Mono regression**: re-run OCUDU and OAI A to D and reproduce `finding.md` within
   ≤ 0.27 W. **If mono moves, stop.**
2. `capture.sh --check-only s2` prints resolved roles, pids, sockets and label
   without capturing.
3. OCUDU split ladder s0→s3→D; confirm `roles.csv` places `cu-up` on socket 0 and
   `du` on socket 1, and that `socket_attribution()` reproduces the measured pkg0
   rise.
4. Co-locate OAI CU-CP/CU-UP/DU on joule (`nodeName: joule`) and run the identical
   ladder; `du` must resolve to the `nr-softmodem` pid whose cmdline contains
   `/tmp/du.conf` and `cu-up` to `nr-cuup`, the cmdline disambiguation OCUDU's
   fixtures cannot exercise. Assert `complete=true` at every rung.

**Proves:** RQ3's attribution half (upgrading the socket-0 relocation from an
inference to a measurement) and settles §9.3, whether the relocation is a property
of splitting or of one deployment. **Both outcomes publish.**

### Phase 3: The EE KPI closes end-to-end 🟡 SPECIFIED

*Dependency:* Phase 2 gate 1 (mono regression), and the throughput leg.

*Work:* `LOAD_LOG_PATH` archiving of the iperf3 receiver JSON into the run
directory (byte-copy only, the agent parses nothing RAN-specific, exactly the
pattern already used for `gnb-config.yml`); `achieved_mbps()` and `efficiency()` in
the **analysis** layer, off the node; sideloader throughput and PTP ingested into
the same run window; the rApp join demonstrated live; role series shipped to
InfluxDB with sub-second timestamps; per-stack config-path provenance and a **hash**
of the archived config rather than a boolean; split `ENABLE_UNCORE` so `aperf/mperf`
survives the OAI PMU blackout (§11.5).

*Gate:* an EE KPI recomputable **from a run directory alone**, with no hand
assembly.
**Proves:** the O1↔O2 join (§6.3) works on real data, the answer to G5 and the
substance of U7. **Also the earliest point at which Instrument 2 (§3.3) can be
substantiated or abandoned**, since it needs fronthaul byte counters inside the
energy window.

### Phase 4: Standards exposure 🟡 SPECIFIED, verify-first

*Dependency:* Phase 3 (a stable schema to expose), plus the four verification steps
in `o2/README.md`: confirm the running `oran-o2` version, locate the `pti-o2`
source in the applied FluxCD app, check whether Performance types already exist as
stubs, and read O2 GA&P §3.9.5/§3.9.8 for the dictionary and semantic-transformation
rules. **Do not build until 1 to 4 are checked.**

*Work:* the MVP resource set (measurement-job create/list/get/delete, subscription
with FILE delivery) on `pti-o2`; the ICS updated from PLANNED to actual status per
resource.
**Proves:** RQ4, that per-socket, per-role O-Cloud energy can traverse the standard
O2 path, and precisely which clauses obstruct it.

### Phase 5: Generalisation 🟡 PLANNED

*Dependency:* Phases 2 to 4.

Second node (every number here is single-node); uplink sweeps; probing beyond the
delivered-throughput ceilings with a higher-capability UE or a DL-oriented TDD
pattern; the remaining provenance additions (RAPL power caps, `no_turbo`, per-core
idle-state `disable`); perf/uncore decoupled from the RAPL cadence to remove the
6-vs-29 sample asymmetry.
**Proves:** which of our findings are properties of a Split 7.2x O-DU and which are
properties of joule, the question a reviewer will ask first, and the one we
currently cannot answer.

---

## Appendix A: Source inventory

Everything read, read-only, before drafting.

**Repository `ocloud-telemetry-agent` (branch `main`, HEAD `8788e4d`; 7 files
modified, 3 untracked):**

| Source | Lines | What it is | Currency |
|---|---|---|---|
| `finding.md` | 802 | Campaign A results: Parts I to V, F1 to F16, the retracted UE-attach finding, data-quality notes, 16 next steps | Current for July; item 6 stale (C4) |
| `docs/findings.md` | 136 | Findings ledger: platform facts F1 to F20, method findings M1 to M6, results R1 to R7, standards findings S1 to S8, retractions, health H1 to H5 | Current; retraction row misleading (C2) |
| `docs/split-support-plan.md` | 933 | Split support plan rev. 2: 21 ranked findings, role model, rung design, test plan, implementation status | Current, authoritative on code state |
| `docs/BLUEPRINT.md` | 449 | Design blueprint: motivation, capture mechanics, O2 path, novelty, standards alignment, limitations | Monolithic-era framing (C6) |
| `docs/architecture.md` | 103 | Interface split, data flow, hostPID rationale, why files are authoritative | Monolithic-era framing (C6) |
| `docs/ics.md` | 55 | ICS with six declared deviations | Current |
| `README.md` | 164 | Project overview, quickstart, correctness rules, status | Headline claim stack-specific (C1) |
| `Installation and Running guide.md` | 390 | Operator guide | Not audited in detail |
| `ocloud-telemetry-agent-vs-sideloader.md` | 755 | Source-grounded method comparison, both repos pinned, with quantified defect list | Current |
| `influxDB/readme.md`, `o2/README.md` | 203, 38 | Shipper topology; O2 skeleton + verify-first checklist | Current |
| `agent/roles.py` | 398 | Role resolution: read in full | [I] |
| `agent/config.py`, `collectors/threads.py`, `core/run.py`, `core/sampler.py`, `sinks/filesink.py`, `main.py` | 67 / 182 / 139 / 90 / 88 / 432 | Read; role wiring, completeness, midpoint window, schemas verified against the plan | [I] |
| `scripts/capture.sh` | 158 | Read in full: **Phase 0 landed, split rungs absent** (C6) | [I] |
| `scripts/analyze.sh`, `tools/run_campaign.sh`, `analysis/load.py`, `toolview/` | - | Reporting/classifier layer; still monolithic-shaped | [P] |
| `tests/test_correctness.py` | 551 | **Executed 2026-09-04: 96 assertions, all pass** | [M] |
| `pm-dictionary/ocloud-du-pm-dictionary.json` | - | Proposed PM Dictionary profile | [I] |
| `deploy/`, `Dockerfile`, `pyproject.toml` | - | DaemonSet, RBAC, PSA namespace; zero collection dependencies | [I] |

**External:**

| Source | What it is |
|---|---|
| `telemetry-analysis/TELEMETRY_ANALYSIS.md` (921 lines) + `parse_telemetry.py` + `results/` (36 dumps) | Campaign B, 2026-08-27. Read in full. The RQ2 evidence base. |
| `nino-sideloader-service/` @ `e7b42e1` | Sideloader: `app.py`, `collectors/`, `actions/`, `utils/`, `Charts/`, Apache-2.0 `LICENSE` + `NOTICE`. Structure and licence verified directly. |
| `ravi-ethos-rApp/` | ETHOS rApp: README read; 17 endpoints on real logic, EE-KPI module built. |
| Drive: `ocloud-telemetry-agent-slides` (2026-09-02) | 10-slide deck; the closest surviving proxy for the missing planning document. |
| Web: Kepler/CNCF, Scaphandre, powerstat, POET, Bellal et al. (TGCN 2026), Shankaranarayanan et al. (arXiv 2603.04435), Hoffmann et al. (arXiv 2606.01931), TENORAN | §5. Two carry [U] caveats where we summarised rather than read in full. |

**Could not be located:** the *Research Baseline and Planning Document* itself
(§0.3).
