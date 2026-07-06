
class CriteriaResult(dict):
    @property
    def ok(self):
        return bool(self.get("ok"))


def check_criteria(criteria, workdir, audit, registry):
    from .errors import AurionError

    audit.record("CRITERIA_START")
    failed = []
    for c in criteria:
        if c not in registry:
            failed.append(c)
            audit.record("CRITERIA_ITEM", {"name": c, "ok": False, "error": "missing_criteria"})
            continue
        ok = False
        try:
            ok = bool(registry[c](workdir))
        except AurionError as exc:
            # LOCKED: AurionError is a verdict. Do not downgrade it into a soft failure.
            audit.record("CRITERIA_ITEM", {"name": c, "ok": False, "error": "aurion_error", "detail": str(exc)})
            raise
        except (KeyError, TypeError, ValueError, OSError) as exc:
            # Treat common integration errors as a criteria failure, but make it visible in the audit trail.
            audit.record("CRITERIA_ITEM", {"name": c, "ok": False, "error": "exception", "detail": str(exc)})
            failed.append(c)
            continue
        audit.record("CRITERIA_ITEM", {"name": c, "ok": ok})
        if not ok:
            failed.append(c)
    if failed:
        audit.record("CRITERIA_FAIL", {"failed": failed})
        return CriteriaResult(ok=False, failed=failed)
    audit.record("CRITERIA_OK")
    return CriteriaResult(ok=True, failed=[])
