#!/bin/bash
set -u
AGENT="true"; WINDOW=1
source <(sed '/^# --- main/,$d' "$(dirname "$0")/run_campaign.sh")

pass=0; fail=0
expect(){ local got="${2%%|*}"
  if [ "$got" = "$1" ]; then echo "  PASS  $1"; pass=$((pass+1))
  else echo "  FAIL  expected $1 got $got  ($2)"; fail=$((fail+1)); fi; }

# Liveness is pgrep (gnb_process_up); pod_phase only enriches.

echo "A: no process, kubectl unreachable (normal on joule)"
gnb_process_up(){ return 1; }; pod_phase(){ echo ""; }
iperf_running(){ return 1; }; read_nof_ues(){ echo "0"; }
expect "A_no_gnb" "$(classify)"

echo "STOP: no process but pod explicitly Running (wrong node / restart loop)"
gnb_process_up(){ return 1; }; pod_phase(){ echo "Running"; }
expect "STOP" "$(classify)"

echo "D: process up + iperf running (kubectl unreachable)"
gnb_process_up(){ return 0; }; pod_phase(){ echo ""; }
iperf_running(){ return 0; }; read_nof_ues(){ echo "1"; }
expect "D_iperf" "$(classify)"

echo "B: process up, no iperf, nof_ues=0"
iperf_running(){ return 1; }; read_nof_ues(){ echo "0"; }
expect "B_gnb_noUE" "$(classify)"

echo "C: process up, no iperf, nof_ues=3"
read_nof_ues(){ echo "3"; }
expect "C_ue_noTraffic" "$(classify)"

echo "STOP: process up but pod phase=Failed (anomaly)"
read_nof_ues(){ echo "0"; }; pod_phase(){ echo "Failed"; }
expect "STOP" "$(classify)"

echo "STOP: process up, kubectl unreachable, ues unknown"
pod_phase(){ echo ""; }; read_nof_ues(){ echo ""; }
expect "STOP" "$(classify)"

echo "STOP: iperf running, ues unknown or 0"
iperf_running(){ return 0; }
expect "STOP" "$(classify)"
read_nof_ues(){ echo "0"; }
expect "STOP" "$(classify)"

echo; echo "pass=$pass fail=$fail"; [ "$fail" -eq 0 ]
