"""Version text: the commit that the build writes into agent/VERSION."""
import os

from .util import read_text

VERSION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "VERSION")


def agent_version(path=VERSION_FILE):
    return read_text(path) or "unknown"
