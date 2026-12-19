# Tracker

**Purpose:** the status of the rounds, the known bugs and the open checks.
**Status:** current on 2026-12-19. Update this file in every round.

## 1. Rounds

The scope of each round is in [plan.md](1-overview/plan.md).

| Round | Status | Branch | Merged commit | Notes |
|---|---|---|---|---|
| R0 | merged | `split-role-support`, `docs-structure-and-plan`, follow-up `port-lab-doc-updates` | `9edb53d` | The follow-up moved in the lab document work of 2026-11-19 and added `NOTICE`. |
| R1a | merged | `telemetry-contract-v1` | `fb6f44c` | Documents only: contract, condition vocabulary, live state |
| R1b, branch 1 | merged, in use on joule | `window-query-and-catalog` | `74dd246` | RAPL thread, window query, catalog, measurements for each run, token check, DaemonSet. |
| R1b, branch 2 | merged, replaced in use by `f345716` | `run-retention-and-shipper-fixes` | `b97eceb` | Run retention, shipper fixes, smaller agent fixes. Smoke test passed on 2026-12-14. |
| kepler onboarding | merged, agent in use on kepler | `kepler-onboarding` | `f240bf7` | In use since 2026-12-15 03:18 UTC, image `b97eceb`. Smoke test passed: [deploy-daemonset.md](3-operations/deploy-daemonset.md), section 4.5. Shipper on kepler since 2026-12-15: [influx-shipper.md](3-operations/influx-shipper.md), section 4.10. |
| ETHOS IDs and archive removal | merged, in use on joule, kepler and galileo | `ethos-ids-and-config-archive-removal` | `f345716` | Agent on both nodes and shipper on galileo since 2026-12-15 (Ravi). Live proof: tags `ethos_run_id` and `job_id` in InfluxDB, no `ocloud_cpu`. Shipper sources joule and kepler since 2026-12-15. |
| R6a, branch 1 | merged, applied on joule | `contract-notes-and-joule-auth` | `f0e8e43` | Contract notes, token check on for joule (applied 2026-12-16), TD67 to TD74 |
| ETHOS part | in progress | - | - | Main session, in the ETHOS repository. At `db599c5` ETHOS makes one capture for each run and reads `/window` (`execution/energy_capture.py`). |
| Console part | not started | - | - | Console session, in the console repository |
| R2, StarlingX application | applied on controller-1 since 2026-12-17 10:56 UTC, checked | `starlingx-app-package`, `starlingx-app-current-image`, `starlingx-app-chart-lint` (`056b9be`), `starlingx-app-helm-repo` (`1b9f3c2`), all merged | `1b9f3c2` | Image `2f030d1` from `registry.local:9001`. Checks: [starlingx-app.md](3-operations/starlingx-app.md), section 7. Next: the Prometheus chart. |
| R2, Prometheus application | applied on a worker since 2026-12-17 15:57:48 UTC, checked | `prometheus-app`, `prometheus-app-image-tag`, `prometheus-on-workers`, `record-prometheus-deploy`, all merged | `735cc1a` | Application `ocloud-prometheus`, image `v3.13.7`, scrape every 5 s of the agents and the PDU collector, 20 GiB volume (TD86), on worker-0 or worker-1 (TD87). Three targets up, ratio 1.0001 to `/window`, data kept after a restart. Guide: [prometheus-app.md](3-operations/prometheus-app.md), sections 6 and 8.1. |
| R6a, PDU collector | merged, installed, running at 5 s | `pdu-collector` | `925302e` | Collector on galileo since 2026-12-16 06:46:52 UTC (TD75 to TD80). Guide: [pdu-collector.md](3-operations/pdu-collector.md). |
| R6a, install record | merged | `record-pdu-collector-install` | `94d331b` | Live install results, guide fixes, setup map section |
| R2, metrics endpoint | merged, rolled out on joule and kepler on 2026-12-17, checked | `metrics-endpoint` | `2f030d1` | Agent route `/metrics` (TD81). Record: [deploy-daemonset.md](3-operations/deploy-daemonset.md), section 5.3. |
| R2 | done except one item | - | - | Prometheus applied and checked. Platform cores met: CPUs 0, 1, 4, 8, 12 on joule and kepler (V, 2026-12-18). Old TD58 form: met on kepler; on joule the old unit `ocloud-telemetry-agent.service` is installed, inactive and disabled. Open, Ravi decides: (a) keep it disabled as the TD58 fallback, or (b) remove the unit file and the old folder later. TD12 agreed 2026-12-18. Branches in [plan.md](1-overview/plan.md), section 2. |
| R2b | Prometheus part done: applied and verified on 2026-12-18 | `prometheus-hub`, `prometheus-hub-results` | `03751fa` | Prometheus as the hub (TD12, TD90): retention 365 days, agent scrape 1 s, NodePort 30909 with basic auth. Applied at 07:27:54 UTC on worker-1; all six comparison windows at ratio 1.0000. Results: [prometheus-app.md](3-operations/prometheus-app.md), section 9. Open: the ETHOS backend (Main session) and the comparison month. |
| R2b, PDU poll timestamps | committed, not deployed | `pdu-poll-timestamps` | - | The collector gives each energy and power reading in `/metrics` its poll time. Prometheus stored the PDU values at the scrape time, up to 5 s after the poll: ratio 0.99765 on a kepler load step, 0.9999 to 1.0001 at idle (2026-12-18). Record: [prometheus-app.md](3-operations/prometheus-app.md), section 11. Next: Ravi deploys on galileo. |
| R3 design | approved by Ravi on 2026-12-18, merged | `o2ims-performance-design` | `6f57359` | Documents only. TD10 decided from O2ims v13 and GA&P v12. Design: [o2ims-performance-design.md](1-overview/o2ims-performance-design.md). Answers Q1 to Q14 and the deviations D1 to D6 in its section 12. |
| R3 | deployed 2026-12-18 | `performance-api` in `~/pti-o2-performance`, merged; docs `o2ims-performance-code-round`, merged; docs `o2ims-docs-after-deploy` | fork `849662d`, docs `1263c91` | Applied on StarlingX since 2026-12-18 13:27:06 UTC (Ravi). L1 and L5 pass, reports arrive every 10 s: [o2ims-performance-design.md](1-overview/o2ims-performance-design.md), section 11.2. Commits `473f272` (code, 82 unit tests pass), `95d661a` (shipped package), `849662d` (chart patch, package). Image `bmw.ece.ntust.edu.tw/ravi/pti-o2-performance:473f272`, pushed and public. Chart `v2.0.4-perf.1+STX.stx`, application `24.09-25.perf1`, tarball md5 `87d15ebce926e8d846cc6aac68a9bef2`. Open items: (1) conformance table, closed 2026-12-19 ([standards.md](1-overview/standards.md), section 3); (2) live report samples against Prometheus (L2), moves to R4 with L3; (3) L4, recovery after a receiver stop of 2 minutes, possible before R4 with the test receiver; (4) TB56 to TB58, Ravi decides. Next: R4. |
| R4 | not started, next | - | - | In `o2-focom-nfo`. FOCOM receiver that stores the report samples, on the performance routes of the fork (NodePort 30205). It includes the live checks L2 (report samples against Prometheus) and L3 (energy against `/window`). |
| R5 | not started | - | - | In the ETHOS repository. Next: R4. |
| R6 | not started | - | - | Agent RAPL, Redfish and StarlingX power-metrics on the same runs (TD89, Proposed). Next: Ravi decides the TD89 preconditions. |

## 2. Bugs and later fixes

Statuses: open, planned R\<n\>, fixed, won't fix (with the reason). An ID is never used again. Planned rounds are proposals until Ravi confirms them.

Sources: **review** = review of 2026-12-10. **split plan** = split support plan of 2026-09-02. **R0** = found in this round on 2026-12-14. **R1a** = found in the contract round on 2026-12-14. **R1b** = found while branch 1 was built on 2026-12-14. Every line reference was checked on the branch of its round. The agent rows that are "fixed" in R1b are in use on joule since 2026-12-14. The shipper rows take effect only after the update on galileo. References to `influxDB/influx.py` mean commit `74dd246`.

| ID | Found | Component and bug | File:line | Severity | Status | Planned round | Fixed in |
|---|---|---|---|---|---|---|---|
| TB1 | review | Sampler: perf and uncore run after the energy window, inside the same loop. The sum of `joules` is not the energy of the run. The perf, IPC and memory bandwidth windows do not overlap the RAPL window. | `agent/core/sampler.py:74-85`, `agent/collectors/uncore.py:169-203` | high | fixed | R1b | branch `window-query-and-catalog`: RAPL has its own loop |
| TB2 | review | Threads: the collector is dropped for the life of the agent if no gNB runs at agent start. Confirmed on the agent of joule (Ravi, 2026-12-14): threads is skipped. | `agent/main.py:77-90`, `agent/collectors/threads.py:51-52` | high | fixed | R1b | branch `window-query-and-catalog`: the role search runs all the time |
| TB3 | review | Redfish: the number of power supplies is stored as watts. | `agent/collectors/redfish.py:94-100`, used at `:105-110` | high | fixed | R1b | branch `run-retention-and-shipper-fixes`: no power value from `PowerSubsystem`. `avg_watts` is then empty, not wrong. |
| TB4 | review | Labels: two schemes. C means "UE, no traffic" in one script and "iperf" in the other. InfluxDB keeps only the first letter. TD56 settles the names: [telemetry-contract.md](2-interfaces/telemetry-contract.md), section 5. | `scripts/capture.sh:58-63`, `tools/run_campaign.sh:12-17`, `influxDB/influx.py:102-106` | medium | fixed | R1b | branch `run-retention-and-shipper-fixes`: both scripts write the canonical IDs. `analyze.sh` and the shipper map the old labels. |
| TB5 | review | Shipper: the unit and the launcher run `influx-ship.py`. The repository file is `influx.py`. | `influxDB/ocloud-ship.service:10`, `influxDB/ship_influx.sh:15` | medium | fixed | R1b | branch `run-retention-and-shipper-fixes`: one name, `influx_ship.py`. A test compares the unit and the launcher with the file. |
| TB6 | review | Shipper: timestamps have 1 s resolution, so samples can overwrite each other. String fields are not escaped. | `influxDB/influx.py:59-68`, `:80` | medium | fixed | R1b | branch `run-retention-and-shipper-fixes`: time from the run start and `t_offset_s`, in nanoseconds. Tags and strings are escaped. |
| TB7 | review | The default of `GNB_CONFIG_PATH` differs between the code and the DaemonSet. A run then logs "NOT reproducible". | `agent/config.py:38-39`, `deploy/daemonset.yaml:45-46` | low | closed | R1b | branch `run-retention-and-shipper-fixes`: one default. Branch `ethos-ids-and-config-archive-removal`: the archive and `GNB_CONFIG_PATH` are removed (TD65). |
| TB8 | review | Stop: the wait (interval x 3 + 5 s) can be shorter than one slow loop (assumed). A late write then opens the CSV file again after the close. | `agent/main.py:291-292`, `agent/sinks/filesink.py:48-59` | medium | fixed | R1b | branch `window-query-and-catalog`: a closed run ignores late rows |
| TB9 | review, corrected in R0 | If the isolated CPU set is empty, uncore reads the C-states of all CPUs. The other part, perf skipped without a reason, is fixed in R1b branch 1. | `agent/collectors/uncore.py` | low | fixed | R1b | branch `run-retention-and-shipper-fixes`: `hw.cstate` is unavailable without isolated CPUs. |
| TB10 | review | Port 5010 is also the port of `cpu_service.py`. There is no collision: `cpu_service.py` does not run, and the agent owns port 5010 (Ravi, 2026-12-14). | `agent/config.py:60` | medium | won't fix (closed, no fault) | R1a | - |
| TB11 | review | The REST API has no authentication. The pod runs as root with SYS_ADMIN, PERFMON, SYS_PTRACE and hostPID. A POST writes to a host path. | `agent/api/rest.py:32-46`, `deploy/daemonset.yaml:18`, `:28-35` | high | fixed | R1b | branch `window-query-and-catalog`: bearer token; only the capability PERFMON. The token check is off on joule until TB43 |
| TB12 | review | Redfish: TLS verification is off by default. | `agent/collectors/redfish.py:25`, `:31` | medium | fixed | R1b | branch `run-retention-and-shipper-fixes`: `REDFISH_VERIFY_TLS` is true by default. The probe has `--ca-file` and `--insecure`. |
| TB13 | review | Health: the VF drop count is read by position in the text. | `agent/collectors/health.py:171-172` | low | fixed | R1b | branch `run-retention-and-shipper-fixes`: the column is found by its name. |
| TB14 | review | The PM dictionary lists metrics that the agent does not collect, and units that differ. Full list: [metrics-catalog.md](2-interfaces/metrics-catalog.md), section 7. | `pm-dictionary/ocloud-du-pm-dictionary.json:63-67`, `:93-94` | medium | fixed | R1b | branch `run-retention-and-shipper-fixes`: dictionary 0.2.0. A test compares it with the catalog. |
| TB15 | review | The time stamp of an O2 record is its creation time, not the measurement time. | `o2/measurement_job.py:39` | low | planned R3 | R3 | - |
| TB16 | review | Threads: the socket comes from the last CPU at the end of the window. Threads that start in the window are dropped. | `agent/collectors/threads.py:140-149` | low | partly fixed | R1b | branch `run-retention-and-shipper-fixes`: threads born in the window are counted. The socket still comes from the last CPU of each 1 s sample, so a move inside a sample counts for the new socket. A thread that ends in the window loses its last part. |
| TB17 | review | The documents disagreed with the code: InfluxDB shipper listed as not built, wrong bucket name, 10 collectors in place of 11, missing folders, wrong script path, an OCUDU result stated as general. | old `README.md`, `docs/BLUEPRINT.md`, `docs/architecture.md` | medium | fixed | R0 | branch `docs-structure-and-plan` |
| TB18 | R0 | Roles: the restart record is kept for the life of the agent. After one gNB restart, every later run reports `roles_restarted`. | `agent/roles.py:251-252`, `agent/main.py:231-283` | medium | fixed | R1b | branch `window-query-and-catalog`: restarts belong to one run |
| TB19 | R0 | Health in the pod: the image has no `iptables-save`, so there is no check of the firewall. R1b branch 1 added `pmc` and the host network. The PTP part is fixed in TB45. | `Dockerfile`, `agent/collectors/health.py` | medium | won't fix in the pod (Ravi, 2026-12-14) | R1b | `iptables-save` needs the capability `NET_ADMIN` (tested on the KVM, 2026-12-14). That capability can also change the firewall of the host, so it is too strong for a check. The PTP part is fixed in TB45. |
| TB20 | R0 | perf: the start probe has no timeout. A hang on OAI is on record (findings F7). | `agent/collectors/perf.py:38-41` | medium | fixed | R1b | branch `window-query-and-catalog`: perf test only at the start of a detailed run, with a time limit |
| TB21 | R0 | `/snapshot` always blocks for about 6 s and samples several times. Its description says one sample. | `agent/api/rest.py:54-62` | low | fixed | R1b | branch `window-query-and-catalog`: route removed |
| TB22 | R0 | Redfish: the columns `watts` and `capacity_watts` are always empty in the agent output. | `agent/collectors/redfish.py:105-110`, `agent/sinks/filesink.py:29-30` | low | planned R1b | R1b | - |
| TB23 | R0 | `capture.sh` hides the error text of the agent. | `scripts/capture.sh:119-122` | low | planned R1b | R1b | - |
| TB24 | split plan | The scripts have no split conditions. Condition A passes while an OCUDU split runs, because no process is named `gnb`. `DEPLOYMENT` is free text. Conditions A to C ignore the rate argument. Package-0 is called a control in every case. | `scripts/capture.sh:58-82`, `:117`, `:159`, `scripts/analyze.sh:23`, `tools/run_campaign.sh:112-148` | high | planned R1b | R1b | - |
| TB25 | split plan | OAI runs archive the OCUDU configuration and record `gnb_config_archived: true`. | `scripts/capture.sh:54`, `agent/config.py:38-39` | medium | closed | - | Branch `ethos-ids-and-config-archive-removal`: no run archives a configuration (TD65). |
| TB26 | split plan | OAI runs have no delivered frequency, because one switch turns off all uncore data. | `scripts/capture.sh:54`, `agent/collectors/uncore.py:173-177` | medium | planned R1b | R1b | - |
| TB27 | split plan | Roles, threads and Redfish tables are not shipped to InfluxDB. | `influxDB/influx.py:118-182` | low | planned R2 | R2 | - |
| TB28 | split plan | The manifest has no RAPL power limits, no turbo state, no idle-state settings per core and no hash of the configuration. | `agent/collectors/topology.py:36`, `:100-121` | low | planned R1b | R1b | - |
| TB29 | split plan | The agent is not pinned to a CPU, and its own CPU cost is not recorded (TD7, TD47). | `scripts/capture.sh:119`, `deploy/daemonset.yaml` | medium | planned R2 | R2 | - |
| TB30 | split plan | The loader reads 5 of 11 tables. The viewer has no roles table. The reports leave out DRAM. | `analysis/load.py:16`, `toolview/show.py`, `scripts/analyze.sh:25-26` | low | planned R1b | R1b | - |
| TB31 | split plan | Health is checked only at the run start. A PTP loss in the run is not visible. | `agent/main.py:268-274` | low | planned R1b | R1b | - |
| TB32 | split plan | No check of the spread between repeated runs, or of the thread placement. | `scripts/analyze.sh:47-50` | low | planned R1b | R1b | - |
| TB33 | R0 | The launcher names files that do not exist (`GUIDE.md`, `ship.sh`). | `influxDB/ship_influx.sh:5-7`, `:20` | low | fixed | R1b | branch `run-retention-and-shipper-fixes`: the launcher names only files that exist. |
| TB34 | R0 | The capture scripts are not executable in git, but their help text starts them directly. | `scripts/capture.sh:4`, `scripts/analyze.sh:4` | low | planned R1b | R1b | - |
| TB35 | split plan | The achieved data rate is not stored with the run (TD45). | `agent/sinks/filesink.py:13-39` | low | open | R5 or later | - |
| TB36 | R0 | Report text is out of date: the retraction of the busy-poll claim is not valid for OAI, and next step 6 of the findings is done. The reports are frozen, so Ravi decides. | `docs/4-reports/findings-ledger.md`, `docs/4-reports/findings.md` | low | open | Ravi decides | - |
| TB37 | R0 | Shipper: there is no exclude rule for `gnb-config.yml`, and any rsync error stops the shipping cycle. If that file is not readable, nothing is shipped. Confirmed on galileo on 2026-12-15: nine joule runs of 2026-08-27 hold a copy that `sysadmin` cannot read (rsync code 23). | `influxDB/influx.py:208-222` | medium | fixed | R2 | branch `run-retention-and-shipper-fixes`: an rsync error stops only its own node. Branch `shipper-skip-unreadable-config`: rsync leaves out `gnb-config.yml`, which nothing on galileo reads. Any other rsync error still stops the node. |
| TB38 | R0, updated in R1a | Shipper: a run is marked as shipped after its first successful copy. `summary.json` is not checked, so this also happens while the run is active, and for a run with no rows yet. The later samples are then never shipped. | `influxDB/influx.py:186-188`, `:225-246` | high | fixed | R1b | branch `run-retention-and-shipper-fixes`: only closed runs are shipped, and a changed run is shipped again. |
| TB39 | R0 follow-up, 2026-12-14 | The lab documents of 2026-11-19 disagreed with the code: the pod capabilities left out SYS_ADMIN, the capture scripts had their old place in the repository root, and the launcher was called `ship.sh`. | `deploy/daemonset.yaml:31-35`, `scripts/`, `influxDB/ship_influx.sh` | low | fixed | R0 follow-up | branch `port-lab-doc-updates` |
| TB40 | R1a, 2026-12-14 | The agent that runs on joule has perf and uncore on (Ravi, 2026-12-14). Every capture now has the gap of TB1. ETHOS refuses an OAI capture with 409. | `agent/config.py:40-48`, `agent/main.py:92-107` | high | fixed | R1b | branch `window-query-and-catalog`: perf and uncore run only in a run that asks for them |
| TB41 | R1a, 2026-12-14 | The R0 documents described the DaemonSet as the deployment in use on joule. The agent in use is a systemd service. | `docs/3-operations/deploy-daemonset.md`, `docs/1-overview/architecture.md` | medium | fixed | R1a | branch `telemetry-contract-v1` |
| TB42 | R1a, 2026-12-14 | `run_campaign.sh` uses the label `B-gnb-idle` when it cannot read the UE count. A run with an attached UE can then look like a run without a UE. `C-iperf` also does not prove an attached UE. | `tools/run_campaign.sh:133-146` | medium | fixed | R1b | branch `run-retention-and-shipper-fixes`: an unknown UE count, or iperf without a UE, stops `run_campaign.sh`. |
| TB43 | R1b, 2026-12-14 | Remove the switch `AUTH_REQUIRED` after ETHOS sends the token (TD57). | `agent/config.py`, `deploy/base/nodes.yaml` | medium | in progress | R6a | Token check on for joule: merged as `f0e8e43` and applied on 2026-12-16 (Ravi, [deploy-daemonset.md](3-operations/deploy-daemonset.md), section 6.2). Pending: remove the switch from the code after one week, not before 2026-12-23 (TD72). |
| TB44 | R1b, 2026-12-14 | The agent runs perf as a test when it starts, before any request. It does this also when OAI uses the PMU. | `agent/collectors/perf.py:38-41`, `agent/collectors/uncore.py:143-151` | medium | fixed | R1b | branch `window-query-and-catalog`: no PMU access at the agent start |
| TB45 | R1b, 2026-12-14 | PTP check in the pod: `ptp4l` sends its answer to the socket path of `pmc`. That path existed only in the pod, so the offset stayed unknown. | `deploy/base/daemonset.yaml`, `agent/collectors/health.py` | medium | fixed | R1b | branch `window-query-and-catalog`: host folder `/run/ocloud-telemetry` for the client socket. A restart of `ptp4l` still needs a pod restart: see [deploy-daemonset.md](3-operations/deploy-daemonset.md), section 8 |
| TB46 | sideloader comparison, row A3, 2026-12-14 | Redfish: if a BMC has only `PowerSubsystem`, `watts` is the number of power supplies. This is the same fault as TB3. | `ocloud-telemetry-agent-vs-sideloader.md:645`, `agent/collectors/redfish.py` | high | fixed | R1b | with TB3 |
| TB47 | R1b, 2026-12-14 | Update the sideloader comparison document with the R1b corrections (optional). | `ocloud-telemetry-agent-vs-sideloader.md` | low | open | Ravi decides | - |
| TB48 | galileo update, 2026-12-15 | Shipper: one `MIRROR_DIR` for all nodes. A node cannot have its own mirror path, so galileo uses the link `mirrors/joule -> ../runs-mirror` (option B, agreed by Ravi). Option A: an optional mirror path for each node. | `influxDB/influx_ship.py:77-83`, `:239`, `:273` | low | open | when kepler joins the shipper | - |
| TB49 | Prometheus apply, 2026-12-17 | controller-0 has no multus plugin in `/var/opt/cni/bin`; 9 pods without host network are `Pending` there (2026-12-17). Platform issue: report to the StarlingX admin; not ours to change. The Released PV `pvc-907776f2-d056-4018-a168-8098e56557e8` (20 GiB) stays held by controller-0 since 2026-12-17; the StarlingX admin cleans it up together with the multus fix. | StarlingX controller-0 | medium | open | - | - |
| TB50 | Python 3.9 test run, 2026-12-18 | Tests: in `python:3.9-slim`, `test_starlingx_image_scan_finds_the_agent_image` and `test_starlingx_image_scan_finds_the_prometheus_image` failed. The image scan imports `yaml`, and the image has no PyYAML. Same result on `main` at `a936610`. The build on the KVM was not affected (PyYAML present). | `tools/stx_image_scan.py:10` | low | fixed | R2b | branch `prometheus-hub`: both tests skip without PyYAML, as the helm tests skip without helm |
| TB51 | R3 code round, 2026-12-18 | The shipped `oran-o2` chart holds two hard-coded credentials: the database password in the container environment and a default helm user password. The fork keeps them unchanged; no new file copies them. | chart `templates/deployment.yaml:127`, `values.yaml:83` | medium | open | a later chart round, outside R3 (Ravi, 2026-12-18) | - |
| TB52 | R3 code round, 2026-12-18 | D6 has a limit: sysinv reads `auto_update` from the bundle table, so a later StarlingX `oran-o2` bundle with a higher version replaces the fork. | sysinv `conductor/manager.py:8089` | medium | open, check decided | before and after each platform patch | Ravi, 2026-12-18: check the StarlingX `oran-o2` bundles before and after every platform patch. Steps: [o2ims-performance-design.md](1-overview/o2ims-performance-design.md), section 10.11. Baseline 2026-12-18 (Ravi): only `oran-o2-24.09-25.tgz` in `/usr/local/share/applications/helm`; `oran-o2` `24.09-25.perf1` applied. |
| TB53 | R3 deploy steps, 2026-12-18 | The `oran-o2` server certificate was valid to 2027-01-15 when it was read on 2026-11-02. After that date, FOCOM and every O2ims client fail the TLS check. | `o2-focom-nfo` `docs/3-reports/2026-11-02-integration-investigation.md`, section 8.3 | high | open | before 2027-01-15 | Check from the KVM: `echo \| openssl s_client -connect 10.10.10.2:30205 2>/dev/null \| openssl x509 -noout -enddate` |
| TB54 | R3 deploy steps, 2026-12-18 | The `o2-focom-nfo` verify guide calls `/api/v1/ims/${OCLOUD_ID}/health` with the O-Cloud id. FOCOM looks up its own random IMS record id (`75b9f216-1a49-40be-8973-468cf9b28790`), so that call gives 404. | `o2-focom-nfo` `docs/4-deployment-guide/04-verify-ims-and-dms.md:70`, `focom/routes/ims.py` | low | open | the `o2-focom-nfo` session | - |
| TB55 | R3 live checks, 2026-12-18 | The watcher log shows no report service lines: a grep for perf, report, subscription, deliver and callback found none. The code logs only failed deliveries, so an operator cannot see a working delivery. | fork `o2ims/performance/delivery.py:63,70`, `psm.py:110` | low | open, proposed | Ravi decides | Proposal: one INFO line for each sent report, with the subscription ID, the sequence and the HTTP status. No code yet. |
| TB56 | R3 conformance check, 2026-12-19 | Attribute selectors of the lists differ from v13. (a) A GET without a selector must leave out `measuredResources` and `collectedMeasurements` (jobs) and the measurement definitions (dictionaries). The fork returns them. For dictionaries, `exclude_default` also has no effect. (b) An invalid selector must give 400. The fork ignores it. | v13 3.7.4.2.3.2, 3.7.4.5.3.2, 3.2.4.16.3.2; fork `o2ims/performance/views.py` (`select_fields`, `PerformanceDictionaries`) | low | open | Ravi decides: correct it in the next fork build, or declare it | A correction changes the default answer, so do it before FOCOM uses these lists (R4). |
| TB57 | R3 conformance check, 2026-12-19 | PATCH of the configuration returns all attributes. v13 says that the response holds only the changed ones. | v13 table 3.7.4.4.3.4-2; fork `o2ims/performance/service.py` (`patch_config`) | low | open | Ravi decides, as TB56 | - |
| TB58 | R3 conformance check, 2026-12-19 | The dictionary routes are below `/o2ims-infrastructureInventory/v1`. v13 sets the major version 2 and the name `O2ims_infrastructureInventory`. D1 covers only the performance name. The base `pti-o2` 2.0.4 has this path, and FOCOM uses it for the inventory. | v13 3.2.2, 3.2.4.15.2; fork `o2ims/performance/views.py` | low | open | Ravi decides. Proposal: declare it, because a new path breaks FOCOM | - |

### 2.1 Incidents

| Date (UTC) | Event | Outcome |
|---|---|---|
| 2026-12-15 03:27 to 03:33 | galileo update, first attempt. The placeholder `<galileo-address>` of the guide was pasted as text, so no file was copied. The settings got `MIRROR_DIR=/root/ocloud-influx-shipper/mirrors` and a `SHIP_SOURCES` line with the text `<joule-address>`. The older program then started. It reads `MIRROR_DIR`, pulled the 123 joule runs into `mirrors/` and shipped them again. | Ravi restored the settings and the unit from `/root/ocloud-shipper-backup.tgz`. The 123 copies are in `/root/ocloud-shipper-quarantine-20261215/` (kept). The older program takes the point times from the run data, so the points were probably overwritten, not doubled (assumed: open check in section 3). Fix: guides with variables and no placeholders. |
| 2026-12-15 03:41 to 03:46 | galileo update, second attempt. The new shipper ran. rsync ended with code 23: nine joule runs (`20260827T125615Z` to `20260827T130806Z`, `A-ocudu-no-gnb`) hold a `gnb-config.yml` that `sysadmin` cannot read. The new shipper took the joule pull as failed, so the test run `20261215T034210Z-shipper-check-2407fc` reached the mirror but was not shipped. | Ravi rolled back to the older program, which shipped that run (741 points). Fix: TB37. |
| 2026-12-15 | A manual run with `set -a; . /etc/ocloud-shipper.env` fails in bash: the unquoted `RSYNC_RSH=ssh -o ...` makes bash run `-o` as a command. systemd reads the same line correctly. | Fix: `ship_influx.sh` starts the shipper with `systemd-run`, so systemd reads the file (tested on the KVM with systemd 255). |

| 2026-12-16 06:28 to 06:46:52 (14:28 to 14:46:52 CST, Ravi's times) | PDU collector, first start on galileo. The credentials file held the `admin` account by mistake. Ravi stopped the collector at 06:31, wrote the view-only user `ravi`, and started it again at 06:46:52. | Nothing was written to the PDU: the code allowlist sends only read calls (`pdu_collector/client.py`, `check_call`). Guide fix: the account check before the first start, [pdu-collector.md](3-operations/pdu-collector.md), section 4. The PDU event log check confirms it (section 3). |
Facts of the same day (Ravi): the marks in the galileo mirror are plain-text times (2544 checked). The new shipper therefore leaves these runs out as runs of the older shipper (`influxDB/influx_ship.py:204-214`, `:311-316`). One stray file `runs-mirror/.shipped` is at the top level. It stays, because the shipper reads only folders.

## 3. Open checks

Ravi runs these checks later. Answers of 2026-12-14 are in [PROJECT-STATE.md](1-overview/PROJECT-STATE.md) and [lab-parameters.md](3-operations/lab-parameters.md).

| Topic | Question | How to check |
|---|---|---|
| joule, galileo | Compression stays off (TD61) until the comparison of old and new runs is done. That comparison needs the August runs as folders, because `analyze.sh` reads folders only. The galileo mirror holds all 123 joule runs (Ravi, 2026-12-15). | After the comparison, set `RUNS_COMPRESS_AFTER_DAYS=30` in `deploy/base/nodes.yaml` |
| joule | Comparison of old and new runs of the same condition | Compare the watts. Then do the cleanup of section 3.2. |
| joule | Do perf and uncore work in the pod? | One short detailed run without an OAI gNB |
| StarlingX | Version of `oran-o2` | Show the application on the active controller |
| StarlingX | CPU assignment of joule and kepler | List the host CPUs and their functions on the active controller |
| StarlingX | Which taints do the nodes have (a radio taint is planned)? | Describe the nodes |
| joule, kepler | Idle DRAM power on joule (0.44 W and 0.70 W, 2026-12-14) is about 5 times lower than on kepler (2.60 W and 2.84 W, 2026-12-15). Package power is about 64 W per socket on both. Settle this before any DRAM number is published. | Ravi records the joule CPU model with `lscpu`. Then compare DRAM with an August joule run of the same condition. |
| galileo, InfluxDB | Did the second shipment of the 123 joule runs (section 2.1) overwrite the points, or double them? One August run, for example `20260827T104134Z-D-ocudu-iperf-100M-fbf56c`, must still show its single count of 264 points. Partial result (Ravi, 2026-12-15): the run has one `condition` value, `D`, so the second shipment overwrote the points. The total count is still to be read. The quarantine folder on galileo stays until this check passes. | Ravi reads the total with the Flux query of the investigation of 2026-12-15 (one field per measurement, `group()`, `count()`) |
| galileo | Which older runs in InfluxDB are cut short (TB38)? | Compare the number of points of some runs with the rows in their CSV files |
| Publication | Do the energy numbers in the August conference paper equal the numbers of the campaign reports? The reports use the mean of `watts`, not summed joules: see [PROJECT-STATE.md](1-overview/PROJECT-STATE.md), section 6. The paper is not on this host. | Ravi compares the energy table of the paper with the reports |
| Contract | Settling time after a deploy or an attach before a baseline window opens | Capture the power after a deploy and find when it is stable |
| Contract | Who owns the PMU in a mixed configuration of OAI and OCUDU functions? | Run the mixed configuration and look for a perf hang |
| Findings | OCUDU idle CPU use differs: near 0 % in findings F6, and 14.6 to 14.8 % in August | Compare the run configurations and the calculation |
| Split | Does the role model work on a deployed split gNB? | Run the gates in [plan.md](1-overview/plan.md), section 6.3 |
| PDU collector | Resolution of the PDU Wh counter (assumed 1 Wh) | `outletSensorResolution` in the PDU web interface or MIB |
| PDU collector | PDU event log after the first hour, from 2026-12-16 07:47 UTC: `ravi` logs in once per start, no switch, no setting change by `ravi` or `admin` | Ravi, PDU web interface, [pdu-collector.md](3-operations/pdu-collector.md), section 5.1. Done (Ravi, 2026-12-17): clean, one login of the view-only account for each start. |
| PDU collector | Wh cross-check after 24 h, from 2026-12-17 06:47 UTC: `outlet_meter_energy_ratio` from 0.99 to 1.01 | [pdu-collector.md](3-operations/pdu-collector.md), section 5.1. Done (Ravi, 2026-12-17): all four outlets from 0.9996863 to 1.0000674. |
| PDU collector | Poll every 1 s, not before 2026-12-23, and only if the event log is clean (TD69) | [pdu-collector.md](3-operations/pdu-collector.md), section 6 |
| joule | Move joule's active power supply to outlet 3, then set `state = connected` (TD68) | Ravi; [pdu-collector.md](3-operations/pdu-collector.md), section 7 |
| StarlingX application | The Flux API versions (`source.toolkit.fluxcd.io/v1`, `helm.toolkit.fluxcd.io/v2`) and the chart repository address `http://192.168.206.1:8080/helm_charts/stx-platform` come from the `r/stx.10.0` sources, not from the lab cluster | [starlingx-app.md](3-operations/starlingx-app.md), section 2 |
| StarlingX application | Does `system application-remove` keep the namespace `ocloud-telemetry` and its token Secret? The namespace is not a resource of the application (TD83). | The rollback of [starlingx-app.md](3-operations/starlingx-app.md), section 8.1, first line on the KVM |
| ETHOS, InfluxDB | Before the shipper write to InfluxDB is removed, move the ETHOS freshness check (`ravi-ethos-rApp` `readiness/freshness.py`) off the `infra-telemetry` bucket. After the write stops, the bucket gets no new data and the check would fail. | A change in the ETHOS repository, before the removal of the shipper write |
| StarlingX application | The first upload left an unused copy of the chart in the starlingx Helm repository on the controller. Remove it only after checking how StarlingX cleans its repositories. | A StarlingX source or document that names the clean-up of `helm_charts/starlingx` |
| StarlingX application | regcred is kept only for the kubectl rollback path. | Remove it only when the kubectl rollback of [starlingx-app.md](3-operations/starlingx-app.md), section 8.2, is no longer needed |
| Agent image | Next image: remove the leftover /tmp file from the build (the CA bundle left by a pip step). | The next image build; check that `/tmp` of the image holds no `.pem` file |
| kepler | Does kepler have a second power cord? Until then its server power is outlet 6 only. | Ravi checks the rear of kepler |
| Agent | Remove the switch `AUTH_REQUIRED` from the code, not before 2026-12-23 (TB43, TD72) | A code round on a new branch |
| Repository | decide whether the sideloader comparison stays (bmwlab commit 8817b80 deletes it) | Ravi decides |
| Repository | Does anything outside the repository use the old folder name `sripts`? | Search the clone on joule, the cron entries and the shipper folder on galileo |

### 3.1 Decisions closed on 2026-12-15

| Topic | Decision of Ravi (2026-12-15) | Where it applies |
|---|---|---|
| Shipper key for kepler | galileo's key `/root/.ssh/joule_key` serves joule and kepler. The file name says joule, but it is the shipper key of galileo. Done: sources joule and kepler. | [influx-shipper.md](3-operations/influx-shipper.md), sections 4.7 and 4.10 |
| Variables block | The 4 operations guides (`deploy-daemonset.md`, `host-service.md`, `influx-shipper.md`, `run-a-measurement.md`) start with one variables block with the real values of `lab-parameters.md`. The commands below it use only these variables, with no `<...>` placeholder. | The 4 guides, section 0. `host-service.md` now also holds `GALILEO` and `KEPLER`. |
| `ship_cpu` | CPU rows go to InfluxDB only for a run that Ravi chooses to observe. The default is off. No script sets `meta.ship_cpu`. | [run-a-measurement.md](3-operations/run-a-measurement.md), section 6.1; [telemetry-contract.md](2-interfaces/telemetry-contract.md), section 6.3; TD64 |

### 3.2 joule cleanup checklist

Planned after about one week of runs and the comparison of old and new runs. Ravi runs it. Remove nothing without his OK. Do each verify step first.

| Item | Verify first | Backup | Action |
|---|---|---|---|
| Old agent folder `/var/home/sysadmin/ocloud-telemetry-agent` | The DaemonSet pod runs, and the old unit is disabled | `~/joule-agent-copy-2026-12-14.tgz` on the KVM: list it with `tar -tzf` | Remove the folder |
| Old unit `/etc/systemd/system/ocloud-telemetry-agent.service` | `systemctl is-enabled ocloud-telemetry-agent` prints `disabled` (disabled since 2026-12-14) | Copy the unit file to the KVM first, and compare the copy | Remove the file, then `systemctl daemon-reload` |
| `/mnt/debugging-logs/runs` | - | - | Keep: the run folders |
| `/mnt/debugging-logs/gnb-config.yml` | - | - | Keep: the file of Ravi |
| `/run/ocloud-telemetry` | - | - | Keep: the pod needs it (TB45) |

## 4. Tracked elsewhere

These items have no TB number here.

| Repository | Item |
|---|---|
| `o2-focom-nfo` | The example RAPL sidecar |
| `o2-focom-nfo` | The FOCOM kubeconfig route |
| StarlingX cluster | `regcred`: closed. Ravi replaced the secret in `ravi-ns` on 2026-12-14, and it works. The secret in `nfo` belongs to the image of another user, not to this project. Do not change it. |
| ETHOS | The requirements of the ETHOS part: section 5 |

## 5. ETHOS part requirements

The Main session builds these in the ETHOS repository (TD52). This repository does not change ETHOS. References are for `ravi-ethos-rApp` at commit `1742dcc` (read on 2026-12-15).

| # | Requirement | Today | Reference |
|---|---|---|---|
| E1 | Send `job_id` and `session_run_id` in `meta` | Not sent | `execution/capture_client.py:125-162` |
| E2 | One capture for each ETHOS run in the campaign flow (TD62) | Only the manual routes `/runs/{id}/capture/*` start a capture | `api/routers/execution.py:1369-1640`, `campaign/runner.py` |
| E3 | `/window` for each traffic window, with the clock offset from `/healthz` (TD54) | No code uses `/window` | [telemetry-contract.md](2-interfaces/telemetry-contract.md), section 6.2 |
| E4 | Trim the traffic window: `t_traffic_start` is set before the iperf server starts, so the window has some seconds without traffic | Window about 6 s longer than the traffic in a 60 s run | `execution/iperf_runner.py:1182-1210` |
| E5 | A baseline window | No baseline field | [telemetry-contract.md](2-interfaces/telemetry-contract.md), section 2 |
| E6 | Send the agent token (TD57). kepler requires it now. | Not sent | `execution/agent_client.py` |
| E7 | Read the energy from `/window`, not from InfluxDB (TD12) | `ocloud_power` by the tag `run_id` | `execution/telemetry_reader.py:262-268` |
| E8 | The InfluxDB reader has a lookback of 24 h and no stop. Until E7, a query for an older run finds nothing. | `range(start: -24h)` | `execution/telemetry_reader.py:262-268`, `execution/config.py:468` |
| E9 | The KPI reads InfluxDB before the run record. It can replace a window value with the mean of the whole capture. | As stated | `o1/correlate.py:594-621` |
| E10 | kepler site profile: set `agent_host`, and `energy_capture` to `rapl` | `agent_host: ""`, `energy_capture: none` | `deployment/site_profiles.yaml:100`, `validation/compatibility.yaml:276` |
| E11 | Store the server, RU and site power of each window from the PDU collector, with coverage, samples, source and reason. A missing value is null with a reason, never 0. | No platform power | R6a branch `pdu-collector` |
| E12 | EE total and incremental at the server and site level. Site only when the run's server held that RU (`deployment/site_profiles.yaml`, RU gate `api/routers/servers.py:55`). The label for server minus RAPL is "rest of server (incl. power-supply loss)" (TD74). | CPU level only | [design.md](1-overview/design.md), TD74 |

## 6. Rules

A bug found outside the current task gets a row in section 2.
It is fixed only in a planned round, on its own branch (TD14 in [design.md](1-overview/design.md)).

## 7. References

- Split support plan: git history, commit `d5df1ec`.
