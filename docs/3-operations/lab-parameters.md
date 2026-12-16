# Lab parameters

**Purpose:** the source of the lab addresses, ports, node names and paths.
**Status:** current on 2026-12-16, from the code and the older documents. Ravi read the kepler values and the service values on the hosts on 2026-12-14, 2026-12-15 and 2026-12-16. The other values were not checked on a host.

Other documents use the names in this table. The guides with host steps copy the addresses into one variables block at their start: `GALILEO`, `JOULE`, `KEPLER`. Change an address here and in those blocks. This file holds no secret.

## 1. Hosts

| Name | Address | Role | Source |
|---|---|---|---|
| joule | 192.168.206.82 (user `sysadmin`) | StarlingX worker, gNB node, runs the agent as a DaemonSet | older shipper, `influxDB/influx.py:24` in commit `74dd246` |
| kepler | 192.168.206.238 (user `sysadmin`) | StarlingX worker, gNB node where the UE attaches. Shares RU-B with the DGX Spark. Runs the agent as a DaemonSet since 2026-12-15. | node InternalIP, ETHOS `deployment/site_profiles.yaml:97` (2026-10-23) |
| galileo | 192.168.8.35, and 192.168.206.200 on the cluster network (`stxbr2`) | Runs the InfluxDB shipper. Reaches joule, kepler (agents: HTTP 200) and InfluxDB. Python 3.9.25, NTP offset 0.1 ms. | older shipper guide; Ravi, 2026-12-16 |
| Active StarlingX controller | 10.10.10.2 (user `sysadmin`). controller-1 held it on 2026-12-14. | StarlingX `SW_VERSION` 24.09, build 20250124T210100Z. No Prometheus and no operator installed. It reaches galileo through 10.10.10.1. The KVM has no route to this network. | Ravi, 2026-12-14 and 2026-12-16 |
| SMO host (InfluxDB) | 192.168.8.69 | Runs InfluxDB | older shipper, `influxDB/influx.py:20` in commit `74dd246` |
| Host that reaches the BMC | 192.168.8.78 | Runs `tools/redfish_probe.py` | older manifest, commit `fb6f44c` |
| iDRAC of joule (Dell PowerEdge R750), the BMC in the probe example | 192.168.8.222 | Redfish. CortexDC reads it every 300 s. No collector reads it (TD68). | `tools/redfish_probe.py:7`; Ravi, 2026-12-16 |
| PDU | 192.168.10.72 (HTTPS) | Raritan PX4-5256CR, firmware 4.3.11.5-52050. Shared with other teams. CortexDC polls it. Its clock is wrong. | Ravi, 2026-12-16 |
| PDU login of the collector | User `ravi`, role `view` (only "Unrestricted View Privileges") | Ravi checked the privilege list, 2026-12-16 |
| PDU certificate pin (`pin_sha256`) | SHA-256 `6A:91:8D:AB:59:A4:34:DB:09:7B:04:74:6C:11:3C:64:C9:F1:25:08:49:7D:1B:95:06:5F:8E:37:3E:3B:14:D2`, stored as 64 hex digits | Read from the KVM and from galileo, equal (Ravi, 2026-12-16) |

To copy a file from the KVM to the active controller, go through galileo. No step of this repository needs it:

**KVM**

```bash
GALILEO=192.168.8.35; CONTROLLER=10.10.10.2   # lab addresses. Expected: no output
scp -J root@"$GALILEO" "${FILE:?set FILE to the path of the file first}" sysadmin@"$CONTROLLER":   # Expected: FILE_NAME  100% ...
```

Other addresses of StarlingX, and those of FOCOM and the NFO belong to the `o2-focom-nfo` repository.

## 2. Ports and services

| Service | Port | Host |
|---|---|---|
| Agent REST API, DaemonSet `ocloud-telemetry-agent` | 5010 | joule, kepler |
| InfluxDB | 30138 | SMO host |
| PDU collector `ocloud-pdu-collector`, running since 2026-12-16 | 5020, on 192.168.8.35 and 192.168.206.200 | galileo |

| PDU outlet of the testbed | Device | Map entry |
|---|---|---|
| 1 | RU-A (joule's RU), 33 W idle | `[ru.RU-A]` |
| 2 | RU-B (kepler's and the DGX Spark's RU, shared), 29 W idle | `[ru.RU-B]` |
| 3 | Free. joule's active power supply moves here later (TD68). | `[server.joule]` |
| 6 | kepler, 238 W idle, power factor 0.99. A second cord is not known. | `[server.kepler]` |
| 12 | joule's hot-spare power supply, 3 W, power factor 0.06 | `[server.joule]` |

The readings are from Ravi, 2026-12-16, with no gNB running.

| InfluxDB item | Value |
|---|---|
| Organisation | `ravi-ric` |
| Bucket | `infra-telemetry` |

## 3. Kubernetes

The agent runs on joule since 2026-12-14. The namespace holds the DaemonSet, the ConfigMap and the two Secrets.

| Item | Value |
|---|---|
| `kubectl` context on the KVM | `ravi-context`. It reaches the StarlingX cluster. |
| Namespace of the agent | `ocloud-telemetry` |
| Namespace of the gNB (campaign script) | `ravi-ns` |
| Pod label of the gNB (campaign script) | `app.kubernetes.io/name=ocudu-gnb` |
| Agent image | `bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:<commit>` |
| Node label of the agent | `ocloud-telemetry=enabled` |
| Port of the trial pod | 5011 |
| ConfigMap, Secrets | `ocloud-telemetry-nodes`, `ocloud-telemetry-token`, `regcred` |

## 4. Node hardware

| Item | joule | kepler |
|---|---|---|
| CPU model | unknown | Xeon Gold 6326, 2 sockets of 16 cores, no hyper-threading |
| Sockets | 2: socket 0 for control, socket 1 for the DU | 2 |
| CPUs | 32 | 32 |
| CPU numbering | odd CPUs on NUMA node 1 | even CPUs on NUMA node 0 and socket 0, odd CPUs on NUMA node 1 and socket 1 |
| Isolated CPUs | odd CPUs 3 to 31 | odd CPUs 3 to 31, all on socket 1 |
| RAPL domains | `package-0`, `package-1`, and `dram` for each | `intel-rapl:0` package-0, `intel-rapl:0:0` dram, `intel-rapl:1` package-1, `intel-rapl:1:0` dram |
| `perf_event_paranoid` | 2 | 2 |
| OCUDU DPDK cores | odd CPUs 3 to 31 | odd CPUs 3 to 31 |
| Fronthaul parent port and VF index | `enp202s0f0`, VF 3 | `enp202s0f1` (`0000:ca:00.1`), VF 2 (`virtfn2`) |
| Fronthaul VF, PCI address | `0000:ca:01.3` | `0000:ca:11.2`, `virtfn2` of `0000:ca:00.1`. It has no network name, probably because a DPDK driver holds it (assumed). |
| NUMA node of the VF | 1 | 1 |
| Network names | not listed here | `eno12399`, `eno12409`, `eno12419`, `eno12429`, `eno8303`, `eno8403`, `enp202s0f0`, `enp202s0f1`, `enp202s17`, `enp202s17f1`, `enp205s0f0`, `enp205s0f1` |
| PTP instance and clock service | `ptp-fh`, `phc2sys@phc-fh` sets the system clock | same as joule |
| PTP socket | `/var/run/ptp4l-ptp-fh` | `/var/run/ptp4l-ptp-fh`, also its `uds_address` |
| Python | 3.9.2 | 3.9.2 |
| perf, pmc, ip | `/usr/bin/perf`, `/usr/sbin/pmc`, `/usr/bin/ip` | same as joule |
| PTP domain | 24 | 24 |
| Kernel | 6.6.0-1-rt-amd64 | unknown |
| `/mnt/debugging-logs` | exists | exists, owner root, mode 777. `runs` in it does not exist (2026-12-15). |

The kepler values without "unknown" come from Ravi (2026-12-14 and 2026-12-15), except the DPDK cores and the PCI address, which older documents also hold. The joule values for the clock service, Python and the tools also come from Ravi (2026-12-14). The joule values for RAPL, `perf_event_paranoid` and the VF node come from [findings-ledger.md](../4-reports/findings-ledger.md) (F3, F6, F10, F13).

## 5. Paths

| Host | Item | Path |
|---|---|---|
| joule | Clone of this repository | `~/ocloud-telemetry-agent/` (a clone of the lab copy: `~/ravi-ocloud-telemetry-agent/`). galileo has no clone (Ravi, 2026-12-14). |
| joule | Run folders | `/mnt/debugging-logs/runs/<run_id>/` |
| joule | OCUDU configuration file of Ravi. The agent no longer archives it (TD65). | `/mnt/debugging-logs/gnb-config.yml` |
| ETHOS host (KVM) | Copy of the old agent code of joule | `~/joule-agent-copy-2026-12-14.tgz` |
| joule | OAI DU configuration, inside the container | `/tmp/du.conf` |
| galileo | Shipper settings, mode 600 | `/etc/ocloud-shipper.env` |
| galileo | systemd unit | `/etc/systemd/system/ocloud-shipper.service` |
| galileo | Shipper folder in the unit file | `/root/ocloud-influx-shipper/` |
| galileo | Mirror of the older version, one folder for each run (2544 folders, Ravi, 2026-12-15) | `/root/ocloud-influx-shipper/runs-mirror/<run_id>/` |
| galileo | Mirrors of the shipper in use since 2026-12-15 (`MIRROR_DIR`) | `/root/ocloud-influx-shipper/mirrors/<node>/`, with `mirrors/joule` a link to `../runs-mirror` |
| galileo | Shipper sources (`SHIP_SOURCES`), since 2026-12-15 (Ravi) | `joule=sysadmin@192.168.206.82:/mnt/debugging-logs/runs/` and `kepler=sysadmin@192.168.206.238:/mnt/debugging-logs/runs/` |
| galileo | SSH key of the shipper for joule and kepler. The file name says joule. | `/root/.ssh/joule_key` |
| kepler | Run folders | `/mnt/debugging-logs/runs/<run_id>/` |
| kepler | Backup of `authorized_keys` of `sysadmin` before the shipper key | `~/.ssh/authorized_keys.bak-20261215` |
| galileo | Backup of the settings before kepler | `/etc/ocloud-shipper.env.bak-20261215-kepler` |

## 6. References

- `deploy/base/nodes.yaml`, `agent/config.py`, `influxDB/`, `tools/run_campaign.sh:27-31`.
