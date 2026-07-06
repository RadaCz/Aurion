
class ValidatorResult(dict):
    @property
    def ok(self):
        return bool(self.get("ok"))


def _normalize_result(name, res):
    if not isinstance(res, dict):
        return {"name": name, "ok": False, "error": "invalid_result"}
    out = dict(res)
    out.setdefault("name", name)
    out["ok"] = bool(out.get("ok"))
    return out


def run_validators(contract, workdir, audit, registry):
    from .errors import AurionError

    audit.record("VALIDATION_START")
    results = []
    failed = []
    for name in contract["validation_set"]:
        if name not in registry:
            res = {"name": name, "ok": False, "error": "missing_validator"}
            results.append(res)
            failed.append(name)
            audit.record("VALIDATOR", {"name": name, "result": res})
            continue
        try:
            res = registry[name](workdir)
        except AurionError as exc:
            audit.record("VALIDATOR", {"name": name, "result": {"name": name, "ok": False, "error": "aurion_error", "detail": str(exc)}})
            raise
        except (KeyError, TypeError, ValueError, OSError) as exc:
            res = {"name": name, "ok": False, "error": "exception", "detail": str(exc)}
        res = _normalize_result(name, res)
        results.append(res)
        audit.record("VALIDATOR", {"name": name, "result": res})
        if not res.get("ok") or res.get("error") == "timeout" or res.get("timeout") is True:
            failed.append(name)
    if failed:
        audit.record("VALIDATION_FAIL", {"failed": failed})
        return ValidatorResult(ok=False, results=results, failed=failed)
    audit.record("VALIDATION_PASS")
    return ValidatorResult(ok=True, results=results, failed=[])
