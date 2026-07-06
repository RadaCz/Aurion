
class AurionError(Exception): pass
class ContractError(AurionError): pass
class StateError(AurionError): pass
class ValidationError(AurionError): pass
class SnapshotError(AurionError): pass
class InvariantError(AurionError): pass
