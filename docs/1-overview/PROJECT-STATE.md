# Project state

**Purpose:** what exists and works now, where it runs, and what is unknown.
**Status:** 2026-12-20, after the rounds R0, R1a, R1b, R6a and R2 (merged and deployed; one R2 item open: the old unit on joule). R3 is a `pti-o2` fork (TD88); its design and TD10 are approved by Ravi (2026-12-18), and it is deployed since 2026-12-18. R4, the FOCOM receiver (TD91), is live since 2026-12-19: `oran-o2` `24.09-25.perf2` and FOCOM 0.3.0. Open R4 items: L8, and the path from worker-0. R5 is live since 2026-12-19: ETHOS reads FOCOM first (since `9b257ee`, now `5b2a4cb`). Every part of the standard energy path is in use, with one production run and the 25 runs of the C1 repeat pilot (section 6). The FOCOM wait limit is 40 s, live since 2026-12-19 (ETHOS `5b2a4cb`); the 25 pilot runs used it, with no fallback. Open R5 item: the future of the shipper. Agent `2f030d1` (with `/metrics`) runs on joule and kepler in the StarlingX application since 2026-12-17 10:56 UTC, and the new shipper on galileo since 2026-12-15. Facts only. Plans are in [plan.md](plan.md), bugs in [tracker.md](../tracker.md).

**V** means verified in the code or by a command on 2026-12-14. **R** means recorded in an older document of this repository, not checked again. **L** means that Ravi read it on the live system on 2026-12-14.

## 1. Summary

The agent measures CPU and energy on a StarlingX node that runs a gNB. It runs on joule and kepler as a DaemonSet of the StarlingX application `ocloud-telemetry`, version `2f030d1`. It keeps 6 h of energy data in memory and answers window queries. The agent writes one folder of CSV and JSON files per run. A shipper copies the runs to InfluxDB, with the ETHOS run ID and job ID as tags when the run has them (TD63). The agent limits the size of the run folder. It can also compress old runs, but this is off at the start. Prometheus (application `ocloud-prometheus`, on a worker) scrapes the agent `/metrics` and the PDU collector. The O2ims performance API of the `pti-o2` fork reads this Prometheus and sends reports every 10 s. FOCOM stores them for 30 days and serves the energy of a window (R4). ETHOS takes the CPU and server energy of each run from FOCOM first, then from Prometheus, then from `/window` (R5).

## 2. Repository state

| Item | Value | |
|---|---|---|
| `main`, `origin/main` | `42b13fa` (V, 2026-12-19): the live R4 results, the R4 decisions, the conformance table, the R3 code round, deploy steps and live results, the O2ims performance design with the answers (R3, TD10), the PDU poll timestamps and the Prometheus hub (R2b, TD12, TD90), the plan after R2 (TD88, TD89), the record of the Prometheus deployment, Prometheus on the workers (TD87), the Prometheus image tag and the image scan gate, the Prometheus application (TD86), the record of the switch to the StarlingX application, `helm_repo: stx-platform` (TD85), lint fix of the chart, application image `2f030d1` and pull secret `default-registry-key` (TD84), agent code with `/metrics` (TD81, image `2f030d1` in use), the StarlingX application package (TD82, TD83), the rollout record and the data-path diagrams, the contract notes, the token check on for joule, the PDU collector, TD67 to TD87 | V |
| `bmwlab/main` | `9d8f4c9`, the lab branch, as of the last fetch (2026-12-19) | V |
| Branch `contract-notes-and-joule-auth` | Merged as `f0e8e43` and pushed. TB43 applied on joule on 2026-12-16 (Ravi). | V |
| Branch `pdu-collector` | Merged; `main` = `925302e`. Installed on galileo on 2026-12-16 (Ravi). | V |
| Branch `record-pdu-collector-install` | Merged as `94d331b`. | V |
| Branch `metrics-endpoint` | Merged as `2f030d1` and pushed. Rolled out on joule and kepler on 2026-12-17. | V |
| Branch `starlingx-app-package` | Merged as `e877a2c` and pushed to `origin`. Not deployed. | V |
| Branch `record-metrics-rollout-and-data-paths` | Merged as `6858058` and pushed. | V |
| Branch `starlingx-app-current-image` | Merged as `9cea935` and pushed. | V |
| Branch `starlingx-app-chart-lint` | Merged as `056b9be` and pushed. | V |
| Branch `starlingx-app-helm-repo` | Merged as `1b9f3c2` and pushed. | V |
| Branch `record-starlingx-app-switch` | Merged as `38f9599` and pushed. | V |
| Branch `prometheus-app` | Merged as `13a86b3` and pushed. | V |
| Branch `prometheus-app-image-tag` | Merged as `002738c` and pushed. | V |
| Branch `prometheus-on-workers` | Merged as `82ca41e` and pushed. | V |
| Branch `record-prometheus-deploy` | Merged as `735cc1a` and pushed. | V |
| Branch `plan-after-r2` | Merged as `a936610`. TD12 agreed, TD88 (`pti-o2` fork), TD89 (power-metrics, Proposed). | V |
| Branch `prometheus-hub` | From `main`. Prometheus as the hub (R2b): TD12 rewritten, TD90; retention 365 days, agent scrape 1 s, NodePort 30909 with basic auth from a hand-made Secret. Guide sections 9 and 10. TB50 fixed. Merged as `03751fa`; applied on 2026-12-18 (Ravi). | V |
| Branch `pdu-poll-timestamps` | From `main` (`93ac0cb`). The PDU collector gives each reading in `/metrics` its poll time; the record of the agreement with Prometheus. Merged as `8a5a19a` and pushed. Live on galileo since 2026-12-18. | V |
| Branch `o2ims-performance-design` | From `main` (`8a5a19a`). Documents only: TD10 decided (O2ims v13, API 2.3.0, GA&P v12 3.9), design of the `pti-o2` extension ([o2ims-performance-design.md](o2ims-performance-design.md)), approved with the answers of Ravi to Q1 to Q13 and five declared deviations. Merged as `6f57359` and pushed. | V |
| Branch `o2ims-performance-code-round` | From `main` (`6f57359`). Documents only: the R3 code round results, D6, the deployment path as built (design sections 10, 11.1, 12.3), TB51 to TB55, the runnable deploy steps and the live results (section 11.2). Merged as `1263c91` and pushed. | V |
| Branch `o2ims-docs-after-deploy` | From `main` (`1263c91`). Documents only: the v13 conformance table ([standards.md](standards.md), section 3), architecture sections 2 and 3, TB56 to TB58. Merged as `34af7b4`. | V |
| Branch `r4-decisions` | From `main` (`34af7b4`). Documents only: TD91, deviations D7 and D8, TB53 and TB55 to TB61, the R4 update steps (design section 10.12) and the results of the fork build (11.3). Merged as `2b84576` and pushed. | V |
| Branch `r4-live-results` | From `main` (`2b84576`). Documents only: the live R4 results (design section 11.4). Merged as `42b13fa` and pushed. | V |
| Branch `r5-live-results` | From `main` (`42b13fa`). Documents only: FOCOM as the first energy source of ETHOS (design section 11.5). Not merged. | V |
| Agent version | The short commit, written into the image at the build | V |
| Licence | Apache-2.0, copyright holder NTUST (`LICENSE`, `NOTICE`) | V |
| Tests | `python3 -m tests.test_correctness` passes, and 164 unit tests pass on Python 3.12 (2026-12-18). In the Python 3.9 image, 147 pass and 17 are skipped: the helm, rsync and PyYAML tests (TB50). `tools/test_classify.sh`: 9 pass. | V |

## 3. Components

| Component | State | Where it runs | |
|---|---|---|---|
| Collectors: cpuidle, procstat, rapl, threads, perf, redfish, topology, cpufreq, numa, uncore, health (11) | In the code | gNB node | V |
| Role model and role CPU per socket: `cu`, `du` or `gnb` ([architecture.md](architecture.md), section 5) | In the code, tested with recorded process names. Not deployed: image `2f030d1` reports only `gnb` | gNB node | V |
| Each CPU idle state in `cores.csv` (`idle_<state>_s`) | In the code, not deployed | gNB node | V |
| Role model on a deployed split gNB | Not run by 2026-09-04 | - | R |
| Run folder, manifest, completeness check. No gNB configuration archive (TD65). ETHOS records its own configuration. | In the code | gNB node | V |
| Agent: DaemonSet `2f030d1` of the StarlingX application, port 5010. RAPL loop, `/window`, `/catalog`, `/metrics`, chosen measurements | Application since 2026-12-17 10:56 UTC, checked with [starlingx-app.md](../3-operations/starlingx-app.md), section 7. Before it the kubectl DaemonSet: `2f030d1` since 2026-12-17 ([deploy-daemonset.md](../3-operations/deploy-daemonset.md), section 5.3), `f345716` since 2026-12-15, first version `b97eceb` since 2026-12-14. The token check is on since 2026-12-16 (TB43 applied by Ravi). | joule | V |
| Old agent service, code of commit `05da550`: `/etc/systemd/system/ocloud-telemetry-agent.service`, folder `/var/home/sysadmin/ocloud-telemetry-agent` | Installed, inactive and disabled; nothing of it runs. Port 5010 is the agent pod. Keep or remove: Ravi decides. kepler has no such unit and no host folder (2026-12-18). | joule | L |
| Run folders | 123: 122 older ones and the smoke run of 2026-12-14 | joule | V |
| `once` mode | In the code | gNB node | V |
| Capture scripts | Monolithic conditions only | joule | V |
| Run viewer (`toolview/`), pandas loader (`analysis/`) | In the code | any host with run files | V |
| Older shipper program `/root/ocloud-influx-shipper/influx-ship.py`, with `/root/ocloud-shipper-backup.tgz` | Unused, kept as the rollback | galileo | L |
| Shipper `ocloud-shipper.service`, version `f345716`: closed runs only, exact times, tags `ethos_run_id` and `job_id`, CPU rows only with `meta.ship_cpu` (TD63, TD64), `gnb-config.yml` not pulled. Sources joule (mirror `runs-mirror` through the link `mirrors/joule`) and kepler (`mirrors/kepler`, since 2026-12-15). | Running since 2026-12-15. Live proof: tags in `infra-telemetry`, no `ocloud_cpu` ([influx-shipper.md](../3-operations/influx-shipper.md), section 4.9). | galileo | L |
| Agent on kepler: DaemonSet `2f030d1` of the StarlingX application, port 5010, token required, health on | Application since 2026-12-17 10:56 UTC. Before it the kubectl DaemonSet: `2f030d1` since 2026-12-17, `f345716` since 2026-12-15, first version `b97eceb` since 03:18 UTC on 2026-12-15. | kepler | V |
| Run retention (TD61) | In use: limit 2048 MB, compression off. 122 runs used 12.16 MB. | joule | V |
| StarlingX application `ocloud-telemetry` (`charts/`, `stx-app/`, `tools/build_stx_app.sh`) | Applied on controller-1 since 2026-12-17 10:56 UTC, package from `1b9f3c2`, image `2f030d1` from `registry.local:9001`. Agent gap about 2 minutes. Checks passed: [starlingx-app.md](../3-operations/starlingx-app.md), section 7. An image override on 2026-12-20 failed: joule had no agent from about 07:53 to 08:17 UTC, no job ran (section 7.3 there). Package `24.09-2` with image `84e90e6` is built, not applied (section 7.1 there). | joule, kepler | V |
| StarlingX application `ocloud-prometheus` (`charts/ocloud-prometheus/`, `stx-app-prometheus/`) | Applied since 2026-12-18 07:27:54 UTC, package from `03751fa`: retention 365 days, agent scrape 1 s, NodePort 30909 with basic auth (TD90). Three targets up; `increase()` to `/window` ratio 1.0000 in six idle windows of 60 s, three on each node (recorded in the session report; raw output not kept); data from before the change kept (TD86, TD87). Guide: [prometheus-app.md](../3-operations/prometheus-app.md). | worker-0 or worker-1 | V |
| PDU collector (`pdu_collector/`): server and RU power from PDU outlets 1, 2, 3, 6, 12, read-only, `/window` and `/metrics` on port 5020 | Running since 2026-12-16 06:46:52 UTC (Ravi), version `8a5a19a` with the poll timestamps since 2026-12-18, poll 5 s, PDU user `ravi` with role `view`, certificate pinned (TD75 to TD80). First-day checks passed on 2026-12-17 ([pdu-collector.md](../3-operations/pdu-collector.md), section 5.1). Next: 1 s polling on 2026-12-23, plan in [pdu-collector.md](../3-operations/pdu-collector.md), section 6. The 5 s poll removes 3.5 % of the server slope k in the C1 pilot, calculated over n = 5 deployments ([pdu-slope-bias.md](../4-reports/pdu-slope-bias.md)). Open fault: TB63 | galileo | V |
| PM dictionary | Proposal, version 0.2.0. A test compares it with the catalog. | - | V |
| O2 performance data model (`o2/`) | Data model only, no service | - | V |
| Agent CPUs | Both agent pods carry `app.starlingx.io/component: platform`, `Cpus_allowed_list` 0-1,4,8,12, the platform cores of `system host-cpu-list` (2026-12-18) | joule, kepler | L |
| O2ims performance API (`pti-o2` fork, TD88): `~/pti-o2-performance`, `main` at `528dac3` (5 commits on tag 2.0.4), published at https://github.com/ontherays/pti-o2-performance (remote `origin`; push to `upstream` disabled). Image `bmw.ece.ntust.edu.tw/ravi/pti-o2-performance:c74f3c5`, chart `v2.0.4-perf.2+STX.stx`, application `24.09-25.perf2` (`~/oran-o2-24.09-25.perf2.tgz`, md5 `20f5cf9419ce73857e21891171aa2b5b`). Rollback package: `~/oran-o2-24.09-25.perf1.tgz`, md5 `87d15ebce926e8d846cc6aac68a9bef2` | API in use since 2026-12-18, `perf2` since 2026-12-19 11:43:00 UTC (Ravi). Both preinstalled jobs RUNNING. The FOCOM inventory and alarm paths are unchanged (design section 11.4). Built with 104 unit tests and 42 local checks. | StarlingX, pod `o2api` in `oran-o2`, on worker-1 | V |
| FOCOM report receiver: FOCOM 0.3.0, repository `o2-focom-nfo` | Live since 2026-12-19 13:15:11 UTC (Ravi), subscription `f7f07521-3102-4a0f-815c-e38abb8978ce`. L2, L3, L4, L6 and L7 pass (design section 11.4; L2, L3 idle, L4 and L7: recorded in the session report; raw output not kept). | SMO, zhongkui | V |
| ETHOS energy source: FOCOM, then Prometheus, then `/window`, for each level and for the whole run. ETHOS `5b2a4cb` | Live since 2026-12-19. Wait limit for FOCOM: 40 s, live since 2026-12-19 (ETHOS `5b2a4cb`), restart at about 15:51 UTC. The FOCOM block was healthy after the restart. The 25 runs of the C1 repeat pilot used the 40 s limit, with no fallback. | KVM | V |

## 4. Energy source

| Fact | |
|---|---|
| The agent reads `/sys/class/powercap/intel-rapl:*/energy_uj` only, with no direct MSR read for energy. | V |
| Each domain is keyed by its sysfs folder. The socket comes from the folder index. | V |
| A counter wrap is corrected with `max_energy_range_uj`. | V |
| joule has the domains package and DRAM per socket. It has no core, uncore or platform domain. | R |
| Platform power comes from Redfish, read on another host. | R |

## 5. Environment

| Item | joule | kepler |
|---|---|---|
| Role | gNB node, all results so far | Second gNB node, where the UE attaches. Agent in use. Shares RU-B with the DGX Spark (L). |
| StarlingX | 24.09, `oran-o2` `24.09-25.perf2` since 2026-12-19 (V) | unknown |
| Kernel | 6.6.0-1-rt-amd64 (R) | unknown |
| CPUs | 32, isolated odd CPUs 3 to 31 (R) | 32, isolated odd CPUs 3 to 31 (L) |
| Sockets | DU on socket 1, control on socket 0 (R) | 2. All isolated CPUs are on socket 1 (L). |
| RAPL domains | package and DRAM per socket (R) | package and DRAM per socket (L) |
| OCUDU DPDK cores | odd CPUs 3 to 31 (R) | odd CPUs 3 to 31 (R) |
| CPUs of the agent pod | 0, 1, 4, 8, 12. CPU 1 is on the DU socket (L). | 0, 1, 4, 8, 12. CPU 1 is on the DU socket (L). |
| Fronthaul VF | `0000:ca:01.3` (V, code default) | `0000:ca:11.2`, VF 2 of `enp202s0f1`, NUMA node 1 (L) |
| PTP | domain 24, socket `/var/run/ptp4l-ptp-fh` (L) | domain 24, socket `/var/run/ptp4l-ptp-fh` (L) |
| Run folder | exists, 123 runs (V) | made by the kubelet on 2026-12-15. One smoke run (V). |

Addresses and paths are in [lab-parameters.md](../3-operations/lab-parameters.md).

## 6. Results so far

| Result | Source |
|---|---|
| Energy ladders for OCUDU and OAI monolithic, and for the OCUDU split (July 2026) | [findings.md](../4-reports/findings.md) |
| Platform facts, method rules and standards findings | [findings-ledger.md](../4-reports/findings-ledger.md) |
| August 2026 campaign: the split runs recorded the O1 sidecar, not the DU. The energy values are not affected. | [osc-contribution.md](osc-contribution.md), section 11.2 |
| Smoke test of the new agent on joule, 2026-12-14, no monolithic gNB process. 30 s window: package-0 64.26 W, package-1 66.45 W, coverage 1.0, clock offset -0.002 s. | `~/o2-evidence/2026-12-14-telemetry-r1b/smoke/` on the KVM |
| Smoke test on kepler, 2026-12-15, no monolithic gNB process. 30 s run window: package-0 63.72 W, package-1 63.87 W, dram 2.60 W and 2.86 W, coverage 1.0. PTP offset -2 ns. | `~/o2-evidence/2026-12-15-telemetry-kepler/` on the KVM |
| Idle DRAM power: joule 0.44 W and 0.70 W (2026-12-14), kepler 2.60 W and 2.84 W (2026-12-15), about 5 times higher. Package power is about 64 W per socket on both. Not explained yet. | tracker, section 3 |
| PDU collector, first `/window` from the KVM, 2026-12-16, 70 s window, kepler idle: kepler 239.6 to 239.9 W (coverage 1.0), joule "server power not metered yet", RU-A 33.0 to 33.2 W, RU-B 29.4 to 29.9 W | Ravi; [pdu-collector.md](../3-operations/pdu-collector.md), section 1 |
| In the same 30 s window, OCUDU runs had 6 samples and OAI runs had 29. | [osc-contribution.md](osc-contribution.md), section 10.6 |
| Energy method of July and August 2026: the mean of the sample `watts`, not summed joules. TB1 does not change these values. | `scripts/analyze.sh:25-26`, and `parse_telemetry.py:286-308` of the analysis folder `telemetry-analysis` |
| perf and uncore were on for OCUDU and off for OAI. The OCUDU means thus come from fewer samples. | `scripts/capture.sh:48-54` |
| First production run with the energy from FOCOM, kepler, 2026-12-19, job `j-20261219T151558Z`. CPU and server from FOCOM in both windows, coverage 1.0. FOCOM to Prometheus 1.000000 to 1.000011, FOCOM to `/window` 0.999677 to 1.000015. Baseline and traffic: server 251.171 W and 261.577 W, RU-B 39.269 W and 41.739 W, site 290.440 W and 303.316 W. One run only. The earlier run `j-20261218T091910Z` had the same job plan, but another TDD pattern and another CU image. The design section has the differences in watts. | `~/o2-evidence/2026-12-19-ethos-focom-production-run/`; [o2ims-performance-design.md](o2ims-performance-design.md), section 11.5 |
| C1 repeat pilot. Job `j-20261219T161712Z` (2026-12-19, 16:17 to 17:35 UTC), C1 (OAI CU and OAI DU, `oai-cudu`) on kepler with RU-B: 5 deployments, 5 DL loads, 25 runs, no failure. Mean of 5 deployments, 95 % half-width: EE total at the server ±0.17 to 0.26 %; EE incremental at the server ±36.37 % at 100, ±16.89 % at 300, ±2.17 % at 600, ±7.79 % at 900 and ±2.73 % at 1300 Mbit/s offered (saturated, 1231.58 achieved). The server baseline differs between deployments: 250.24 to 251.00 W, p = 0.007 (5 groups of 5 windows). PDU polling 5 s, ascending load order, one pairing, one session. | `~/o2-evidence/2026-12-20-c1-repeat-pilot/`; `ravi-ethos-rApp-doc`, `docs/thesis/energy-efficiency-findings.md`, section 3.4 |

## 7. Unknown

| Unknown | Tracked in |
|---|---|
| perf and uncore in the pod | tracker, section 3 |
| Total point count of one re-shipped August run (overwrite already shown by one `condition` value) | tracker, section 3 |
| Retention of the InfluxDB buckets `infra-telemetry` and `ethos-results` | Ravi reads it in the InfluxDB UI |
| Cause of the DRAM power difference between joule and kepler | tracker, section 3 |
| kepler second power cord, if any | Ravi checks. Until then kepler server power is PDU outlet 6 only. |
| Path from worker-0 to FOCOM, size of the FOCOM store after 24 h (L8), and L2 and L3 at a PDU interval of 1 s | tracker, section 3 |

## 8. Change log

| Date (UTC) | Change |
|---|---|
| 2026-12-14 | First version. R0: split work committed, docs restructured, decisions and tracker recorded. |
| 2026-12-14 | R0 follow-up: the lab guide improvements of 2026-11-19 moved into the operations documents. `NOTICE` added. |
| 2026-12-14 | R1a: telemetry contract version 1, condition vocabulary and measurement IDs written. Live state of joule, galileo, StarlingX and kepler recorded. |
| 2026-12-14 | R1b: TD54, TD56, TD57, TD59 and TD60 agreed. Module design written. Settings of the agent service on joule recorded. |
| 2026-12-14 | R1b branch 1: new agent, tests, image and DaemonSet built (TD58 agreed). The code on joule is commit `05da550` with one changed default. Next step: Ravi merges and deploys. |
| 2026-12-14 | R1b branch 2: run retention (TD61 agreed, compression off at the start), shipper fixed (TD12 changed and agreed), one condition vocabulary in the scripts, smaller agent fixes. joule: the run folder is on `/var`, 122 runs use 17 MB (Ravi). Next step: Ravi merges, updates the image and the shipper. |
| 2026-12-14 | Agent `b97eceb` deployed on joule as a DaemonSet (Ravi), old unit disabled. Smoke test passed. Deployment guide rewritten: all `kubectl` steps run on the KVM. Next step: the shipper update on galileo. |
| 2026-12-15 | Shipper update steps for galileo rewritten: backup, required mark check (passed: 2544 marks, 0 runs without a mark), link to the existing mirror, rollback. Tracker: `regcred` closed, TB48, joule cleanup checklist. Two diagrams of Ravi added to architecture.md (machines and data paths, one test run). Next step: Ravi updates galileo. |
| 2026-12-15 | kepler onboarding prepared: VF 2, PTP domain 24, health on, token required, no gNB configuration archive. The run folder is made when missing, which restarts the joule pod once at the apply. Same image `b97eceb`. Next step: Ravi merges and deploys from the KVM. |
| 2026-12-15 | Agent `b97eceb` deployed on kepler (Ravi, 03:18 UTC). CPU affinity 0, 1, 4, 8, 12: TD7 check closed. Smoke test passed from the KVM. New open check: idle DRAM power of joule and kepler. Next step: the ETHOS part sets the kepler site profile. |
| 2026-12-15 | Two galileo update attempts rolled back (Ravi): a pasted placeholder, then rsync code 23 on unreadable `gnb-config.yml` copies. Fixes: rsync leaves out `gnb-config.yml` (TB37), manual runs through `systemd-run`, guides with one variables block and no placeholders. Open check: the points of one re-shipped August run (264). Next step: Ravi reinstalls the shipper with section 4. |
| 2026-12-15 | Read-only study of the ETHOS code (`1742dcc`). TD62 to TD66 agreed: one capture for each ETHOS run, tags `ethos_run_id` and `job_id`, CPU rows only on request, no configuration archive, no index file. Branch `ethos-ids-and-config-archive-removal`: agent, shipper, contract, tracker section 5 (ETHOS part requirements). Next step: Ravi merges, updates the image on joule and kepler, then reinstalls the shipper on galileo. |
| 2026-12-15 | Rollout of `f345716` (Ravi): agent on joule and kepler, `/healthz` shows `f345716` on both. New shipper on galileo, source joule. Live proof run `20261215T050117Z-tag-check-b19a75`: `ocloud_power` 152 and `ocloud_thermal` 57 values with the ETHOS tags, no `ocloud_cpu`. Older program kept as the rollback. Next step: the ETHOS part (tracker, section 5) and the 264-point total. |
| 2026-12-15 | kepler added to the shipper (Ravi): galileo's shipper key on kepler, `SHIP_SOURCES` with joule and kepler. The kepler smoke run shipped 203 points, as InfluxDB shows. Decisions of Ravi: one variables block in the 4 operations guides (`host-service.md` now has all three hosts), and `ship_cpu` off by default, on only for a chosen run. Next step: the ETHOS part and the 264-point total. |
| 2026-12-16 | Phase A of R2 and R6a approved (Ravi). TD67 to TD74: Prometheus on the controllers, joule server power not metered until the cord move, PDU poll 5 s then 1 s, `regcred` kept, mirror kept, token check on joule now, R6a before R2, label "rest of server (incl. power-supply loss)". Branch `contract-notes-and-joule-auth`. Next step: Ravi merges and applies [deploy-daemonset.md](../3-operations/deploy-daemonset.md), section 6.1. |
| 2026-12-16 | PDU collector built (branch `pdu-collector`): JSON-RPC read allowlist, outlet allowlist, step integration into `/window`, reasons for joule (not metered) and the 50 W floor, back-off, Wh cross-check, fake-PDU tests. Guide and API written. Next step: Ravi merges, makes the view-only PDU user and installs it on galileo. |
| 2026-12-16 | TB43 applied on joule by Ravi: `/healthz` `auth_required` true, `/catalog` 401 without the token and 200 with it, ETHOS catalog `agent_reachable` true, kepler unchanged. Switch removal from the code after one week (TD72). `pdu-collector` rebased on `f0e8e43`, with certificate pinning to the PDU (TD80) and 27 collector tests. |
| 2026-12-16 | PDU collector `925302e` installed on galileo (Ravi): service active and enabled, `/healthz` `925302e`, `/metrics` 401 without the token, `/window` with the expected idle values. Incident: the first start used the `admin` account (06:28 to 06:31 UTC); nothing was written. Guide fixed: `>|`, password rule, pin as 64 digits read from two hosts, account check, firewall check, wait 75 s, setup map. Next steps: event log after one hour, Wh check after 24 h. |
| 2026-12-17 | R2 started. Branch `metrics-endpoint`: agent route `/metrics` with RAPL energy and role CPU counters, newest sample time, sampler errors and an info gauge (TD81), no power gauge. A scrape reads kept totals only. Next step: Ravi merges, builds an image and runs [deploy-daemonset.md](../3-operations/deploy-daemonset.md), section 5.2. |
| 2026-12-17 | R2 branch `starlingx-app-package`: Helm chart with the objects of `deploy/base`, FluxCD application `ocloud-telemetry` 24.09-1 without a plugin, build script, render and tarball tests (TD82, TD83). Next step: Ravi merges, then follows [starlingx-app.md](../3-operations/starlingx-app.md). |
| 2026-12-17 | `/metrics` image `2f030d1` rolled out on joule and kepler (Ravi) and checked: 401 without the token, 4 energy lines per node, ratio 1.0000 to `/window` over 60 s on both nodes (recorded in the session report; raw output not kept). PDU collector, first day: event log clean, 0 failed polls, energy ratios 0.9996863 to 1.0000674 (ratios recorded in the session report; raw output not kept). StarlingX application merged in `e877a2c`, not deployed. Next step: the switch to the application ([starlingx-app.md](../3-operations/starlingx-app.md)). |
| 2026-12-17 | Switch checks for the StarlingX application done (Ravi): controller-1 active, Kubernetes v1.29.2, Flux APIs and chart repository as in the package, no application yet. Image repository made public (TD84). Branch `starlingx-app-current-image`: image `2f030d1`, pull secrets `default-registry-key` then `regcred`, switch guide updated. Next step: the switch. |
| 2026-12-17 | The first `system application-upload` failed at `helm lint`: the chart default image tag was empty. The agents kept running. Branch `starlingx-app-chart-lint`: tag fallback to appVersion `2f030d1`, a lint test, a lint step in the build script, upload before the removal of the kubectl objects. Next step: upload again. |
| 2026-12-17 | Second upload passed; the apply stalled on the Flux HelmChart ("no chart name found"): StarlingX published the chart to `helm_charts/starlingx`, the HelmRepository reads `stx-platform`. Aborted, agents restored with `2f030d1` at 10:39:52 UTC, gap about 11 min. Branch `starlingx-app-helm-repo`: `helm_repo: stx-platform` (TD85), test, build check, guide gates. Next step: the redo. |
| 2026-12-17 | Switch to the StarlingX application done (Ravi): redo of the failed record, package from `1b9f3c2`, upload 10:55:19, `applied | completed` 10:56:18 UTC, agent gap about 2 min. Pods run `2f030d1` from `registry.local:9001`, DaemonSet managed by Helm; `/healthz`, `/catalog`, ETHOS catalog and the `/metrics` ratio 1.0000 checked on both nodes (ratio recorded in the session report; raw output not kept). Next step: the Prometheus chart. |
| 2026-12-17 | Branch `prometheus-app`: Prometheus `v3.13.7` as the StarlingX application `ocloud-prometheus` on a controller (TD86), pod discovery of the agents, the PDU collector as a static target, 5 s scrape, 20 GiB volume, 30 days. The build script gates both applications and finds no Secret. Next step: Ravi merges, then the install. |
| 2026-12-17 | TD86 agreed (Ravi): own Flux object name, pod discovery. The Prometheus volume claim stays after a remove (`helm.sh/resource-policy: keep`). Checks by Ravi: controller label and taint match the chart; collector and joule agent `/healthz` 200 from controller-1. Next step: Ravi merges, then the install. |
| 2026-12-17 | First upload of `ocloud-prometheus` (from `13a86b3`, 14:16 UTC) refused: "charts specify no docker images." StarlingX reads image tags from the values and the static overrides, and the tag was empty. Branch `prometheus-app-image-tag`: tag `v3.13.7` in the overrides, an image scan gate in the build script for both applications. Next step: Ravi merges, deletes the failed record and uploads again. |
| 2026-12-17 | Second upload of `ocloud-prometheus` passed (14:55:20 UTC); the apply stalled: the pod on controller-0 found no multus plugin (no pod network there, TB49). Abort, remove and delete by Ravi; the claim stayed. Branch `prometheus-on-workers`: placement on worker-0 or worker-1 (TD87). Next step: Ravi merges, checks the volume attachment, then the redo. |
| 2026-12-17 | `ocloud-prometheus` applied on a worker (Ravi): third upload from `82ca41e`; the apply stalled, because controller-0 held the volume and could not clean up the old pod. Abort, remove, volume ID check, empty claim deleted, apply again: `applied | completed` 15:57:48 UTC. Three targets up, ratio 1.0001 (recorded in the session report; raw output not kept), data kept after a restart. The old PV stays held by controller-0 (TB49). Branch `record-prometheus-deploy`. Next step: TD12 and the open R2 items. |
| 2026-12-18 | Plan after R2 (branch `plan-after-r2`): platform cores and kepler without the old form checked (Ravi); joule keeps the old unit disabled, Ravi decides. TD12 agreed: Prometheus does not feed InfluxDB. TD88 agreed: R3 is a `pti-o2` fork from 2.0.4, by an `oran-o2` image override. TD89 proposed: power-metrics as a cross-check in R6. kepler idle states as joule (F21). Next step: the specification files for R3. |
| 2026-12-18 | Branch `prometheus-hub` (R2b): Prometheus as the hub agreed (Ravi). TD12 rewritten, TD90 (NodePort 30909, basic auth; R3 adds a second user). Guide section 9 for the change on the running application, section 10 for the web page. TB50 fixed (scan tests skip without PyYAML). |
| 2026-12-18 | R2b Prometheus part applied (Ravi): package `03751fa` applied at 07:27:54 UTC on worker-1, gap about 2 min, 401 without login and 200 with it, six idle windows of 60 s at ratio 1.0000 (recorded in the session report; raw output not kept). Branch `prometheus-hub-results` records it. |
| 2026-12-18 | Server power from Prometheus against the PDU collector `/window`: 0.9999 to 1.0001 at idle (recorded in the session report; raw output not kept), 0.99765 in the traffic window of one kepler run (Ravi). Cause: Prometheus stored the PDU values at the scrape time. Branch `pdu-poll-timestamps`: the collector publishes the poll time. |
| 2026-12-18 | Branch `o2ims-performance-design`: TD10 decided by Ravi (O2ims v13, API 2.3.0; GA&P v12 3.9 model; Prometheus as the store, a PSM in the fork, FOCOM as subscriber, NOTIFICATION every 10 s with raw samples). Design written: base `pti-o2` tag 2.0.4 (`6748085`), chart `012ba01`, full v13 API, tables, PSM, report JSON, dictionary with 3GPP PEE (TS 28.552 V20.4.0 5.1.1.19), deployment by image override. Next: Ravi answers the open questions. |
| 2026-12-18 | Branch `o2ims-performance-design`: Ravi answered Q1 to Q13; design approved. Path `/o2ims-infrastructurePerformance/v2` (v13 3.1.2, 3.7.2). The 24.09 chart puts `o2app.conf` in a ConfigMap, so the Prometheus password is a Secret mounted in `watcher` by one chart change (application update). Deviations D1 to D5 declared. Open: Q14, the build of the application tarball. Next step: Ravi merges; then the R3 code round. |
| 2026-12-18 | R3 code round (fork `~/pti-o2-performance`, branch `performance-api`): performance API 2.3.0, dictionary routes, tables, two preinstalled jobs, report service in `watcher`; 82 unit tests and 21 local checks pass. Shipped package repacked as `24.09-25.perf1` with chart `v2.0.4-perf.1+STX.stx` and image `473f272`; D6 added. Nothing pushed or deployed. Next: Ravi runs design section 10. |
| 2026-12-18 | R3 review (Ravi): `auto_downgrade: "false"` kept; TB52 check before and after each platform patch; TB51 to a later chart round. Deploy steps made runnable (design section 10): FOCOM's O2ims material is only in its pod on zhongkui, so the O2ims checks run there; L1 compares the IMS subscriptions; ETHOS lock and NFO checks before the update. Postgres data is on the volume `oran-o2-db-pv` and survives the pod recreate. New TB53 (server certificate to 2027-01-15, as read on 2026-11-02) and TB54. |
| 2026-12-18 | R3 deployed (Ravi): image pushed and public, Prometheus user `o2ims`, `oran-o2` updated to `24.09-25.perf1` (13:25:02 to 13:27:06 UTC). L1 and L5 pass, both jobs RUNNING, 8 reports in sequence every 10 s (design section 11.2). TB52 baseline recorded, TB53 open (high), new TB55 (no log line for a sent report). Next: R4, the FOCOM receiver, with the live check L3 against `/window`. |
| 2026-12-19 | Branch `o2ims-docs-after-deploy`: v13 conformance table of the deployed API: 10 rows conform (apart from D1), 9 deviate, 0 are not implemented. Three differences were not declared: TB56 to TB58 (Ravi decides). Architecture sections 2 and 3 show Prometheus and the performance API in use. Next: L4 with the test receiver if Ravi wants it before R4, then R4. |
| 2026-12-19 | R4 decisions (Ravi): TD91, D7, D8. Fork branch `r4-fork-build`: `c74f3c5` (callback token, no redirects, log line, selectors, configuration PATCH; 104 unit tests and 42 local checks pass) and `528dac3` (package `24.09-25.perf2`: SMO CA in `watcher`, pod on worker-0 or worker-1). TB53 closed (certificate valid to 2029-02-06). New TB59 to TB61. Nothing pushed or deployed. Next: Ravi runs design section 10.12. |
| 2026-12-19 | R4 live (Ravi): `24.09-25.perf2` in use since 11:43:00 UTC, pod on worker-1; one rollback by mistake between two updates (tracker, section 2.1). FOCOM 0.3.0 receives the reports since 13:15:30 UTC. Energy from FOCOM in three idle windows on kepler: ratio 1.000000 to Prometheus and 0.999981 to 1.000174 to `/window`. L2, L3, L4, L6 and L7 pass (L2, L3 idle, L4 and L7: recorded in the session report; raw output not kept). Branch `r4-live-results`. Next: L8, then R5. |
| 2026-12-19 | R5 live: ETHOS `9b257ee` reads the CPU and server energy from FOCOM first. One production run, job `j-20261219T151558Z`, used the whole path (design section 11.5). Corrected: the PDU poll timestamps are live since 2026-12-18, and TB56, TB57 and TB60 are tested offline only. Branch `r5-live-results`. Next: the merge of `focom-wait-limit`, L8, and L2 and L3 at a PDU interval of 1 s. |
| 2026-12-19 | Audit of the energy claims, documents only (branch `energy-evidence-audit`). Each claim now gives its number of windows or runs and its conditions. Finding: the runs of `j-20261218T091910Z` and `j-20261219T151558Z` have different TDD patterns and CU images, so their power difference is not run-to-run variation. No meter accuracy check exists (TD89). Evidence table, limits and proposed repeats: `ravi-ethos-rApp-doc`, `docs/thesis/energy-efficiency-findings.md`, section 1.2. Next: Ravi decides the number of repeats. |
| 2026-12-19 | The FOCOM wait limit is 40 s, live since 2026-12-19 (ETHOS `5b2a4cb`), restart at about 15:51 UTC (Ravi). No production run has used it yet. The fork `pti-o2-performance` is published on GitHub, `main` `528dac3`. Before the push, a count found no private key and none of the three secret values in our commits. Results with no kept raw output are marked, and [plan.md](plan.md), section 3, has the evidence rule. Branch `forty-second-wait-live`. Next: one production run with the 40 s limit, L8, and L2 and L3 again with kept raw output at a PDU interval of 1 s. |
| 2026-12-20 | C1 repeat pilot recorded (25 runs, section 6), documents only, branch `pilot-repeatability`. FOCOM was the source in all 50 windows, with no fallback. Decisions of Ravi on the repeats, the load order, the energy policy and the RU power, and the next steps in order: [plan.md](plan.md), section 2.1. Next: the ETHOS energy policy and the `config_hash` fix. |
| 2026-12-20 | Sweep design decided (Ravi), branch `sweep-design-decisions`: pairing names C1 to C4, leading results, 8 loads, 5 repeats with an extension to 10 ([plan.md](plan.md), section 2.1). Built, not deployed: the agent roles `cu` and `du` and each idle state, branch `cpu-roles-and-idle-states`. Cause of the low server slope and the plan for 1 s PDU polling: branch `pdu-slope-investigation`. Next: merge, the agent image, then 1 s polling on 2026-12-23. |

## 9. References

- [architecture.md](architecture.md), [design.md](design.md), [plan.md](plan.md), [tracker.md](../tracker.md).
