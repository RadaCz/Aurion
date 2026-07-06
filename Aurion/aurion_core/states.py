
from .errors import StateError

class StateMachine:
    ALLOWED = {
        "INIT": ["RUNNING"],
        "RUNNING": ["FREEZE", "ROLLBACK"],
        "FREEZE": ["TERMINATED"],
        "ROLLBACK": ["TERMINATED"],
    }
    def __init__(self, audit):
        self.state = None
        self.audit = audit
    def to(self, new):
        if self.state is None:
            if new != "INIT":
                raise StateError(f"Illegal initial state {new}")
            self.state = new
            self.audit.record("STATE", new)
            return
        if new not in self.ALLOWED.get(self.state, []):
            raise StateError(f"Illegal transition {self.state}->{new}")
        self.state = new
        self.audit.record("STATE", new)
