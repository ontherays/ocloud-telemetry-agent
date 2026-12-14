"""The measurement IDs of this agent and their state on this node."""
from .collectors.base import DETAILED, LIGHT

CONTRACT_VERSION = 1


class UnknownMeasurement(ValueError):
    pass


class Catalog:
    """reasons: {collector name or measurement ID: why it is unavailable}. Missing means available."""

    def __init__(self, collector_classes, reasons):
        self.reasons = reasons
        self.by_id = {}
        self.collector_of = {}
        for cls in collector_classes:
            for m in cls.measurements:
                if m.id in self.by_id:
                    raise ValueError("measurement %s declared twice" % m.id)
                self.by_id[m.id] = m
                self.collector_of[m.id] = cls.name

    def unavailable(self, mid):
        return self.reasons.get(self.collector_of[mid]) or self.reasons.get(mid)

    def light_available(self):
        return [i for i, m in self.by_id.items()
                if m.mode == LIGHT and self.unavailable(i) is None]

    def check(self, ids):
        """Refuse an ID that does not exist or that this node cannot give."""
        for i in ids:
            if i not in self.by_id:
                raise UnknownMeasurement("unknown measurement %s" % i)
            why = self.unavailable(i)
            if why is not None:
                raise UnknownMeasurement("measurement %s is not available: %s" % (i, why))

    def detailed(self, ids):
        return [i for i in ids if self.by_id[i].mode == DETAILED]

    def entries(self, pmu_refusal):
        out = []
        for i, m in self.by_id.items():
            why = self.unavailable(i)
            if why is None and m.mode == DETAILED:
                why = pmu_refusal
            out.append({"id": i, "group": m.group, "unit": m.unit, "scope": m.scope,
                        "mode": m.mode, "window_query": m.window_query,
                        "available": why is None, "reason": why or ""})
        return out
