#!/bin/bash
# Manual run of the InfluxDB shipper on galileo, as root.
# systemd reads the settings file, as for the service: bash would run an
# unquoted value such as RSYNC_RSH=ssh -o ... as a command. Needs systemd 236.
#
#   ./ship_influx.sh once              ship new runs, then exit
#   ./ship_influx.sh local             ship from the mirror, without a pull
#   ./ship_influx.sh reship [run_id]   ship all marked runs again, or one run
#
# The service ocloud-shipper runs the mode 'watch'. Stop it before 'reship'.

set -u
ENV_FILE="${ENV_FILE:-/etc/ocloud-shipper.env}"
DIR="${SHIPPER_DIR:-/root/ocloud-influx-shipper}"

if [ ! -f "$ENV_FILE" ]; then
    echo "ERROR: env file not found: $ENV_FILE (see docs/3-operations/influx-shipper.md)"
    exit 1
fi

exec systemd-run --wait --pipe --collect --quiet \
    --property=EnvironmentFile="$ENV_FILE" --property=WorkingDirectory="$DIR" \
    /usr/bin/python3 "$DIR/influx_ship.py" "${@:-once}"
