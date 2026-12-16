"""Read-only collector of outlet power from the lab PDU, for server and RU power.

It runs on galileo. It answers /window in the shape of the agent, so ETHOS can
read the server and RU power of a run, and /metrics for Prometheus later.
"""
