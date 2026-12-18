# O2ims performance extension of pti-o2: design

**Purpose:** the design of the O2ims performance API in our `pti-o2` fork (round R3): base, API, data, report service, dictionary, deployment and tests.
**Status:** approved by Ravi on 2026-12-18, with his answers to the open questions in section 12. No code exists. The decisions are TD10 and TD88 in [design.md](design.md).

The O2ims specification (O-RAN.WG6.TS.O2IMS-INTERFACE-R005-v13.00) is "v13" in this document. O-RAN.WG6.TS.O2-GA&P-R005-v12.00 is "GA&P". Both are licensed: this document cites clause numbers and copies no text.

## 1. Terms

| Term | Meaning |
|---|---|
| IMS | Infrastructure Management Services of the O-Cloud. Here: `pti-o2` in the StarlingX application `oran-o2`. |
| PM job | Performance measurement job: it collects measurements into the store (GA&P 3.9.5). |
| PSM | Performance Subscription Manager: the part of the IMS that builds reports from the store and sends them (GA&P 3.9.0, 3.9.9). |
| Store | Performance measurement store (GA&P 3.9.9, 3.9.11). Here: Prometheus `ocloud-prometheus`. |
| Report | One notification from the PSM to the subscriber, for one subscription and one report window. |
| Report window | The time span of the samples in one report. |
| FOCOM | The subscriber on the SMO side (repository `o2-focom-nfo`). |

## 2. Base: pti-o2 2.0.4

Read on 2026-12-18 in public clones outside the repositories of Ravi: `~/research/pti-o2` (with the tree of 2.0.4 in `~/research/pti-o2-2.0.4`) and `~/research/app-oran-o2`. V means verified at the named commit.

### 2.1 Source reference

| Item | Fact | Evidence |
|---|---|---|
| Source of the image 2.0.4 | Commit `6748085` (2024-07-01), the annotated tag `2.0.4` | V, `releases/release-2.0.4.yaml` (`ref: 6748085...`, `pti-o2imsdms` 2.0.4), `stages/container-tag.yaml` at `6748085` |
| Image on our StarlingX 10 | `docker.io/oranscinf/pti-o2imsdms:2.0.4`, a mirror of the OSC Nexus image | V, app-oran-o2 `r/stx.10.0`, `oran-o2-static-overrides.yaml:18-26`. Same digest as Nexus: assumed, `skopeo inspect` of both settles it. |
| Source of the chart | `012ba01` on the branch `j-release` (deb 2.0.4-2) | V, `helm-charts/upstream/oran-o2-helm/debian/meta_data.yaml` |
| `j-release` against the tag | `j-release` lacks `defeb29` (DMS capacity values, a `kubernetes>=30.0.0` requirement and a column type change). Its chart adds `strategy: Recreate` and a CA mount for `o2pubsub`. | V, `git log` and `git diff 6748085 012ba01` |
| Base of the fork | Tag `2.0.4` (`6748085`), because it is the code that runs. Not `j-release`. | From the rows above |

### 2.2 Build, deployment, authentication and storage

| Item | Fact at `6748085` | Evidence |
|---|---|---|
| Build | Two stages on `nexus3.onap.org:10001/onap/integration-python:12.0.0` (Alpine). A venv `/.venv` with `requirements.txt`, `requirements-stx.txt` (StarlingX clients from opendev.org) and `constraints.txt`. Code in `/src`. Runs as root. | V, `Dockerfile:1-89` |
| Processes | One Deployment `o2api` in namespace `oran-o2` with the containers `postgres`, `redis`, `o2api` (gunicorn), `watcher` and `o2pubsub`. The three app containers use the one image `o2ims.images.tags.o2service`. | V, chart `012ba01`, `templates/deployment.yaml` |
| Service | `o2api`, NodePort 30205 to port 80 | V, `templates/service.yaml` |
| Configuration | `o2app.conf` from the chart value `applicationconfig` (base64). The chart puts it in the ConfigMap `oran-o2-application-config` (`binaryData`), not in a Secret. Each app container mounts it at `/configs/o2app.conf`. | V, chart `values.yaml:52-55`, `templates/application_config.yaml:17,27`, `templates/deployment.yaml:106-108` |
| Override store | StarlingX gives the overrides to the HelmRelease from Kubernetes Secrets. app-oran-o2 does not change the chart: its build extracts `charts/` of `012ba01` as it is. | V, app-oran-o2 `r/stx.10.0`, `fluxcd-manifests/oran-o2/helmrelease.yaml:30-36`, `helm-charts/upstream/oran-o2-helm/debian/deb_folder/rules` |
| Extra volumes | The chart has no value for an extra volume or mount. A new mount needs a chart change. | V, chart `012ba01`, `templates/deployment.yaml` |
| TLS | gunicorn requires a client certificate signed by the SMO CA (`--cert-reqs 2`, `/configs/smoca.crt`): mTLS on every path | V, `charts/resources/scripts/init/o2api_start.sh:22` |
| OAuth2 | A middleware checks a bearer token on every path, `api_versions` included. `[OAUTH2]` keys: `oauth2_verify_type` (jwt or introspection), public key, algorithm, introspection endpoint, client ID and secret. | V, `o2app/entrypoints/flask_application.py:27-38`, `o2ims/views/authmiddleware.py:70-123`, `o2ims/views/authprov.py:142-206` |
| FOCOM as client | It sends its client certificate and a client-credentials bearer token, and checks the server with the SMO CA | V, `o2-focom-nfo` `582687c`, `focom/adapters/ptio2_adapter.py:48-175` |
| Database | Postgres 9.6 in the pod, volume claim `oran-o2-db-pv` | V, static overrides; chart `templates/persistent_volume.yaml` |
| Schema | SQLAlchemy below 2.0, classical mappers. `metadata.create_all(checkfirst=True)` at the start of each process. No Alembic, no schema version. A new table is created; a new column in an existing table is not. | V, `o2ims/adapter/orm.py:46-251`, `o2app/bootstrap.py:60` |
| Notifications | `SMOClient`: requests with 3 retries on 429 and 5xx, no timeout, no client certificate, the SMO CA, an optional OAuth2 password grant from `[PUBSUB]`. A failed send is logged and dropped. | V, `o2common/service/command/handler.py:59-160`, `o2common/adapter/notifications.py:44-66` |
| Periodic work | The `watcher` process is a cotyledon `ServiceManager` with one `WatcherService` (a sched loop of 10 s) | V, `o2app/entrypoints/resource_watcher.py:69-134`, `o2common/service/watcher/worker.py:25` |
| Resource type of a server | `pserver`, ID `60cba7be-e2cd-3b8c-a7ff-16e0f10573f9` (UUID3 of the URL namespace and `pserver`). The host name is in the resource `extensions` (`hostname`). | V, `o2ims/service/auditor/pserver_handler.py:57-63,114-117`, `o2ims/adapter/clients/ocloud_client.py:671-684` |
| Tests | `tests/unit` with pytest (`tox -e code`), fixtures with in-memory SQLite and a Flask app without the auth middleware | V, `tox.ini`, `tests/conftest.py` |

### 2.3 Places of the new code

| Part | Place, as in the later `pti-o2` performance code |
|---|---|
| Repository | A new repository `~/pti-o2-performance` from tag `2.0.4` (`6748085`). It keeps the upstream `LICENSE` and the licence header of each file. Tag `2.0.4` has no NOTICE file (V, `git ls-tree 6748085`). |
| Base path | `get_o2ims_performance_api_base()` in `o2common/config/config.py`, value `/o2ims-infrastructurePerformance` |
| Namespace and routes | `api_ims_performance` in `o2ims/views/api_ns.py`; `o2ims/views/performance_route.py`, `performance_dto.py`, `performance_view.py`; registered in `o2ims/views/__init__.py` |
| Dictionary routes | New routes in the inventory namespace. `performanceDictionaryId` of a resource type comes from a join with `perf_dictionary`, because `create_all` cannot add a column to `resourceType`. |
| Tables | `o2ims/adapter/orm.py`, domain classes in `o2ims/domain/`, repositories in `o2ims/adapter/`, attributes in the unit of work (`o2app/adapter/unit_of_work.py`) |
| PSM | A second cotyledon service in `resource_watcher.py`, beside `WatcherService`. It does not use the 10 s watcher tree, so a failed inventory probe does not stop the reports. The `watcher` container needs one new mount for the Prometheus password (section 10.3). |
| Delivery | Our own HTTP call with a timeout, because `SMOClient` has none. It uses the same SMO CA and `[PUBSUB]` OAuth2 settings. |

The fork keeps three facts of 2.0.4 as they are. The process turns off the TLS check of outgoing HTTPS calls (`o2ims/views/authprov.py:33`). The server key is in a ConfigMap (chart `templates/serverkey.yaml`). The service account has `cluster-admin`.

## 3. Mapping to the GA&P model

| GA&P concept (clause) | Our part |
|---|---|
| Source of truth (3.9.6) | The agents (RAPL counters, 1 s) and the PDU collector (outlet counters, poll every 5 s) |
| PM job and store (3.9.5, 3.9.9) | Prometheus scrapes the sources and keeps the samples for 365 days. The scrape configuration is the realization of the preinstalled jobs. |
| Preinstalled PM job (3.9.5.3) | Two jobs that describe today's scrape (section 5.3). An IMS consumer cannot change them. |
| Consumer PM job (3.9.5.1) | A selection from the measurements that the preinstalled jobs already collect. It never changes the Prometheus configuration. |
| Retention period (3.9.11) | 365 days, the Prometheus retention (TD12) |
| PSM (3.9.0, 3.9.9) | A new process in the fork. It reads Prometheus and sends reports to the callback of each subscription. |
| Subscriber | FOCOM, through its callback |
| Performance dictionary (3.9.8) | One dictionary for each resource type, with references to 3GPP PEE measurements (section 8) |

The store is internal to the O-Cloud (GA&P 3.9.9). No O2ims route returns stored values. A consumer gets values only from reports.

## 4. API surface

### 4.1 Base paths

| API | Base path in the fork | Version |
|---|---|---|
| Performance | `/o2ims-infrastructurePerformance/v2` | 2.3.0 (v13 3.7.2) |
| Inventory (dictionary) | `/o2ims-infrastructureInventory/v1` | unchanged |

Clause 3.1.2 of v13 builds each resource URI from three parts: the API root, the API name and the major version of the API. Clause 3.7.2 sets the major version to 2 for API 2.3.0, so the path segment is `v2`. The form `v2` follows the `/v1` of the `pti-o2` inventory path. This form is assumed: ETSI GS NFV-SOL 013 clause 9.1 (named by v13 3.1.8.1) settles it.

v13 3.7.3 names the API `O2ims_infrastructurePerformance`. `pti-o2` writes its API names with a hyphen, and its later performance code uses `/o2ims-infrastructurePerformance` (V, [standards.md](standards.md), section 2). The fork keeps that form, as the inventory and monitoring paths that FOCOM uses: deviation D1 (section 12.2).

### 4.2 Performance routes

All routes of v13 table 3.7.3-1 are mandatory. Every other method on these paths returns 405.

| Path (after the base path) | Method | Request body | Success | Errors (besides 4xx and 5xx of v13 3.1.5) | Clause |
|---|---|---|---|---|---|
| `/measurementJobs` | POST | MeasurementJobRequest | 201, MeasurementJob | 400 (unknown measurement, interval below the source interval) | 3.7.4.2.3.1 |
| `/measurementJobs` | GET | none; query `filter`, `all_fields`, `fields`, `exclude_fields`, `exclude_default` | 200, MeasurementJob array | 400 (invalid filter, invalid fields, response too big) | 3.7.4.2.3.2 |
| `/measurementJobs/{measurementJobId}` | GET | none | 200, MeasurementJob | 404 | 3.7.4.3.3.2 |
| `/measurementJobs/{measurementJobId}` | PATCH | MeasurementJobUpdate, `application/merge-patch+json` | 200, MeasurementJob | 403 (preinstalled), 404, 412 (ETag) | 3.7.4.3.3.4 |
| `/measurementJobs/{measurementJobId}` | DELETE | none | 204 | 403 (preinstalled), 404, 409 (not suspended) | 3.7.4.3.3.5 |
| `/measurementJobs/{measurementJobId}/suspend` | POST | MeasurementJobSuspendRequest | 202, empty | 404, 409 (DEPRECATED) | 3.7.4.7.3.1 |
| `/measurementJobs/{measurementJobId}/resume` | POST | none | 202, empty | 404, 409 (DEPRECATED) | 3.7.4.8.3.1 |
| `/performanceServiceConfiguration` | GET | none | 200, PerformanceServiceConfiguration | none | 3.7.4.4.3.2 |
| `/performanceServiceConfiguration` | PUT | PerformanceServiceConfiguration | 200, PerformanceServiceConfiguration | 412 | 3.7.4.4.3.3 |
| `/performanceServiceConfiguration` | PATCH | PerformanceServiceConfiguration, `application/merge-patch+json` | 200, PerformanceServiceConfiguration | 412 | 3.7.4.4.3.4 |
| `/performanceSubscriptions` | POST | PerformanceSubscriptionData | 201, PerformanceSubscriptionInfo | 400 (see section 4.4) | 3.7.4.5.3.1 |
| `/performanceSubscriptions` | GET | none; the same query parameters as the job list | 200, PerformanceSubscriptionInfo array | 400 | 3.7.4.5.3.2 |
| `/performanceSubscriptions/{performanceSubscriptionId}` | GET | none | 200, PerformanceSubscriptionInfo | 404 | 3.7.4.6.3.2 |
| `/performanceSubscriptions/{performanceSubscriptionId}` | PATCH | PerformanceSubscriptionUpdateData, `application/merge-patch+json` | 200, PerformanceSubscriptionInfo | 404, 412 | 3.7.4.6.3.4 |
| `/performanceSubscriptions/{performanceSubscriptionId}` | DELETE | none | 204 | 404 | 3.7.4.6.3.5 |
| `/api_versions` (before `/v2`) and `/v2/api_versions` | GET | none | 200, API versions with 2.3.0 | none | 3.1.8 |

Errors use the ProblemDetails type of v13 3.1.5. Each job, subscription and the configuration has an ETag. A PATCH or PUT with an `If-Match` that does not match returns 412.

### 4.3 Dictionary routes

| Path (after the inventory base path) | Method | Success | Clause |
|---|---|---|---|
| `/performanceDictionaries` | GET (query `filter`, `fields`) | 200, PerformanceDictionary array | 3.2.4.16 |
| `/performanceDictionaries/{performanceDictionaryId}` | GET | 200, PerformanceDictionary | 3.2.4.15.2.1 |
| `/resourceTypes/{resourceTypeId}/performanceDictionary` | GET | 200, PerformanceDictionary; 404 if the type has none | 3.2.4.15.2.2 |

POST, PUT, PATCH and DELETE on these paths return 405 (v13 3.2.4.15.3). The ResourceTypeInfo of a type with a dictionary gets the attribute `performanceDictionaryId` (v13 3.2.6.2.2).

### 4.4 Request rules

| Rule | Behaviour |
|---|---|
| `measurementSelectionCriteria` of a job | Key `performanceMeasurementDefinitionId`, value a comma list of definition IDs. An unknown ID returns 400. |
| `resourceScopeCriteria` of a job | Keys of ResourceInfo (v13 3.2.6.2.4), for example `resourceTypeId` or `resourceId`. No key means all resources of the qualified types. |
| `collectionInterval` of a consumer job | A whole multiple of the source interval: 1 s for CPU package energy, the PDU poll interval for server power (section 5.3). A smaller value returns 400. |
| `reportDeliveryMechanism` | NOTIFICATION is served. FILE and STREAM return 400 with a detail (decision 2 of TD10). |
| `subscriptionMode` | SAMPLE is served. TARGET_DEFINED and ON_CHANGE act as SAMPLE at the `reportInterval`, 10 s by default. The response shows the mode that is used. ON_CHANGE as SAMPLE is deviation D2. |
| `reportInterval` | 10 s or more, a whole multiple of 10 s. 0 means 10 s. A smaller value returns 400 (v13 3.7.6.2.5). |
| `suppressRedundant`, `heartbeatInterval` | Served as in v13 3.7.6.2.8. Counters change at each sample, so suppression only acts on flat series, for example a server with no load. |
| `subscriptionCriteria` | At least one of `jobCriteria`, `resourceTypeCriteria`, `resourceCriteria`, `measurementCriteria`. The criteria combine with AND (v13 3.7.6.2.7). |
| `callback` | Required for NOTIFICATION. The fork checks only the URL form: an absolute URL (IETF RFC 3986). It sends no test POST (Q5). |

## 5. Data model

### 5.1 Tables

The tables are new. They are created in the same way as the inventory tables of 2.0.4 (section 2). JSON columns hold the key value pairs.

| Table | Columns | Note |
|---|---|---|
| `perf_job` | `job_id` (UUID, key), `consumer_job_id`, `state`, `status`, `collection_interval`, `resource_scope` (JSON), `measurement_selection` (JSON), `preinstalled`, `qualified_resource_types` (JSON), `extensions` (JSON), `suspend_start`, `suspend_end`, `created_at`, `updated_at`, `deprecated_at`, `etag` | One row for each job |
| `perf_job_resource` | `job_id`, `resource_id`, `resource_type_id`, `added_at`, `removed_at` | The history of `measuredResources` (v13 3.7.6.2.2) |
| `perf_job_measurement` | `job_id`, `definition_id`, `added_at`, `removed_at` | The history of `collectedMeasurements` |
| `perf_job_pause` | `job_id`, `start`, `end` | Each suspended span, for the report marks (section 6.5) |
| `perf_subscription` | `subscription_id` (UUID, key), `consumer_subscription_id`, `criteria` (JSON), `mechanism`, `callback`, `mode`, `report_interval`, `suppress_redundant`, `heartbeat_interval`, `cursor` (end of the last delivered window), `sequence`, `failures`, `next_try_at`, `created_at`, `etag` | `cursor` to `failures` are internal and never in the API |
| `perf_config` | `retention_days` (365), `extensions` (JSON), `etag` | One row |
| `perf_dictionary` | `dictionary_id` (UUID, key), `resource_type_id`, `version`, `schema_version`, `vendor_software_product`, `supported_interfaces` | One row for each resource type with measurements |
| `perf_definition` | `definition_id` (UUID, key), `dictionary_id`, `measurement_id`, `standard_reference`, `definition` (JSON, the fields of TS 32.404 clause 3.3), `extensions` (JSON), `source_query`, `source_interval`, `kind` | `source_query` and `source_interval` are internal (section 8.2) |

`retentionPeriod` is the Prometheus retention, 365 days, set in the Prometheus chart (TD12). A PUT or PATCH with another value returns 400 (Q6). The detail names the Prometheus chart. v13 3.7.6.2.4 note 1 allows a minimum limit. The refusal of a larger value is deviation D5.

### 5.2 Job states and statuses

States and statuses are those of GA&P 3.9.5.2 and v13 3.7.6.3.3.

```mermaid
stateDiagram-v2
    [*] --> ACTIVE: POST measurementJobs, or preinstalled at start
    ACTIVE --> SUSPENDED: POST suspend (now, or at startWindowTime)
    SUSPENDED --> ACTIVE: POST resume, or endWindowTime reached
    SUSPENDED --> DEPRECATED: DELETE
    DEPRECATED --> [*]: retention period passed
```

| State | Status | Condition |
|---|---|---|
| ACTIVE | RUNNING | Each measured resource has samples in the last report window. |
| ACTIVE | DEGRADED | Some measured resources have no samples in the last report window. |
| ACTIVE | FAILED | No measured resource has samples, or the store does not answer after the retries. |
| SUSPENDED | IDLE | Always |
| DEPRECATED | PENDING_DELETE | Always. The row goes after `deprecated_at` plus the retention period, when the store holds no sample of the job time any more (GA&P 3.9.11). |

| Request | Result |
|---|---|
| PATCH or DELETE of a preinstalled job | 403 |
| DELETE of an ACTIVE job | 409 |
| Suspend or resume of a DEPRECATED job | 409 |
| Suspend of a SUSPENDED job, resume of an ACTIVE job | 202, no change |
| PATCH of `measurementSelectionCriteria` or `resourceScopeCriteria` | New rows in `perf_job_resource` and `perf_job_measurement`; old rows get `removed_at` |

A consumer job does not collect. Its state controls only the reports: the PSM sends no samples of a suspended span. Prometheus keeps the samples, because the preinstalled jobs collect them.

### 5.3 Preinstalled jobs

The fork creates two jobs at start if they do not exist. A job has one `collectionInterval` (v13 3.7.6.2.2), and the two sources have different intervals (Q2).

| Job | `consumerPerformanceJobId` | `collectionInterval` | Measurements | Measured resources |
|---|---|---|---|---|
| CPU package energy | `preinstalled-cpu-energy` | 1 | Section 8.2, row 1 | Each compute node with an agent target in Prometheus |
| Server power | `preinstalled-server-power` | The PDU poll interval: 5 now, 1 after the PDU moves to 1 s polling (planned 2026-12-23) | Section 8.2, rows 2 to 4 | Each compute node with `ocloud_telemetry_pdu_server_connected` equal to 1 |

The PDU poll interval is the key `pdu_interval` of the section `[PROMETHEUS]` in `o2app.conf` (section 6.3). At start the fork writes it to the job and to the source interval of rows 2 to 4 of section 8.2. The move to 1 s polling then needs a change of this key and a restart, no code change.

The PSM updates the measured resources of both jobs once a minute, from the inventory and from the Prometheus series.

## 6. Report service (PSM)

### 6.1 Timing

| Item | Value |
|---|---|
| Tick | Every 1 s, in one PSM process |
| Report times | Whole multiples of `reportInterval` on the Unix clock |
| Lag | 10 s. A report at time T covers the window (T minus 20 s, T minus 10 s]. |
| Source of the lag | The PDU collector stamps the poll time, and Prometheus receives the sample up to 5 s later (scrape every 5 s, [prometheus-app.md](../3-operations/prometheus-app.md), section 11). A window must be complete before the PSM reads it. |
| Window edges | Prometheus 3 range selectors are left-open, so the window (start, end] holds each sample exactly once (assumed: test U8 settles it). |

### 6.2 Queries

The PSM reads raw samples with an instant query of a range selector, `GET /api/v1/query?query=<selector>[<window>s]&time=<end>`. The result holds each stored sample with its own timestamp, as in the check of [prometheus-app.md](../3-operations/prometheus-app.md), section 11.

| Measurement | Selector |
|---|---|
| CPU package energy | `ocloud_telemetry_rapl_energy_joules_total{domain="package",node=~"<nodes>"}` |
| Server energy | `ocloud_telemetry_pdu_outlet_energy_joules_total{server=~"<servers>"}` |
| Server power | `ocloud_telemetry_pdu_outlet_power_watts{server=~"<servers>"}` |
| Server connected | `ocloud_telemetry_pdu_server_connected{server=~"<servers>"}` |

`<nodes>` and `<servers>` are the names of the measured resources, from the inventory. Batching: one query for each selector and window, for all resources and all subscriptions that need that window. The PSM caches the result for the tick. A report window of 10 s at 1 s gives about 10 samples for each socket.

### 6.3 Access to Prometheus

| Item | Value |
|---|---|
| URL | `http://ocloud-prometheus.ocloud-telemetry.svc:9090`, the ClusterIP Service of TD90 |
| User | `o2ims`, a second user in the Prometheus `web.yml` (TD90). This is a later Telemetry change: the Secret `ocloud-prometheus-web` gets a second bcrypt line, made by Ravi. |
| Settings | The section `[PROMETHEUS]` of `o2app.conf`: `url`, `user`, `password_file`, `pdu_interval`. `o2app.conf` holds no password, because the chart puts it in a ConfigMap (section 2.2). |
| Password in the PSM | A Kubernetes Secret `oran-o2-prometheus` in the namespace `oran-o2`, key `password`. The `watcher` container mounts it read-only at `/secrets/prometheus/password`, the value of `password_file` (Q9, chart change in section 10.3). |
| Timeout | 5 s for each query |
| Retries | 2, after 1 s and 2 s, inside the same tick |

### 6.4 Delivery and the exception cases of v13 2.1.7.2.6

| Case | Behaviour |
|---|---|
| Normal | POST of the report JSON to the callback, timeout 5 s. A 2xx moves the `cursor` to the window end and adds 1 to `sequence`. |
| CONNECTION LOST (callback unreachable or not 2xx) | The `cursor` does not move. The PSM tries again after 10 s, then doubles the wait up to 300 s. The data stays in Prometheus, so the PSM holds no copy. |
| Recovery | The PSM sends the missed windows in time order, at most 6 reports in each tick. This prevents a data storm (v13 2.1.7.2.6). |
| Backlog limit | 24 h, the key `backlogLimitSeconds` in the `extensions` of the configuration (Q4). The PSM keeps only the `cursor` (the end of the last sent window) for each subscription, and builds each missed report again from Prometheus. If the `cursor` is older than the limit, the PSM skips to the current window. It sends one report that marks the skipped span as unavailable, reason `backlog_dropped`. |
| DATA UNAVAILABLE (store down after the retries) | The PSM sends the report with every measurement marked unavailable, reason `store_unreachable`. The job status becomes FAILED. |
| DATA UNAVAILABLE (no sample of one resource) | The report marks that resource and measurement as unavailable, reason `no_samples`. The job status becomes DEGRADED. |
| PM JOB FAILURES | The job status shows FAILED or DEGRADED in GET. The IMS raises no alarm (Q7): deviation D3. |
| Duplicates | Delivery is at least once. FOCOM drops a report with a `sequence` that it already has. |

### 6.5 Suspect intervals

The report marks a span as suspect in these cases:

| Reason | Span |
|---|---|
| `job_resumed` | From the resume time to the end of that collection interval (GA&P 3.9.5.2, figure 3.9-1a) |
| `counter_reset` | Between the two samples where a counter value goes down: an agent or collector restart sets the counter to 0 ([metrics-catalog.md](../2-interfaces/metrics-catalog.md), section 9) |
| `server_disconnected` | Where `server_connected` is 0. The samples of that span are left out. |

## 7. Report JSON

### 7.1 Fields

v13 defines no notification for this API (3.7.5) and leaves the format open (notes under 3.7.6.2.5 and 3.7.6.2.6). The format is ours, version `1.0`.

| Field | Type | Meaning |
|---|---|---|
| `reportFormat` | string | `ocloud-perf-report/1.0` |
| `reportId` | UUID | Unique for each report |
| `performanceSubscriptionId`, `consumerPerformanceSubscriptionId` | string | From the subscription |
| `sequence` | integer | 1 for the first report of the subscription, then plus 1 |
| `window` | object | `start` and `end`, Unix seconds; samples are in (start, end] |
| `generatedAt` | number | Unix seconds |
| `measurements[]` | array | One entry for each measurement definition in the report |
| `>performanceMeasurementDefinitionId`, `>measurementId`, `>unit`, `>kind` | strings | From the dictionary. `kind` is `counter` or `gauge`. |
| `>performanceMeasurementJobIds` | array | The jobs that cover this measurement for the subscription |
| `>resources[]` | array | `resourceId`, `resourceName`, `series[]` |
| `>>series[]` | array | `labels` (for example `socket` or `outlet`) and `samples`: pairs of Unix seconds (ms precision) and value |
| `unavailable[]` | array | `resourceId`, `performanceMeasurementDefinitionId`, `start`, `end`, `reason` |
| `suspect[]` | array | `resourceId`, `performanceMeasurementDefinitionId`, `start`, `end`, `reason` |

The samples are the raw stored samples, not the energy of the window. FOCOM interpolates the counters at the edges of a run window, as ETHOS does with Prometheus.

### 7.2 Example

The values are not real.

```json
{
  "reportFormat": "ocloud-perf-report/1.0",
  "reportId": "5f0c2b7e-1111-4a6b-9c2d-000000000001",
  "performanceSubscriptionId": "c3a1d2e4-2222-4b5c-8d9e-000000000002",
  "consumerPerformanceSubscriptionId": "focom-energy",
  "sequence": 42,
  "window": {"start": 1766040000.0, "end": 1766040010.0},
  "generatedAt": 1766040020.031,
  "measurements": [
    {
      "performanceMeasurementDefinitionId": "0b7a6c51-3333-4e1f-a2b3-000000000003",
      "measurementId": "OCloud.CpuPackageEnergy",
      "unit": "J",
      "kind": "counter",
      "performanceMeasurementJobIds": ["9d8e7f60-4444-4c3d-b5a6-000000000004"],
      "resources": [
        {
          "resourceId": "e1f2a3b4-5555-4d6e-9f70-000000000005",
          "resourceName": "kepler",
          "series": [
            {"labels": {"socket": "0"}, "samples": [[1766040001.002, 812345.125], [1766040002.001, 812409.5]]},
            {"labels": {"socket": "1"}, "samples": [[1766040001.002, 790112.25], [1766040002.001, 790175.0]]}
          ]
        }
      ]
    },
    {
      "performanceMeasurementDefinitionId": "1c8b7d62-6666-4f2a-b3c4-000000000006",
      "measurementId": "OCloud.ServerEnergy",
      "unit": "J",
      "kind": "counter",
      "performanceMeasurementJobIds": ["aa9f8071-7777-4d4e-c6b7-000000000007"],
      "resources": [
        {
          "resourceId": "e1f2a3b4-5555-4d6e-9f70-000000000005",
          "resourceName": "kepler",
          "series": [
            {"labels": {"outlet": "6"}, "samples": [[1766040000.397, 856800.0], [1766040005.401, 858100.0]]}
          ]
        }
      ]
    }
  ],
  "unavailable": [
    {"resourceId": "e1f2a3b4-5555-4d6e-9f70-000000000005", "performanceMeasurementDefinitionId": "1c8b7d62-6666-4f2a-b3c4-000000000006",
     "start": 1766040005.401, "end": 1766040010.0, "reason": "no_samples"}
  ],
  "suspect": []
}
```

## 8. Dictionary

### 8.1 Standards

| Measurement | Unit | Method | Measured object | Clause |
|---|---|---|---|---|
| `PEE.AvgPower`, `PEE.MinPower`, `PEE.MaxPower` | W, real | SI (status inspection) | ManagedElement | TS 28.552 V20.4.0, 5.1.1.19.2.1 to 5.1.1.19.2.3 |
| `PEE.Energy` (optional subcounter `PEE.Energy.EnergySupply`, new in Release 20) | kWh, real | SI | ManagedElement | TS 28.552 V20.4.0, 5.1.1.19.3 |
| NF energy consumption, `ECNF` | J, integer, cumulative | KPI | not stated in the text | TS 28.554 V20.3.0, 6.7.3.1.1 |

Facts that limit the mapping (V, read on 2026-12-18 in `~/research/3gpp/`):

1. TS 28.552 5.1.1.19.1 makes the PEE measurements valid for a 5G physical network function (PNF).
2. TS 28.310 V20.1.0 6.3.2.1 makes the NFVI node the finest grain of an energy measurement. Embedded or external sensors measure it.
3. TS 28.554 6.7.3.1.5 to 6.7.3.1.7 name TS 28.552 5.1.1.19.3 as the measurement of the NFVI node energy.
4. TS 28.552 has no CPU package or component energy measurement. No 3GPP text names an O-Cloud.
5. TS 28.554 6.7.3.4.2 note 1 gives the factor 3 600 000 from kWh to J.

An O-Cloud compute node is thus an NFVI node, and the PDU outlet is its external sensor (assumed: O-RAN WG6 terms, not in these specifications). CPU package energy is our own measurement. It refers to the PEE family but is not a PEE measurement.

### 8.2 Entries

Resource type: `pserver` (`60cba7be-e2cd-3b8c-a7ff-16e0f10573f9`), the physical server type of 2.0.4. The PSM maps the Prometheus label `node` and `server` to the `pserver` resource whose `extensions.hostname` is equal. The socket and the outlet are labels of a series, not resources (Q10).

| Row | `measurementId` | Unit | Kind | `standardReference` | Prometheus source | Source interval |
|---|---|---|---|---|---|---|
| 1 | `OCloud.CpuPackageEnergy` | J | counter, per socket | Vendor measurement. Related: TS 28.554 6.7.3.1.4 (energy share from CPU use). No PEE equivalent. | `ocloud_telemetry_rapl_energy_joules_total{domain="package"}` | 1 s |
| 2 | `OCloud.ServerEnergy` | J | counter, per outlet | TS 28.552 5.1.1.19.3 `PEE.Energy`, standard unit kWh. The PEE value for a period is the sum over the outlets of the counter increase, divided by 3 600 000 (TS 28.554 6.7.3.4.2 note 1). | `ocloud_telemetry_pdu_outlet_energy_joules_total` | PDU poll interval |
| 3 | `OCloud.ServerPower` | W | gauge, per outlet | TS 28.552 5.1.1.19.2 `PEE.AvgPower`, `PEE.MinPower`, `PEE.MaxPower`: the mean, minimum and maximum of the samples of a period | `ocloud_telemetry_pdu_outlet_power_watts` | PDU poll interval |
| 4 | `OCloud.ServerPduConnected` | 1 | gauge | None. It marks which servers have PDU data (decision 7 of TD10). | `ocloud_telemetry_pdu_server_connected` | PDU poll interval |

The `definition` column holds the fields a) to h) of TS 32.404 clause 3.3. These are the description, collection method, condition, result and unit, name, measured object class, switching technology and generation. The report samples stay in the source unit (J and W). The dictionary entry of row 2 gives the standard unit of `PEE.Energy` (kWh) and the factor 3 600 000. FOCOM computes the PEE values from the samples.

DRAM energy (`domain="dram"`), role CPU time and the RU outlets are not in the dictionary. RU power stays outside O2ims (decision 7 of TD10).

### 8.3 Relation to `pm-dictionary/`

`pm-dictionary/ocloud-du-pm-dictionary.json` (version 0.2.0) uses the O-Cloud energy saving TR as reference and an own JSON form. The file stays until the fork dictionary is live (Q8). The code round then makes the fork dictionary the source and replaces the file with an export of it.

## 9. Sequence

```mermaid
sequenceDiagram
    participant FO as FOCOM
    participant API as pti-o2 fork, performance API
    participant DB as Postgres
    participant PSM as PSM
    participant PR as Prometheus
    participant SRC as Agents and PDU collector
    Note over API,DB: At start: two preinstalled jobs, ACTIVE, RUNNING
    loop every 1 s and 5 s
        PR->>SRC: scrape /metrics
        SRC-->>PR: counters (PDU with poll time)
    end
    FO->>API: GET /measurementJobs
    API->>DB: read jobs
    API-->>FO: 200, the preinstalled jobs
    FO->>API: POST /performanceSubscriptions (jobCriteria, NOTIFICATION, SAMPLE, 10 s, callback)
    API->>DB: store subscription, cursor
    API-->>FO: 201 PerformanceSubscriptionInfo
    loop every 10 s
        PSM->>DB: due subscriptions and their cursors
        PSM->>PR: query raw samples of the window (basic auth, user o2ims)
        PR-->>PSM: samples with timestamps
        PSM->>FO: POST callback, report JSON
        FO-->>PSM: 204
        PSM->>DB: cursor to window end, sequence plus 1
    end
```

## 10. Deployment path

Nobody ran the commands of this section. The StarlingX commands come from the StarlingX `oran-o2` guide (stx-docs `oran-o2-application-b50a0c899e66.rst:287-300`) and the application command guide (`admin-application-commands-and-helm-overrides.rst:189,218-223,366`).

The deployment has four steps, in this order:

1. The Telemetry change adds the Prometheus user `o2ims` (section 6.3). It is not in this section.
2. Ravi makes the Secret `oran-o2-prometheus` (section 10.3).
3. An `oran-o2` application update installs the chart change (section 10.3).
4. An image override installs the fork image (sections 10.1, 10.2 and 10.4).

The StarlingX version stays 24.09 (TD88).

### 10.1 Build

**KVM**

```bash
FORK=~/pti-o2-performance; TAG=2.0.4-perf1; GALILEO=192.168.8.35; CONTROLLER=10.10.10.2   # Expected: no output
git -C "$FORK" status --short   # Expected: no output
cd "$FORK" && docker build -t pti-o2imsdms:"$TAG" .   # Expected: Successfully tagged pti-o2imsdms:2.0.4-perf1
docker save pti-o2imsdms:"$TAG" | gzip > ~/pti-o2imsdms-"$TAG".tgz   # Expected: no output
scp -J root@"$GALILEO" ~/pti-o2imsdms-"$TAG".tgz sysadmin@"$CONTROLLER":   # Expected: pti-o2imsdms-2.0.4-perf1.tgz  100% ...
```

The build needs opendev.org for the StarlingX clients (`requirements-stx.txt`).

### 10.2 Registry

**Active controller**

```bash
TAG=2.0.4-perf1   # Expected: no output
sudo docker load -i ~/pti-o2imsdms-"$TAG".tgz   # Expected: Loaded image: pti-o2imsdms:2.0.4-perf1
sudo docker tag pti-o2imsdms:"$TAG" registry.local:9001/oranscinf/pti-o2imsdms:"$TAG"   # Expected: no output
sudo docker login registry.local:9001   # asks for the user and the password. Expected: Login Succeeded
sudo docker push registry.local:9001/oranscinf/pti-o2imsdms:"$TAG"   # Expected: a digest line
```

The use of `docker` on the controller and the push path are an assumption. The StarlingX guide for the local registry settles it. The chart already uses the pull secret `default-registry-key` (static overrides).

### 10.3 Chart change and Secret

The chart puts `o2app.conf` in a ConfigMap (section 2.2), so the password goes in its own Secret (Q9). The chart change is one patch of `templates/deployment.yaml` of `012ba01`, kept in the fork repository:

| Part | Change |
|---|---|
| `watcher` container | A new volume mount `prometheus-secret` at `/secrets/prometheus`, read-only |
| Pod `volumes` | A new volume `prometheus-secret` from the Secret `oran-o2-prometheus`, with `optional: true` |
| Other containers | No change. Only the PSM in `watcher` reads Prometheus. |

With `optional: true`, the pod starts without the Secret, and the 2.0.4 image ignores the mount. The chart creates no Secret and has no value for the password, so the password is in no override.

The patched chart goes into a new `oran-o2` application tarball. Its method is an assumption: unpack the installed 24.09 tarball, replace the chart archive, raise the version in `metadata.yaml`, and pack it again. A listing of the installed tarball (`tar -tzf`) on the controller settles it (Q14).

**Active controller**

```bash
APP_TGZ=~/oran-o2-24.09-perf1.tgz; APP_VERSION=24.09-perf1   # Expected: no output
read -s PROM_PW && printf '%s' "$PROM_PW" > ~/prom-o2ims-password && unset PROM_PW   # Expected: no output
kubectl -n oran-o2 create secret generic oran-o2-prometheus --from-file=password=$HOME/prom-o2ims-password   # Expected: secret/oran-o2-prometheus created
shred -u ~/prom-o2ims-password   # Expected: no output
system application-update -n oran-o2 -v "$APP_VERSION" --reuse-user-overrides true "$APP_TGZ"   # Expected: a table with status updating
system application-show oran-o2 | grep -E "app_version|status"   # Expected after some minutes: 24.09-perf1, applied
```

The application update alone changes no running code: the image is still 2.0.4. Check L1 of section 11 runs after it.

### 10.4 Override and apply

**Active controller**

```bash
TAG=2.0.4-perf1   # Expected: no output
system helm-override-show oran-o2 oran-o2 oran-o2 | grep -c o2service   # Expected: 1 or more; do not print the whole output, it holds keys
printf 'o2ims:\n  images:\n    tags:\n      o2service: registry.local:9001/oranscinf/pti-o2imsdms:%s\n' "$TAG" > ~/oran-o2-image.yaml   # Expected: no output
system helm-override-update oran-o2 oran-o2 oran-o2 --reuse-values --values ~/oran-o2-image.yaml   # Expected: the override table
system application-apply oran-o2   # Expected: a table with status applying
system application-show oran-o2 | grep -E "status|progress"   # Expected after some minutes: applied, completed
```

`--reuse-values` keeps the user overrides of today (certificates, OAuth2, `applicationconfig`). The `[PROMETHEUS]` section of section 6.3 goes into the `applicationconfig` value in the same way. It holds no password.

### 10.5 Rollback

**Active controller**

```bash
printf 'o2ims:\n  images:\n    tags:\n      o2service: docker.io/oranscinf/pti-o2imsdms:2.0.4\n' > ~/oran-o2-image.yaml   # Expected: no output
system helm-override-update oran-o2 oran-o2 oran-o2 --reuse-values --values ~/oran-o2-image.yaml   # Expected: the override table
system application-apply oran-o2   # Expected: a table with status applying
```

2.0.4 ignores the new tables, because `create_all` only adds missing tables. The jobs and subscriptions stay in Postgres for a later redo. The chart change can stay, because 2.0.4 does not read the mount. A full rollback of the chart is a `system application-update` with the original 24.09 tarball.

### 10.6 Checks after the apply

The checks are L1 to L5 of section 11. L1 comes first: the FOCOM inventory and alarm paths must work as before.

## 11. Test plan for the code round

| ID | Level | Test |
|---|---|---|
| U1 | unit | Job state machine: every row of section 5.2, with the codes 403, 404 and 409 |
| U2 | unit | Request rules of section 4.4: intervals, delivery, mode, criteria |
| U3 | unit | ETag and `If-Match`: 412 on a mismatch, for jobs, subscriptions and configuration |
| U4 | unit | Merge patch (RFC 7396) on a job and a subscription; a null removes an attribute |
| U5 | unit | PSM window: report times, lag, the (start, end] edges, with a fake Prometheus |
| U6 | unit | PSM delivery: callback down, back-off, recovery with at most 6 reports in a tick, backlog limit |
| U7 | unit | Report marks: `no_samples`, `store_unreachable`, `counter_reset`, `job_resumed`, `server_disconnected` |
| U8 | local | Prometheus v3.13.7 with a stamped test target: a sample at the window end is in exactly one report |
| U9 | unit | `[PROMETHEUS]` settings: a missing password file gives `store_unreachable` and FAILED; a change of `pdu_interval` changes the preinstalled job and rows 2 to 4 |
| C1 | contract | Each response body validates against JSON schemas written from v13 3.7.6 and 3.2.6.2.12 to 3.2.6.2.15 |
| C2 | contract | Each route of table 3.7.3-1 answers; each other method returns 405 |
| C3 | contract | The report JSON validates against its own schema, version 1.0 |
| C4 | regression | The 2.0.4 unit tests pass without change. The inventory and alarm routes give the same answers as before. |
| C5 | chart | `helm template` of the patched chart: the `watcher` container has the Secret mount, and every other object equals the render of `012ba01` |
| L1 | live | After the override: FOCOM inventory and alarm paths work, as in the done criteria of R3 ([plan.md](plan.md), section 3) |
| L2 | live | A subscription with a test callback gets one report every 10 s. The samples equal a direct Prometheus query of the same window. |
| L3 | live | The energy of a run window from the report samples equals the Prometheus `increase()` and the `/window` value, to a ratio of 1.000 |
| L4 | live | Callback stopped for 2 minutes: after the restart, all missed windows arrive in order, with no gap and no duplicate sequence |
| L5 | live | After the application update of section 10.3, with image 2.0.4: the pod is ready and L1 passes |

## 12. Answers to the open questions

### 12.1 Answers

Ravi answered on 2026-12-18. Two checks came first, read only:

- Q1: v13 3.1.2 puts the major version of the API in the path, and v13 3.7.2 sets it to 2 for 2.3.0 (V, section 4.1).
- Q9: the chart puts `applicationconfig` in a ConfigMap (V, chart `012ba01`, `templates/application_config.yaml:17,27`). So the ConfigMap branch of the Q9 answer applies.

| ID | Question | Answer | Sections changed |
|---|---|---|---|
| Q1 | API name in the path | `/o2ims-infrastructurePerformance/v2`. `api_versions` reports 2.3.0. The hyphen form is deviation D1. | 4.1, 4.2 |
| Q2 | Number of preinstalled jobs | Two: CPU energy at 1 s, server power at the PDU poll interval (5 s now, 1 s after the PDU moves to 1 s polling, planned 2026-12-23) | 4.4, 5.3, 8.2 |
| Q3 | `subscriptionMode` ON_CHANGE | Accepted and served as SAMPLE at 10 s: deviation D2 | 4.4 |
| Q4 | Backlog limit when FOCOM is down | 24 h, configurable. The PSM keeps only the last sent time of each subscription and builds missed reports again from Prometheus. | 6.4 |
| Q5 | Check of the callback at subscription create | Only the URL form, no test POST | 4.4 |
| Q6 | `retentionPeriod` writes | Only 365 is accepted. Another value returns 400 with the reason: the retention is set in the Prometheus chart. | 5.1 |
| Q7 | Alarm for a FAILED or DEGRADED job | Job status only, no alarm: deviation D3 | 6.4 |
| Q8 | The file `pm-dictionary/ocloud-du-pm-dictionary.json` | Kept until the fork dictionary is live | 8.3 |
| Q9 | Delivery of the Prometheus password to the PSM | A Kubernetes Secret mounted as a file. `o2app.conf` holds only the file path. This needs a chart change. | 2.2, 2.3, 6.3, 10.3 |
| Q10 | Resource of the CPU package energy | The `pserver` resource, with the socket as a label | 8.2 |
| Q11 | Authentication of the callback | As the 2.0.4 notifications: SMO CA and the `[PUBSUB]` OAuth2 settings (assumed to work for FOCOM: the FOCOM callback route of R4 settles it) | 2.3 |
| Q12 | Place of the fork | A new repository `~/pti-o2-performance` from tag `2.0.4` (`6748085`). It keeps the upstream `LICENSE`. Tag `2.0.4` has no NOTICE file. | 2.3 |
| Q13 | Process of the PSM | A second service in the `watcher` process. Q9 needs a chart change, so the chart changes in one place: a Secret volume and its mount in the `watcher` container. No new container. | 2.3, 10.3 |
| Units | Unit of the report samples | Joules (and watts) as stored. The dictionary gives the standard unit of `PEE.Energy` (kWh, TS 28.552 5.1.1.19.3) and the factor 3 600 000 (TS 28.554 6.7.3.4.2 note 1). | 8.2 |

One item stays open:

| ID | Question | Recommendation |
|---|---|---|
| Q14 | Method to build the `oran-o2` application tarball with the patched chart | Repack the installed 24.09 tarball with the new chart and a new version (section 10.3). A listing of the tarball on the controller confirms the layout before the code round. |

### 12.2 Deviations from v13 and GA&P

| ID | Clause | Deviation | Reason |
|---|---|---|---|
| D1 | v13 3.7.3 (`O2ims_infrastructurePerformance`) | The path uses `o2ims-infrastructurePerformance` | Consistency with the deployed `pti-o2` inventory and monitoring paths that FOCOM uses (Q1) |
| D2 | v13 3.7.6.2.8 (`subscriptionMode`) | ON_CHANGE is served as SAMPLE at the report interval | A counter changes at each sample, so ON_CHANGE gives the same data as SAMPLE (Q3) |
| D3 | v13 2.1.7.2.6, third exception case | A failed or degraded job raises no alarm. Only the job status shows it. | The 2.0.4 alarm path reads StarlingX FM alarms. An own alarm source is a larger change (Q7). |
| D4 | v13 3.7.6.2.5 (`reportDeliveryMechanism`) | FILE and STREAM return 400 | NOTIFICATION covers the FOCOM need (decision 2 of TD10) |
| D5 | v13 3.7.6.2.4 note 1 (`retentionPeriod`) | Only 365 days is accepted. The note allows a minimum, not a fixed value. | The API never claims a retention that Prometheus does not have (Q6) |

The Q7 answer named GA&P for the alarm expectation. That text is in v13 2.1.7.2.6. GA&P 3.9 has no such statement (V, the text of GA&P 3.9 read on 2026-12-18).

## 13. References

- O-RAN.WG6.TS.O2IMS-INTERFACE-R005-v13.00: 2.1.7 (performance service operations), 3.1.2, 3.1.5, 3.1.7, 3.1.8, 3.2.4.15, 3.2.4.16, 3.2.6.2.2, 3.2.6.2.12 to 3.2.6.2.15, 3.7.
- O-RAN.WG6.TS.O2-GA&P-R005-v12.00: 3.9 (3.9.5 PM job, 3.9.6 source of truth, 3.9.8 dictionary, 3.9.9 example, 3.9.11 retention), 3.11 (energy management).
- 3GPP TS 28.552 V20.4.0 (2026-09), 5.1.1.19. TS 28.310 V20.1.0 (2026-09), 4.1, 6.3. TS 28.554 V20.3.0 (2026-09), 6.7.3. TS 32.404, 3.3 (template). Copies: `~/research/3gpp/`.
- `pti-o2`: tag `2.0.4` (`6748085`), chart `012ba01`; later performance code at master `afc3042` (`o2ims/views/performance_*.py`), for comparison only. StarlingX app-oran-o2 branch `r/stx.10.0`.
- This repository: decisions TD10, TD12, TD88, TD89, TD90 in [design.md](design.md); [standards.md](standards.md), section 2; [prometheus-app.md](../3-operations/prometheus-app.md), sections 9 to 11; [metrics-catalog.md](../2-interfaces/metrics-catalog.md), section 9; [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md), section 3.
