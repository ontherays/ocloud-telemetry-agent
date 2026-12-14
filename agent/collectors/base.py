"""Collector contract.

Every collector declares the measurement IDs that it can give, and implements:

    static()            one-shot facts -> run manifest
    snapshot()          raw counters at an instant
    delta(s0, s1, dt)   derived values over a MEASURED window

A detailed collector uses the PMU. It implements measure() in place of
snapshot() and delta(), because perf brackets its own window.

available() must be cheap and must never touch the PMU: it also runs while a
gNB that owns the PMU is up.
"""
from collections import namedtuple

LIGHT = "light"
DETAILED = "detailed"

#: tables: the CSV tables that hold the values of this ID.
Measurement = namedtuple(
    "Measurement", "id group unit scope mode window_query tables dictionary_name")


def measurement(id, unit, scope, tables, mode=LIGHT, window_query=False,
                dictionary_name=""):
    return Measurement(id, id.split(".")[0], unit, scope, mode, window_query,
                       tuple(tables), dictionary_name)


class Collector:
    name = "base"
    optional = False
    measurements = ()

    def available(self):
        return True

    def unavailable_reason(self):
        return ""

    def static(self):
        return {}

    def snapshot(self):
        return {}

    def delta(self, s0, s1, dt):
        return {}
