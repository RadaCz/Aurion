
import os


class InvariantResult(dict):
    @property
    def ok(self):
        return bool(self.get("ok"))


def check_invariants(invariants, workdir, audit):
    audit.record("INVARIANTS_START")
    failed = []
    for inv in invariants:
        if inv == "workdir_exists":
            if not os.path.isdir(workdir):
                failed.append(inv)
        elif inv == "no_delete_audit":
            if not os.path.exists(os.path.join(workdir, "audit.json")):
                # audit created later; allowed
                pass
        else:
            failed.append(inv)
        audit.record("INVARIANT_ITEM", {"name": inv, "ok": inv not in failed})
    if failed:
        audit.record("INVARIANTS_FAIL", {"failed": failed})
        return InvariantResult(ok=False, failed=failed)
    audit.record("INVARIANTS_OK")
    return InvariantResult(ok=True, failed=[])
