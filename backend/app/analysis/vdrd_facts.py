import json
import re

from pydantic import JsonValue

from app.analysis.requirement_facts import SPECIFIER, canonical_name, constraint
from app.schemas.requirements import Category, FactValue
from app.schemas.vdrd import FactChange

FactKey = tuple[str | None, str]


def typed_value(value: JsonValue) -> str:
    """Canonical typed JSON for a field. Object keys sort; array order is significant."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _index(facts: list[FactValue], category: Category) -> dict[FactKey, FactValue] | None:
    result: dict[FactKey, FactValue] = {}
    for fact in facts:
        name = canonical_name(fact.name) if category == Category.DEPENDENCY else fact.name
        key = (fact.scope, name)
        if key in result:
            return None
        result[key] = fact
    return result or None


def _constraint_order(before: str | None, after: str | None) -> bool | None:
    """Return equality, inequality, or inability to prove either for supported declarations."""
    left = constraint(before) if before is not None else None
    right = constraint(after) if after is not None else None
    if (before is not None and left is None) or (after is not None and right is None):
        return None
    if left == right:
        return True
    if left is None or right is None:
        return False
    old, new = SPECIFIER.fullmatch(left), SPECIFIER.fullmatch(right)
    if (
        old is not None
        and new is not None
        and old[1] == new[1]
        and old[1] in {">=", "<=", ">", "<", "==", "!="}
        and not old[3]
        and not new[3]
    ):

        def numeric(text: str) -> str:
            # Zero-padded release tuples denote the same boundary.
            return re.sub(r"(?:\.0)+$", "", text)

        return numeric(old[2]) == numeric(new[2])
    return None


def compare_facts(
    base: list[FactValue],
    target: list[FactValue],
    category: Category,
) -> list[FactChange] | None:
    left, right = _index(base, category), _index(target, category)
    if left is None or right is None:
        return None
    changes: list[FactChange] = []
    for scope, name in sorted(
        left.keys() | right.keys(),
        key=lambda key: (key[0] is not None, key[0] or "", key[1]),
    ):
        key = (scope, name)
        before, after = left.get(key), right.get(key)
        if before is None or after is None:
            components = ["membership"]
        else:
            equal = _constraint_order(before.constraint, after.constraint)
            if equal is None:
                return None
            components = [] if equal else ["constraint"]
            if typed_value(before.target) != typed_value(after.target):
                components.append("target")
            if {canonical_name(extra) for extra in before.extras} != {
                canonical_name(extra) for extra in after.extras
            }:
                components.append("extras")
        if components:
            changes.append(FactChange(scope=scope, name=name, components=components))
    return changes
