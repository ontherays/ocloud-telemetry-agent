# Lab parameters

**Purpose:** the only place for lab addresses, ports, node names and paths.
**Status:** current on 2026-12-14, from the code and the older documents. No value was checked on a host in this docs round.

Other documents use the names in this table, not the addresses. This file holds no secret.

## 1. Hosts

| Name | Address | Role | Source |
|---|---|---|---|
| joule | 192.168.206.82 (user `sysadmin`) | StarlingX worker, gNB node, runs the agent | `influxDB/influx.py:24` |
| kepler | unknown in this repository | Second gNB node (planned) | - |
| galileo | 192.168.8.35 | Runs the InfluxDB shipper. Reaches joule and InfluxDB. | older shipper guide |
| SMO host (InfluxDB) | 192.168.8.69 | Runs InfluxDB | `influxDB/influx.py:20` |
| Host that reaches the BMC | 192.168.8.78 | Runs `tools/redfish_probe.py` | `deploy/daemonset.yaml` |
| BMC in the probe example | 192.168.8.222 | Redfish | `tools/redfish_probe.py:7` |

Addresses of StarlingX, FOCOM and the NFO belong to the `o2-focom-nfo` repository.

## 2. Ports and services

| Service | Port | Host |
|---|---|---|
| Agent REST API | 5010 | joule |
| InfluxDB | 30138 | SMO host |

| InfluxDB item | Value |
|---|---|
| Organisation | `ravi-ric` |
| Bucket | `infra-telemetry` |

## 3. Kubernetes

| Item | Value |
|---|---|
| Namespace of the agent | `ocloud-telemetry` |
| Namespace of the gNB (campaign script) | `ravi-ns` |
| Pod label of the gNB (campaign script) | `app.kubernetes.io/name=ocudu-gnb` |
| Agent image | `bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:0.1.0` |

## 4. Node hardware

| Item | joule | kepler |
|---|---|---|
| Sockets | 2: socket 0 for control, socket 1 for the DU | unknown |
| CPUs | 32 | unknown |
| Isolated CPUs | odd CPUs 3 to 31 | unknown |
| OCUDU DPDK cores | odd CPUs 3 to 31 | odd CPUs 3 to 31 |
| Fronthaul interface and VF | `enp202s0f0`, VF 3 | unknown |
| Fronthaul VF, PCI address | `0000:ca:01.3` | `0000:ca:11.2` |
| PTP socket | `/var/run/ptp4l-ptp-fh` | unknown |
| PTP domain | 24 | unknown |
| Kernel | 6.6.0-1-rt-amd64 | unknown |

## 5. Paths

| Host | Item | Path |
|---|---|---|
| joule, galileo | Clone of this repository | `~/ocloud-telemetry-agent/` (a clone of the lab copy: `~/ravi-ocloud-telemetry-agent/`) |
| joule | Run folders | `/mnt/debugging-logs/runs/<run_id>/` |
| joule | OCUDU configuration, code default | `/mnt/gnb-runtime/gnb-config.yml` |
| joule | OCUDU configuration, DaemonSet value | `/mnt/debugging-logs/gnb-config.yml` (TB7) |
| joule | OAI DU configuration, inside the container | `/tmp/du.conf` |
| galileo | Shipper settings, mode 600 | `/etc/ocloud-shipper.env` |
| galileo | systemd unit | `/etc/systemd/system/ocloud-shipper.service` |
| galileo | Shipper folder in the unit file | `/root/ocloud-influx-shipper/` |
| galileo | SSH key for joule | `/root/.ssh/joule_key` |

## 6. References

- `agent/config.py`, `agent/collectors/health.py:52-61`, `deploy/`, `influxDB/`, `tools/run_campaign.sh:27-31`.
