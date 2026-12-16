"""Start the PDU collector: python3 -m pdu_collector.main --config FILE"""
import argparse
import os
import signal
import sys
import threading

from agent.api.auth import TokenError, load_token
from agent.util import log, read_text

from .api import App, make_servers, serve_all
from .client import HttpsTransport, PduClient, PduError
from .collector import Collector
from .config import ConfigError, Config, private_file

VERSION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "VERSION")


def build(cfg):
    """The client with resolved sensors, or an error before any server starts."""
    user, password = cfg.credentials()
    transport = HttpsTransport(cfg.host, cfg.timeout_s, cfg.verify_tls, cfg.ca_file)
    client = PduClient(transport, user, password)
    client.resolve(cfg.outlets)
    return client


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="/etc/ocloud-pdu/outlets.ini")
    args = parser.parse_args(argv)
    try:
        cfg = Config(args.config)
        private_file(cfg.auth_token_file)
        token = load_token(cfg)
        client = build(cfg)
        collector = Collector(cfg, client)
        servers = make_servers(App(collector, token, read_text(VERSION_FILE) or "unknown"),
                               cfg.listen, cfg.port)
    except (ConfigError, TokenError, PduError, OSError) as e:
        log("ERROR: cannot start: %s" % e)
        return 2
    log("outlets %s, poll every %g s, serving on %s port %d"
        % (",".join(map(str, cfg.outlets)), cfg.poll_s, ",".join(cfg.listen), cfg.port))
    collector.start(log)
    serve_all(servers)
    done = threading.Event()
    signal.signal(signal.SIGTERM, lambda *a: done.set())
    signal.signal(signal.SIGINT, lambda *a: done.set())
    done.wait()
    collector.stop()
    for s in servers:
        s.shutdown()
        s.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
