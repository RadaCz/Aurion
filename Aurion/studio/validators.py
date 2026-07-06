"""Studio validators and order validation.

Goals:
- deterministic
- explicit machine-readable errors
- conservative validation
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict

from .catalog import list_templates


@dataclass
class ValidationError(Exception):
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


def _validate_option_value(opt_type: str, value: Any) -> bool:
    if opt_type == "string":
        return isinstance(value, str)
    if opt_type == "int":
        return isinstance(value, int) or (isinstance(value, str) and value.strip().lstrip("-").isdigit())
    if opt_type == "bool":
        return isinstance(value, bool)
    return False


def validate_order(order: Dict[str, Any]) -> None:
    if not isinstance(order, dict):
        raise ValidationError("order_invalid_type", "Order must be a JSON object")

    order_id = order.get("order_id")
    if not isinstance(order_id, str) or not order_id.strip():
        raise ValidationError("order_missing_order_id", "order_id must be a non-empty string")

    order_data = order.get("order_data")
    if not isinstance(order_data, dict):
        raise ValidationError("order_missing_order_data", "order_data must be an object")

    demo_spec = order_data.get("demo_spec")
    full_spec = order_data.get("full_spec")
    if not isinstance(demo_spec, dict) or not isinstance(full_spec, dict):
        raise ValidationError("order_missing_specs", "demo_spec and full_spec must be objects")

    for which, spec in (("demo_spec", demo_spec), ("full_spec", full_spec)):
        template_id = spec.get("template_id")
        if not isinstance(template_id, str) or not template_id.strip():
            raise ValidationError("order_missing_template", f"{which}.template_id must be a non-empty string")
        if not isinstance(spec.get("options", {}), dict):
            raise ValidationError("order_options_invalid_type", f"{which}.options must be an object")

    catalog = list_templates()
    by_id = {t["template_id"]: t for t in catalog}

    def validate_spec(which: str, spec: Dict[str, Any]) -> None:
        template_id = spec["template_id"]
        if template_id not in by_id:
            raise ValidationError("unknown_template", f"Unknown template_id: {template_id}")

        schema = by_id[template_id].get("options", []) or []
        opts = spec.get("options", {}) or {}

        for field in schema:
            key = field.get("key")
            required = bool(field.get("required", False))
            # Conservative rule: missing required option is allowed iff the catalog provides
            # a non-empty default (generators apply the defaults deterministically).
            if required and key not in opts:
                default = field.get("default", "")
                if str(default).strip() in ("", "None", "null"):
                    raise ValidationError("order_missing_required_option", f"{which}.options missing required '{key}'")

        schema_by_key = {f.get("key"): f for f in schema if f.get("key")}
        for k, v in opts.items():
            if k not in schema_by_key:
                continue
            t = schema_by_key[k].get("type", "string")
            if not _validate_option_value(t, v):
                raise ValidationError("order_option_type_mismatch", f"{which}.options['{k}'] must be {t}")

    validate_spec("demo_spec", demo_spec)
    validate_spec("full_spec", full_spec)


def order_exists(workdir: str):
    return {"ok": True}


def payment_confirmed(workdir: str):
    return {"ok": True}
