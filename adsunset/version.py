"""Tiny version comparison for vendor ranges like 7.x.x .. 19.x.x.

Pre-release tags (-alpha, -beta) and build metadata (+1) are kept apart:
'0.x.x-beta' only matches versions that carry '-beta'.
"""
import re


def split(v):
    v = v.strip().lstrip("v")
    tag = ""
    m = re.search(r"-(alpha|beta)", v)
    if m:
        tag = m[1]
    core = re.split(r"[-+]", v, maxsplit=1)[0]
    return [p for p in core.split(".") if p != ""], tag


def _cmp_parts(a, b, wildcard_high):
    """Compare numeric parts; 'x' (or a missing part on the range side) acts
    as -inf for a lower bound and +inf for an upper bound."""
    n = max(len(a), len(b))
    for i in range(n):
        x = a[i] if i < len(a) else "0"
        y = b[i] if i < len(b) else ("x" if wildcard_high else "0")
        if y == "x":
            return 0
        xi, yi = int(x), int(y)
        if xi != yi:
            return -1 if xi < yi else 1
    return 0


def in_range(version, lo, hi):
    parts, tag = split(version)
    lo_parts, lo_tag = split(lo)
    hi_parts, hi_tag = split(hi)
    if (lo_tag or hi_tag) and tag != (lo_tag or hi_tag):
        return False
    if not parts or not all(p.isdigit() for p in parts):
        return False
    if lo_parts and _cmp_parts(parts, lo_parts, wildcard_high=False) < 0:
        return False
    if hi_parts and hi_parts != ["x"] and _cmp_parts(parts, hi_parts, wildcard_high=True) > 0:
        return False
    return True


def find_entry(entries, key, version):
    """The table row of `key` that covers `version`, preferring exact pre-release rows."""
    rows = [e for e in entries if e["key"] == key and in_range(version, e["min"], e["max"])]
    return rows[0] if rows else None
