#!/bin/bash
# One-command launcher for the InfluxDB shipper on galileo.
# Loads the settings from /etc/ocloud-shipper.env.
#
#   ./ship_influx.sh once              ship new runs, then exit
#   ./ship_influx.sh local             ship from the mirror, without a pull
#   ./ship_influx.sh reship [run_id]   ship all marked runs again, or one run
#
# The service ocloud-shipper runs the mode 'watch'. Stop it before 'reship'.

set -u
ENV_FILE="${ENV_FILE:-/etc/ocloud-shipper.env}"
SHIPPER="${SHIPPER:-/root/ocloud-influx-shipper/influx_ship.py}"

if [ ! -f "$ENV_FILE" ]; then
    echo "ERROR: env file not found: $ENV_FILE (see docs/3-operations/influx-shipper.md)"
    exit 1
fi

set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a

exec python3 "$SHIPPER" "${@:-once}"
