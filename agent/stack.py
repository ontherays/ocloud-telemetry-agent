"""Can a detailed measurement use the PMU now?

Some gNB stacks use the PMU themselves. A second user can corrupt both, or hang.
The processes of the node decide. The stack that a request declares can only
make the rule stricter. An unknown gNB is refused, never guessed.
"""
from .util import proc_pids, read_text

PMU_OWNER_STACKS = ("oai", "openairinterface")


def running_comms():
    return {read_text("/proc/%d/comm" % p) for p in proc_pids()} - {None, ""}


class StackRule:
    def __init__(self, owner_comms, shared_comms, resolver, comms=running_comms):
        self.owner_comms = set(owner_comms)
        self.shared_comms = set(shared_comms)
        self.resolver = resolver
        self.comms = comms

    def refusal(self, declared=None):
        """The reason to refuse, or None."""
        owners = sorted(self.owner_comms & self.comms())
        if owners:
            return "the gNB uses the PMU itself (process %s)" % ", ".join(owners)
        text = str(declared or "").lower()
        if any(name in text for name in PMU_OWNER_STACKS):
            return "the request declares the stack %s, which uses the PMU itself" % declared
        unknown = set()
        for role in self.resolver.status().values():
            unknown.update(set(role["comms"]) - self.shared_comms)
        if unknown:
            return "stack unknown (process %s)" % ", ".join(sorted(unknown))
        return None
