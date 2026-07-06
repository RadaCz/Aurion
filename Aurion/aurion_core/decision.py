
def decide(should_freeze, reason, audit):
    result = "FREEZE" if should_freeze else "ROLLBACK"
    audit.record("DECISION", {"result": result, "reason": reason})
    return result
