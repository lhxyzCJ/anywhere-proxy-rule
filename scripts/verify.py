#!/usr/bin/env python3
"""Verify built .arrs files against Anywhere's routing semantics.

This is a small mirror of the parser and User-tier matcher in
NodePassProject/Anywhere (Documentations/Routing.md).  It is intentionally
dependency-free so CI can run it directly after ``scripts/build.py``.

Checks:
  * header and rule-line syntax accepted by RoutingRuleSetParser
  * rule types 0-3 and CIDR validity
  * initial routing actions (All-Direct 1, Proxy 0, Reject 2)
  * no exact overlaps between the three recommended sets
  * expected routes for a small corpus, with Proxy assigned explicitly
  * known compatibility warnings (100k cap, 900 KB iCloud payload)
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from pathlib import Path

RECOGNIZED_HEADERS = {"name", "routing", "icon-light", "icon-dark"}
RULE_TYPES = {0, 1, 2, 3}
SYNTHETIC_NETWORK = ipaddress.ip_network("198.18.0.0/15")
MAX_RULES_LEGACY = 100_000
MAX_RULES_CURRENT = 200_000
MAX_SYNC_BYTES = 900_000

PROXY_HOSTS = [
    "www.google.com",
    "www.youtube.com",
    "github.com",
    "chatgpt.com",
    "x.com",
    "telegram.org",
    "www.facebook.com",
    "www.wikipedia.org",
    "www.reddit.com",
]
DIRECT_HOSTS = [
    "www.baidu.com",
    "www.qq.com",
    "www.taobao.com",
    "www.bilibili.com",
    "www.apple.com",
]
REJECT_HOSTS = ["mask.icloud.com", "mask-h2.icloud.com"]


def parse(path: Path) -> tuple[dict[str, str], list[tuple[int, str]]]:
    headers: dict[str, str] = {}
    rules: list[tuple[int, str]] = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            key = key.strip().lower()
            if key in RECOGNIZED_HEADERS:
                headers[key] = value.strip()
            continue
        if "," not in line:
            raise ValueError(f"{path}:{number}: not a header or rule line: {line!r}")
        type_text, value = line.split(",", 1)
        value = value.strip()
        try:
            rule_type = int(type_text.strip())
        except ValueError as exc:
            raise ValueError(f"{path}:{number}: bad rule type: {type_text!r}") from exc
        if rule_type not in RULE_TYPES:
            raise ValueError(f"{path}:{number}: unsupported rule type {rule_type}")
        if not value:
            raise ValueError(f"{path}:{number}: empty rule value")
        validate_value(path, number, rule_type, value)
        rules.append((rule_type, value.lower() if rule_type in (2, 3) else value))
    return headers, rules


def validate_value(path: Path, number: int, rule_type: int, value: str) -> None:
    try:
        if rule_type == 0:
            ipaddress.IPv4Network(value, strict=False)
        elif rule_type == 1:
            ipaddress.IPv6Network(value, strict=False)
    except ValueError as exc:
        raise ValueError(f"{path}:{number}: invalid CIDR {value!r}") from exc


def suffix_match(host: str, suffix: str) -> bool:
    return host == suffix or host.endswith("." + suffix)


def domain_hit(host: str, rules: list[tuple[int, str]]) -> tuple[str, int, str] | None:
    """Deepest suffix, else longest keyword, mirroring TierMatchers."""
    best_suffix: tuple[int, str] | None = None
    for rule_type, value in rules:
        if rule_type == 2 and suffix_match(host, value):
            depth = value.count(".") + 1
            if best_suffix is None or depth > best_suffix[0]:
                best_suffix = (depth, value)
    if best_suffix is not None:
        return ("suffix", *best_suffix)

    best_keyword: tuple[int, str] | None = None
    for rule_type, value in rules:
        if rule_type == 3 and value in host:
            if best_keyword is None or len(value) > best_keyword[0]:
                best_keyword = (len(value), value)
    if best_keyword is not None:
        return ("keyword", *best_keyword)
    return None


def route(host: str, rules_by_set: dict[str, list[tuple[int, str]]], proxy_explicit: bool = True) -> str:
    """Return the expected User-tier route for the three recommended sets.

    When ``proxy_explicit`` is false the Proxy set is left on Default, i.e. it
    falls into Neutral.  Any All-Direct User match then wins by tier priority.
    """
    direct_hit = domain_hit(host, rules_by_set["All-Direct"])
    proxy_hit = domain_hit(host, rules_by_set["Proxy"])
    reject_hit = domain_hit(host, rules_by_set["Reject"])

    if not proxy_explicit:
        if direct_hit is not None:
            return "DIRECT"
        if proxy_hit is not None:
            return "PROXY (Neutral -> default route)"
        if reject_hit is not None:
            return "REJECT"
        return "DEFAULT"

    candidates: list[tuple[tuple[str, int, str], str]] = []
    for hit, action in ((direct_hit, "DIRECT"), (proxy_hit, "PROXY"), (reject_hit, "REJECT")):
        if hit is not None:
            candidates.append((hit, action))
    if not candidates:
        return "DEFAULT"
    # suffix/keyword depth; all three sets are in the same User tier and have
    # no exact duplicates, so the deepest hit is sufficient.
    candidates.sort(key=lambda item: (item[0][0] == "suffix", item[0][1]), reverse=True)
    return candidates[0][1]


def exact_overlap(a: list[tuple[int, str]], b: list[tuple[int, str]]) -> list[tuple[int, str]]:
    return sorted(set(a) & set(b))


def approximate_json_bytes(name: str, rules: list[tuple[int, str]]) -> int:
    payload = {
        "id": "00000000-0000-0000-0000-000000000000",
        "name": name,
        "rules": [{"type": rule_type, "value": value} for rule_type, value in rules],
        "updatedAt": 0,
    }
    return len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", default="dist", help="directory containing the built .arrs files")
    args = parser.parse_args()
    directory = Path(args.dir)

    errors: list[str] = []
    warnings: list[str] = []

    files = {
        "All-Direct": directory / "All-Direct.arrs",
        "Proxy": directory / "Proxy.arrs",
        "Reject": directory / "Reject.arrs",
    }
    parsed: dict[str, list[tuple[int, str]]] = {}
    headers: dict[str, dict[str, str]] = {}
    for name, path in files.items():
        if not path.exists():
            errors.append(f"missing {path}")
            continue
        try:
            headers[name], parsed[name] = parse(path)
        except ValueError as exc:
            errors.append(str(exc))

    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    expected_routing = {"All-Direct": "1", "Proxy": "0", "Reject": "2"}
    for name, expected in expected_routing.items():
        actual = headers[name].get("routing")
        if actual != expected:
            errors.append(f"{name}: routing = {actual!r}, expected {expected!r}")
        if not headers[name].get("name"):
            warnings.append(f"{name}: missing name header")

    for name, rules in parsed.items():
        count = len(rules)
        print(f"{name}: {count:,} rules")
        if count > MAX_RULES_CURRENT:
            errors.append(f"{name}: {count:,} rules exceeds Anywhere's {MAX_RULES_CURRENT:,} cap")
        elif count > MAX_RULES_LEGACY:
            warnings.append(
                f"{name}: {count:,} rules needs Anywhere 2.6+; older clients cap at {MAX_RULES_LEGACY:,}"
            )
        sync_bytes = approximate_json_bytes(name, rules)
        if sync_bytes > MAX_SYNC_BYTES:
            warnings.append(
                f"{name}: JSON is ~{sync_bytes / 1_000_000:.1f} MB, above the 900 KB iCloud sync limit"
            )

    for left, right in (("All-Direct", "Proxy"), ("All-Direct", "Reject"), ("Proxy", "Reject")):
        overlap = exact_overlap(parsed[left], parsed[right])
        if overlap:
            errors.append(f"{left}/{right}: {len(overlap)} exact overlaps, e.g. {overlap[:5]}")

    for host in PROXY_HOSTS:
        actual = route(host, parsed, proxy_explicit=True)
        if actual != "PROXY":
            errors.append(f"{host}: expected PROXY, got {actual}")
    for host in DIRECT_HOSTS:
        actual = route(host, parsed, proxy_explicit=True)
        if actual != "DIRECT":
            errors.append(f"{host}: expected DIRECT, got {actual}")
    for host in REJECT_HOSTS:
        actual = route(host, parsed, proxy_explicit=True)
        if actual != "REJECT":
            errors.append(f"{host}: expected REJECT, got {actual}")

    # A direct TLD/parent shadows Proxy only when Proxy is left on Default.
    direct_suffixes = {value for rule_type, value in parsed["All-Direct"] if rule_type == 2}
    shadowed = []
    for rule_type, value in parsed["Proxy"]:
        if rule_type != 2:
            continue
        parts = value.split(".")
        for index in range(1, len(parts)):
            parent = ".".join(parts[index:])
            if parent in direct_suffixes:
                shadowed.append((value, parent))
                break
    if shadowed:
        warnings.append(
            f"{len(shadowed)} Proxy domains sit under an All-Direct suffix; "
            "assign Proxy to PROXY/a specific node, otherwise those hosts go DIRECT"
        )

    direct_cidrs = {(rule_type, value) for rule_type, value in parsed["All-Direct"] if rule_type == 0}
    if (0, str(SYNTHETIC_NETWORK)) in direct_cidrs:
        warnings.append(
            "All-Direct contains 198.18.0.0/15, which overlaps Anywhere's synthetic address pool"
        )

    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)

    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print(f"OK: {len(parsed['All-Direct']):,} direct, {len(parsed['Proxy']):,} proxy, "
          f"{len(parsed['Reject']):,} reject; routing corpus passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
