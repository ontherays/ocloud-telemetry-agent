import json
import os
import re
import unittest

from agent.catalog import Catalog, UnknownMeasurement
from agent.service import DECLARING
from agent.sinks.filesink import SCHEMAS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(ROOT, "docs", "2-interfaces", "metrics-catalog.md")
DICTIONARY = os.path.join(ROOT, "pm-dictionary", "ocloud-du-pm-dictionary.json")


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog(DECLARING, {"perf": "ENABLE_PERF is off"})

    def test_document_and_code_agree(self):
        with open(DOC) as f:
            section = f.read().split("\n## 8. ")[1].split("\n## ")[0]
        rows = [[c.strip() for c in line.strip("|").split("|")]
                for line in section.splitlines() if re.match(r"\| `[a-z]+\.", line)]
        doc = {r[0].strip("`"): (r[1], r[4], r[6], r[7]) for r in rows}
        code = {i: (m.group, self.catalog.collector_of[i], m.mode,
                    "yes" if m.window_query else "no")
                for i, m in self.catalog.by_id.items()}
        self.assertEqual(doc, code)

    def test_dictionary_and_code_agree(self):
        with open(DICTIONARY) as f:
            groups = json.load(f)["measurementGroups"]
        entries = {e["measurementName"]: e for g in groups for e in g["collectedMeasurements"]}
        linked = {}
        for name, e in entries.items():
            if "agentMeasurementId" in e:
                linked.setdefault(e["agentMeasurementId"], set()).add(name)
            else:
                self.assertIn("status", e, name)
                self.assertNotEqual(e["status"], "available", name)
        # a health state is not a performance measurement
        self.assertEqual(set(linked), set(self.catalog.by_id) - {"health.ptp_vf"})
        for mid, m in self.catalog.by_id.items():
            names = [n for n in m.dictionary_name.split(", ") if n]
            self.assertLessEqual(set(names), linked.get(mid, set()), mid)
            if len(names) == 1:
                self.assertEqual(entries[names[0]]["unit"], m.unit, mid)

    def test_every_table_belongs_to_a_measurement(self):
        declared = {t for m in self.catalog.by_id.values() for t in m.tables}
        self.assertEqual(declared, set(SCHEMAS))

    def test_reasons(self):
        e = {x["id"]: x for x in self.catalog.entries("OAI runs")}
        self.assertEqual(e["hw.ipc_mpki"]["reason"], "ENABLE_PERF is off")
        self.assertEqual(e["hw.membw"]["reason"], "OAI runs")
        self.assertEqual((e["energy.package"]["available"], e["energy.package"]["reason"]),
                         (True, ""))

    def test_one_measurement_can_be_unavailable(self):
        c = Catalog(DECLARING, {"hw.cstate": "no isolated CPUs"})
        c.check(["hw.membw"])
        with self.assertRaisesRegex(UnknownMeasurement, "no isolated CPUs"):
            c.check(["hw.cstate"])

    def test_check_refuses_unknown_and_unavailable(self):
        self.catalog.check(["energy.package"])
        for bad in ("energy.none", "hw.ipc_mpki"):
            with self.assertRaises(UnknownMeasurement):
                self.catalog.check([bad])
