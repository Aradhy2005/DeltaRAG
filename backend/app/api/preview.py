from collections.abc import Callable


def fitting_prefix(upper: int, limit: int, serialize: Callable[[int], bytes]) -> int:
    """Find the longest prefix whose complete serialized response fits."""
    lower = 0
    while lower < upper:
        middle = (lower + upper + 1) // 2
        if len(serialize(middle)) <= limit:
            lower = middle
        else:
            upper = middle - 1
    return lower
