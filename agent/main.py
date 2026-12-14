"""Agent entrypoint.

    python3 -m agent.main serve            # long-running, REST-driven
    python3 -m agent.main once --label X   # one timed run, no REST API
    python3 -m agent.main roles            # which role processes run
    python3 -m agent.main health           # one health check

once uses the same collectors and the same loops as serve. Same instrument,
same numbers.
"""
import argparse
import json
import os
import sys
import time

from .collectors.health import HealthCollector
from .config import Config
from .roles import RoleResolver
from .service import Agent, RunConflict
from .util import log


def start_once(agent, label, meta):
    """Every light ID, and the detailed IDs that the settings turn on.

    A PMU that is not free costs the detailed data, not the run.
    """
    light = agent.catalog.light_available()
    detailed = [i for i in agent.catalog.detailed(agent.catalog.by_id)
                if agent.catalog.unavailable(i) is None]
    if detailed:
        try:
            return agent.start(label, meta, light + detailed)
        except RunConflict as e:
            log("WARN: no detailed measurements in this run: %s" % e)
    return agent.start(label, meta, light)


def cmd_once(cfg, args):
    meta = {"mode": "once", "window_s": args.window}
    if args.meta:
        try:
            extra = json.loads(args.meta)
        except ValueError as e:
            print("--meta is not valid JSON: %s" % e, file=sys.stderr)
            return 2
        if not isinstance(extra, dict):
            print("--meta must be a JSON object", file=sys.stderr)
            return 2
        meta.update(extra)
    if args.min_samples is not None:
        cfg.min_samples = args.min_samples

    agent = Agent(cfg)
    agent.start_sampling()
    start_once(agent, args.label, meta)
    time.sleep(args.window)
    s = agent.stop()
    agent.stop_sampling()
    d = os.path.join(cfg.runs_dir, s["run_id"])
    print(json.dumps(s, indent=2, default=str))
    print("\nrun dir: %s" % d, file=sys.stderr)
    for f in sorted(os.listdir(d)):
        print("  %s" % f, file=sys.stderr)

    comp = s.get("completeness") or {}
    if not comp.get("ok"):
        log("INCOMPLETE run %s: %s" % (s["run_id"], "; ".join(comp.get("reasons", []))))
    # Off by default so ad-hoc `agent.once` is unaffected; capture.sh turns it on.
    if args.require_complete and not comp.get("ok"):
        return 1
    if args.require_roles and not s.get("roles_complete"):
        log("MISSING roles: %s" % (s.get("roles_missing"),))
        return 1
    return 0


def cmd_roles(cfg, args):
    """Resolve the declared roles and say what is running. Exit 1 if a required
    role is absent, so capture.sh can gate a rung on the RIGHT set of processes
    instead of the monolithic 'one gnb process' assumption."""
    resolver = RoleResolver(cfg.roles, refresh_s=0.0)   # resolve only, no sampling
    report = resolver.report()
    report["deployment"] = cfg.deployment
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        print("deployment: %s" % report["deployment"])
        for name, v in sorted(report["resolved"].items()):
            print("  %-8s %-9s pids=%-18s %s"
                  % (name, "OK" if v["ok"] else "MISSING",
                     ",".join(str(p) for p in v["pids"]) or "-", v["why"]))
            for cl in v["cmdlines"][:2]:
                print("           %s" % cl[:100])
        if report["churn"]:
            print("  churn: %s" % report["churn"])
    return 0 if report["complete"] else 1


def cmd_health(cfg, args):
    r = HealthCollector(ptp_domain=cfg.ptp_domain, ptp_sock=cfg.ptp_sock,
                        fh_iface=cfg.fh_iface, fh_vf=cfg.fh_vf,
                        gm_identity=cfg.ptp_gm_identity).check(force=True)
    print(json.dumps(r, indent=2, default=str))
    return 0 if r['ok'] else 1


def cmd_serve(cfg, args):
    from .api.server import serve
    return serve(lambda: Agent(cfg), cfg)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ocloud-telemetry-agent")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve", help="long-running REST-driven agent")
    s.set_defaults(fn=cmd_serve)

    o = sub.add_parser("once", help="one-shot timed capture")
    o.add_argument("--label", required=True)
    o.add_argument("--window", type=float, default=30.0)
    o.add_argument("--meta", default="",
                   help="JSON object recorded verbatim in the manifest "
                        "(stack, deployment, rung, replicate, offered_rate ...)")
    o.add_argument("--require-complete", action="store_true",
                   help="exit 1 if the run produced no usable data")
    o.add_argument("--require-roles", action="store_true",
                   help="exit 1 if a required role was not running")
    o.add_argument("--min-samples", type=int, default=None)
    o.set_defaults(fn=cmd_once)

    r = sub.add_parser("roles", help="resolve declared roles; exit 1 if incomplete")
    r.add_argument("--json", action="store_true")
    r.set_defaults(fn=cmd_roles)

    h = sub.add_parser("health", help="one-shot health check (PTP/iptables/route/VF)")
    h.set_defaults(fn=cmd_health)

    args = ap.parse_args(argv)
    return args.fn(Config(), args)


if __name__ == "__main__":
    sys.exit(main())
