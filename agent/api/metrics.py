"""GET /metrics: Prometheus text format 0.0.4.

It reads the totals that the samplers already keep, so a scrape adds no read
of a counter. Power is not exported: Prometheus derives it with rate().
"""
CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"
PREFIX = "ocloud_telemetry_"


def _labels(pairs):
    text = ",".join('%s="%s"' % (k, str(v).replace("\\", "\\\\").replace('"', '\\"')
                                 .replace("\n", "\\n")) for k, v in pairs)
    return "{%s}" % text


def _number(value):
    return str(value) if isinstance(value, int) else repr(float(value))


def _family(name, kind, help_text, samples):
    lines = ["# HELP %s%s %s" % (PREFIX, name, help_text),
             "# TYPE %s%s %s" % (PREFIX, name, kind)]
    lines += ["%s%s%s %s" % (PREFIX, name, _labels(labels), _number(value))
              for labels, value in samples]
    return lines


def _energy(agent, node, totals):
    domains = agent.collectors["rapl"].domains if "rapl" in agent.collectors else {}
    rows = []
    for key in sorted(totals):
        d = domains.get(key)
        if d:
            rows.append(((("node", node), ("socket", d["socket"]),
                          ("domain", d["name"].split("-")[0])), totals[key]))
    return rows


def _role_cpu(node, totals):
    """The CU and the DU stay one series with the role gnb, as for a mono gNB."""
    added = {}
    for (kind, role, *socket), seconds in totals.items():
        if kind == "cpu":
            key = ("gnb" if role in ("cu", "du") else role, socket[0])
            added[key] = added.get(key, 0.0) + seconds
    return [((("node", node), ("socket", socket), ("role", role)), added[role, socket])
            for role, socket in sorted(added, key=lambda k: (k[0], str(k[1])))]


def exposition(agent):
    node = agent.cfg.node
    energy, newest = agent.energy_series.totals()
    roles, _ = agent.role_series.totals()
    lines = []
    lines += _family("rapl_energy_joules_total", "counter",
                     "Cumulative RAPL energy since the agent started.",
                     _energy(agent, node, energy))
    lines += _family("role_cpu_seconds_total", "counter",
                     "CPU time of each gNB role on each socket.", _role_cpu(node, roles))
    lines += _family("rapl_last_sample_timestamp_seconds", "gauge",
                     "Unix time of the newest RAPL sample.",
                     [((("node", node),), newest)] if newest is not None else [])
    lines += _family("sampler_errors_total", "counter", "Failed sampling passes.",
                     [((("node", node),), agent.sampler_errors)])
    lines += _family("info", "gauge", "Agent version and clock source.",
                     [((("node", node), ("version", agent.version),
                        ("clock_source", agent.cfg.clock_source)), 1)])
    return "\n".join(lines) + "\n"
