#!/usr/bin/env python3
"""Build comprehensive Anywhere .arrs rule sets.

Routing model (mirrors the reference Stash configuration):

  * default route -> proxy
  * GFW-Proxy.arrs, Telegram-IP.arrs -> PROXY
  * CN-Domains-*.arrs, CN-IP.arrs -> DIRECT
  * Apple.arrs, Microsoft-CN.arrs, Steam-CN.arrs, Steam-Direct.arrs,
    Games-CN.arrs, Game-Downloads.arrs, OneDrive-Sync.arrs,
    Custom-Direct.arrs, LAN.arrs -> DIRECT
  * iCloud-Relay-Reject.arrs -> REJECT
  * Policy.amod bundles the PROXY and REJECT sets into one module subscription

gfw / proxy / Telegram domains are removed from every DIRECT set, so the
default proxy wins even when a domain also appears in a Chinese rule source.
Sources: Loyalsoldier, blackmatrix7, Karing, MetaCubeX, XTLS
Xray-rules-dat and ACL4SSR.
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import math
import os
import re
import sys
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Iterator

DEFAULT_REPO = "lhxyzCJ/anywhere-proxy-rule"
USER_AGENT = "anywhere-proxy-rule/2.0 (+https://github.com/lhxyzCJ/anywhere-proxy-rule)"

# Current Anywhere builds allow 200,000 rules per custom set (the
# documentation still mentions 100,000).  Individual CN sets are still split
# conservatively so they also work on older builds.
MAX_RULES_PER_SET = 200_000
MODULE_MAX_ENCODED_BYTES = 900_000
DEFAULT_SPLIT_LIMIT = 90_000
CHINA_TZ = timezone(timedelta(hours=8))

LOYAL = "Loyalsoldier/clash-rules"
BM7 = "blackmatrix7/ios_rule_script"
KARING = "KaringX/karing-ruleset"
META = "MetaCubeX/meta-rules-dat"
XRAY_RELEASE = "https://github.com/XTLS/Xray-rules-dat/releases/latest/download/{asset}"

# Domains that are too broad to live in a DIRECT set.  Exact matches only:
# specific subdomains such as apple.com.akadns.net remain allowed.
BROAD_DIRECT_SUFFIXES = {
    "akadns.net",
    "akamaized.net",
    "akamai.net",
    "amazonaws.com",
    "azureedge.net",
    "cloudfront.net",
    "edgekey.net",
    "edgesuite.net",
    "fastly.net",
    "googleapis.com",
    "googleusercontent.com",
    "gstatic.com",
}

GENERIC_TLDS = {
    "ai",
    "app",
    "biz",
    "blog",
    "cloud",
    "club",
    "co",
    "com",
    "dev",
    "info",
    "io",
    "live",
    "me",
    "net",
    "news",
    "online",
    "org",
    "shop",
    "site",
    "top",
    "xyz",
}

# Privacy / DNS-leak test sites must never be DIRECT, otherwise the test page
# itself is resolved by the local ISP resolver and reports a Chinese DNS IP.
# blackmatrix7's ChinaMax_Domain currently contains browserleaks.com.
NEVER_DIRECT_DOMAINS = {
    "browserleaks.com",
    "browserleaks.io",
    "browserleaks.net",
    "browserleaks.org",
    "dnsleaktest.com",
    "ipleak.net",
    "whoer.net",
    "dnscheck.tools",
    "dnschecker.org",
    "whatleaks.com",
    "test-ipv6.com",
    "ipv6-test.com",
    "whatismyipaddress.com",
}

# Steam split, matching the reference configuration:
#   * download / China CDN domains -> DIRECT
#   * store, community, login, chat and CM servers -> PROXY
# steamserver.net is a CM/login server even though it is often listed as a
# download endpoint, so it stays on the proxy side.  steamcdn-a.akamaihd.net
# is proxy as well (gfw-first).  steamcontent.com is explicitly DIRECT in the
# reference config even though Loyalsoldier's proxy list contains it, so it is
# protected by DIRECT_PRIORITY_DOMAINS below.
STEAM_DOWNLOAD_DOMAINS = {
    "steamcontent.com",
    "steamcontent.tnkjmec.com",
    "steampipe.akamaized.net",
    "cm.steampowered.com",
    "client-update.queniuqe.com",
    "dl.steam.clngaa.com",
    "st.dl.bscstorage.net",
    "st.dl.eccdnx.com",
    "st.dl.pinyuncloud.com",
    "dl.steam.ksyna.com",
    "lv.queniujq.cn",
    "xz.pphimalayanrt.com",
    "steampowered.com.8686c.com",
    "content.steamchina.com",
}

STEAM_PROXY_DOMAINS = {
    "steamserver.net",
    "steamusercontent.com",
    "steampowered.com",
    "steamcommunity.com",
    "steamstatic.com",
    "steam-chat.com",
    "steam.tv",
    "steam-api.com",
    "steamcdn-a.akamaihd.net",
}

# Explicit DIRECT rules from the reference configuration, plus the domains
# that must stay DIRECT even if gfw / proxy lists contain them.  These are
# removed from the generated proxy set and never filtered out of DIRECT sets.
CUSTOM_DIRECT_DOMAINS = {
    "tingyun.com",
    "aliapp.org",
    "hentre.top",
    "hentre.com",
    "cmpjjj.com",
    "ntp.org.cn",
}

ONEDRIVE_SYNC_DOMAINS = {
    "storage.live.com",
    "files.1drv.com",
    "1drv.ms",
}

ICLOUD_RELAY_DOMAINS = {
    "mask.icloud.com",
    "mask-h2.icloud.com",
}

DIRECT_PRIORITY_DOMAINS = (
    CUSTOM_DIRECT_DOMAINS
    | ONEDRIVE_SYNC_DOMAINS
    | {"cm.steampowered.com", "steamcontent.com"}
)

# Apple-owned CIDR ranges from the reference configuration.
APPLE_CIDRS = (
    "17.0.0.0/8",
    "63.92.224.0/19",
    "65.199.22.0/23",
    "139.178.128.0/18",
    "144.178.0.0/19",
    "144.178.36.0/22",
    "144.178.48.0/20",
    "192.35.50.0/24",
    "198.183.17.0/24",
    "205.180.175.0/24",
    "2403:300::/32",
    "2620:149::/32",
    "2a01:b740::/32",
)

Rule = tuple[int, str]


def mirrors(repo: str, ref: str, path: str) -> tuple[str, ...]:
    return (
        f"https://cdn.jsdelivr.net/gh/{repo}@{ref}/{path}",
        f"https://fastly.jsdelivr.net/gh/{repo}@{ref}/{path}",
        f"https://raw.githubusercontent.com/{repo}/{ref}/{path}",
    )


@dataclass(frozen=True)
class Download:
    key: str
    urls: tuple[str, ...]
    min_bytes: int
    label: str


@dataclass
class Parsed:
    rules: list[Rule]
    invalid: int = 0
    skipped: int = 0


DOWNLOADS: tuple[Download, ...] = (
    # Loyalsoldier / Clash
    Download("loyalsoldier-direct", mirrors(LOYAL, "release", "direct.txt"), 1_500_000, "Loyalsoldier direct"),
    Download("loyalsoldier-cncidr", mirrors(LOYAL, "release", "cncidr.txt"), 100_000, "Loyalsoldier cncidr"),
    Download("loyalsoldier-apple", mirrors(LOYAL, "release", "apple.txt"), 4_000, "Loyalsoldier apple"),
    Download("loyalsoldier-icloud", mirrors(LOYAL, "release", "icloud.txt"), 800, "Loyalsoldier icloud"),
    Download("loyalsoldier-lancidr", mirrors(LOYAL, "release", "lancidr.txt"), 300, "Loyalsoldier lancidr"),
    Download("loyalsoldier-private", mirrors(LOYAL, "release", "private.txt"), 2_000, "Loyalsoldier private"),
    Download("loyalsoldier-gfw", mirrors(LOYAL, "release", "gfw.txt"), 80_000, "Loyalsoldier gfw"),
    Download("loyalsoldier-proxy", mirrors(LOYAL, "release", "proxy.txt"), 500_000, "Loyalsoldier proxy"),
    Download("loyalsoldier-telegramcidr", mirrors(LOYAL, "release", "telegramcidr.txt"), 200, "Loyalsoldier telegramcidr"),
    # blackmatrix7 / Clash
    Download("bm7-chinamax-domain", mirrors(BM7, "master", "rule/Clash/ChinaMax/ChinaMax_Domain.yaml"), 1_500_000, "blackmatrix7 ChinaMax domain"),
    Download("bm7-chinamax-ip", mirrors(BM7, "master", "rule/Clash/ChinaMax/ChinaMax_IP.yaml"), 150_000, "blackmatrix7 ChinaMax IP"),
    Download("bm7-apple-domain", mirrors(BM7, "master", "rule/Clash/Apple/Apple_Domain.yaml"), 25_000, "blackmatrix7 Apple domain"),
    Download("bm7-apple", mirrors(BM7, "master", "rule/Clash/Apple/Apple.yaml"), 500, "blackmatrix7 Apple rules"),
    # Karing / sing-box geo data
    Download("karing-cn", mirrors(KARING, "sing", "geo/geosite/cn.json"), 1_500_000, "Karing geosite cn"),
    Download("karing-apple", mirrors(KARING, "sing", "geo/geosite/apple.json"), 30_000, "Karing geosite apple"),
    Download("karing-microsoft-cn", mirrors(KARING, "sing", "geo/geosite/microsoft@cn.json"), 3_000, "Karing geosite microsoft@cn"),
    Download("karing-nintendo-cn", mirrors(KARING, "sing", "geo/geosite/nintendo@cn.json"), 100, "Karing geosite nintendo@cn"),
    Download("karing-steam-cn", mirrors(KARING, "sing", "geo/geosite/steam@cn.json"), 100, "Karing geosite steam@cn"),
    Download("karing-games-cn", mirrors(KARING, "sing", "geo/geosite/category-games@cn.json"), 1_000, "Karing category-games@cn"),
    Download("karing-game-downloads", mirrors(KARING, "sing", "geo/geosite/category-game-platforms-download.json"), 10_000, "Karing game-platforms-download"),
    Download("karing-cn-ip", mirrors(KARING, "sing", "geo/geoip/cn.json"), 130_000, "Karing geoip cn"),
    Download("karing-private-ip", mirrors(KARING, "sing", "geo/geoip/private.json"), 300, "Karing geoip private"),
    # MetaCubeX geosite lists used by the reference configuration
    Download("meta-microsoft-cn", mirrors(META, "meta", "geo/geosite/microsoft@cn.list"), 2_000, "MetaCubeX microsoft@cn"),
    Download("meta-steam-cn", mirrors(META, "meta", "geo/geosite/steam@cn.list"), 300, "MetaCubeX steam@cn"),
    Download("meta-games-cn", mirrors(META, "meta", "geo/geosite/category-games@cn.list"), 500, "MetaCubeX category-games@cn"),
    Download("meta-game-downloads", mirrors(META, "meta", "geo/geosite/category-game-platforms-download.list"), 10_000, "MetaCubeX game-platforms-download"),
    Download("meta-telegram", mirrors(META, "meta", "geo/geosite/telegram.list"), 200, "MetaCubeX telegram"),
    # Karing's bundled ACL4SSR rule fragments
    Download("acl4ssr-china-domain", mirrors(KARING, "sing", "ACL4SSR/ChinaDomain.json"), 5_000, "ACL4SSR ChinaDomain"),
    Download("acl4ssr-china-ip", mirrors(KARING, "sing", "ACL4SSR/ChinaIp.json"), 80_000, "ACL4SSR ChinaIp"),
    Download("acl4ssr-apple", mirrors(KARING, "sing", "ACL4SSR/Apple.json"), 300, "ACL4SSR Apple"),
    # XTLS Xray-maintained geo rules
    Download("xray-geosite", (XRAY_RELEASE.format(asset="geosite.dat"),), 5_000_000, "XTLS geosite.dat"),
    Download("xray-geoip", (XRAY_RELEASE.format(asset="geoip-lite.dat"),), 2_000_000, "XTLS geoip-lite.dat"),
)


def parse_payload(text: str) -> list[str]:
    """Parse a Clash rule-provider style ``payload:`` text file."""
    values: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("- "):
            line = line[2:].strip()
        elif line.endswith(":"):
            continue
        if len(line) >= 2 and line[0] == line[-1] and line[0] in "'\"":
            line = line[1:-1]
        if line:
            values.append(line)
    return values


def normalize_domain(value: str) -> str | None:
    value = value.strip().strip("'\"").strip()
    if value.startswith("+.") or value.startswith("*."):
        value = value[2:]
    value = value.lstrip(".").rstrip(".").lower()
    if not value or len(value) > 253:
        return None
    # Reject stray single characters such as the malformed Karing @cn lists.
    if "." not in value and len(value) == 1:
        return None

    if any(ord(char) > 127 for char in value):
        try:
            value = value.encode("idna").decode("ascii").lower()
        except UnicodeError:
            return None

    labels = value.split(".")
    if any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels):
        return None
    return value


def valid_keyword(value: str) -> bool:
    value = value.strip().lower()
    return (
        len(value) >= 2
        and value not in {".", ".."}
        and bool(re.fullmatch(r"[a-z0-9._-]+", value))
    )


def network_rule(network: ipaddress.IPv4Network | ipaddress.IPv6Network) -> Rule:
    """Convert a network, folding IPv4-mapped IPv6 ranges back to IPv4."""
    if isinstance(network, ipaddress.IPv6Network):
        mapped = network.network_address.ipv4_mapped
        if mapped is not None and network.prefixlen > 96:
            prefix = network.prefixlen - 96
            return 0, str(ipaddress.ip_network((mapped, prefix), strict=False))
    return (0 if network.version == 4 else 1), str(network)


def to_rule(value: str) -> Rule | None:
    """Convert one source entry to an Anywhere ``(type, value)`` rule."""
    value = value.strip().strip("'\"").strip()
    if not value:
        return None

    try:
        network = ipaddress.ip_network(value, strict=False)
    except ValueError:
        pass
    else:
        return network_rule(network)

    domain = normalize_domain(value)
    if domain:
        return 2, domain
    return None


def parse_clash_value(value: str) -> Rule | None:
    value = value.strip().strip("'\"").strip()
    if not value:
        return None

    if "," in value:
        prefix, rest = value.split(",", 1)
        prefix = prefix.strip().upper()
        rest = rest.split(",", 1)[0].strip()

        if prefix in {"DOMAIN", "DOMAIN-SUFFIX"}:
            domain = normalize_domain(rest)
            return (2, domain) if domain else None
        if prefix == "DOMAIN-KEYWORD":
            keyword = rest.lower().strip()
            return (3, keyword) if valid_keyword(keyword) else None
        if prefix in {"IP-CIDR", "IP-CIDR6"}:
            return to_rule(rest)
        # PROCESS-NAME, IP-ASN, GEOIP, RULE-SET and similar are unsupported.
        return None

    return to_rule(value)


def parse_clash(text: str) -> Parsed:
    rules: list[Rule] = []
    invalid = 0
    for value in parse_payload(text):
        rule = parse_clash_value(value)
        if rule:
            rules.append(rule)
        else:
            invalid += 1
    return Parsed(rules, invalid)


def parse_karing_json(data: bytes) -> Parsed:
    document = json.loads(data.decode("utf-8"))
    rules: list[Rule] = []
    invalid = 0
    skipped = 0

    for item in document.get("rules", []):
        for key in ("domain", "domain_suffix"):
            for value in item.get(key, []):
                rule = to_rule(value)
                if rule:
                    rules.append(rule)
                else:
                    invalid += 1
        for value in item.get("domain_keyword", []):
            keyword = str(value).lower().strip()
            if valid_keyword(keyword):
                rules.append((3, keyword))
            else:
                invalid += 1
        for value in item.get("ip_cidr", []):
            rule = to_rule(value)
            if rule:
                rules.append(rule)
            else:
                invalid += 1
        skipped += len(item.get("domain_regex", []))
        skipped += len(item.get("process_name", []))
        skipped += len(item.get("package_name", []))

    return Parsed(rules, invalid, skipped)


# ---------------------------------------------------------------------------
# Minimal protobuf reader for XTLS geosite.dat / geoip.dat
# ---------------------------------------------------------------------------


def _read_varint(data: bytes, position: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        if position >= len(data):
            raise ValueError("truncated varint")
        byte = data[position]
        position += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, position
        shift += 7
        if shift > 63:
            raise ValueError("varint too long")


def _proto_fields(data: bytes) -> Iterator[tuple[int, int, object]]:
    position = 0
    while position < len(data):
        key, position = _read_varint(data, position)
        field = key >> 3
        wire = key & 0x07
        if wire == 0:
            value, position = _read_varint(data, position)
        elif wire == 2:
            length, position = _read_varint(data, position)
            end = position + length
            if end > len(data):
                raise ValueError("truncated length-delimited field")
            value = data[position:end]
            position = end
        elif wire == 1:
            value = data[position : position + 8]
            position += 8
        elif wire == 5:
            value = data[position : position + 4]
            position += 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
        yield field, wire, value


def _parse_xray_attribute(data: bytes) -> tuple[str, bool]:
    key = ""
    value = False
    for field, wire, raw in _proto_fields(data):
        if field == 1 and wire == 2:
            key = raw.decode("utf-8", "replace").lower()
        elif field == 2 and wire == 0:
            value = bool(raw)
    return key, value


def _parse_xray_domain(data: bytes) -> tuple[int, str, set[str]]:
    rule_type = 0
    value = ""
    attributes: set[str] = set()
    for field, wire, raw in _proto_fields(data):
        if field == 1 and wire == 0:
            rule_type = int(raw)
        elif field == 2 and wire == 2:
            value = raw.decode("utf-8", "replace")
        elif field == 3 and wire == 2:
            key, enabled = _parse_xray_attribute(raw)
            if key and enabled:
                attributes.add(key)
    return rule_type, value, attributes


def parse_xray_geosite(data: bytes) -> dict[str, list[tuple[int, str, set[str]]]]:
    sites: dict[str, list[tuple[int, str, set[str]]]] = {}
    for field, wire, raw in _proto_fields(data):
        if field != 1 or wire != 2:
            continue
        code = ""
        domains: list[tuple[int, str, set[str]]] = []
        for inner_field, inner_wire, inner in _proto_fields(raw):
            if inner_field == 1 and inner_wire == 2:
                code = inner.decode("utf-8", "replace")
            elif inner_field == 2 and inner_wire == 2:
                domains.append(_parse_xray_domain(inner))
        if code:
            sites.setdefault(code, []).extend(domains)
    return sites


def parse_xray_geoip(data: bytes) -> dict[str, list[Rule]]:
    sites: dict[str, list[Rule]] = {}
    for field, wire, raw in _proto_fields(data):
        if field != 1 or wire != 2:
            continue
        code = ""
        cidrs: list[Rule] = []
        for inner_field, inner_wire, inner in _proto_fields(raw):
            if inner_field == 1 and inner_wire == 2:
                code = inner.decode("utf-8", "replace")
            elif inner_field == 2 and inner_wire == 2:
                address = None
                prefix = 0
                for cidr_field, cidr_wire, cidr_value in _proto_fields(inner):
                    if cidr_field == 1 and cidr_wire == 2:
                        address = cidr_value
                    elif cidr_field == 2 and cidr_wire == 0:
                        prefix = int(cidr_value)
                if address is None:
                    continue
                try:
                    network = ipaddress.ip_network(
                        (ipaddress.ip_address(address), prefix), strict=False
                    )
                except ValueError:
                    continue
                cidrs.append(network_rule(network))
        if code:
            sites.setdefault(code, []).extend(cidrs)
    return sites


def xray_site_rules(
    sites: dict[str, list[tuple[int, str, set[str]]]],
    categories: Iterable[str],
    only_cn: bool = False,
) -> Parsed:
    rules: list[Rule] = []
    invalid = 0
    skipped = 0
    for category in categories:
        for rule_type, value, attributes in sites.get(category, []):
            if rule_type == 1:
                skipped += 1
                continue
            if only_cn and "cn" not in attributes:
                skipped += 1
                continue
            rule = to_rule(value)
            if rule:
                rules.append(rule)
            else:
                invalid += 1
    return Parsed(rules, invalid, skipped)


# ---------------------------------------------------------------------------
# Download and output helpers
# ---------------------------------------------------------------------------


def fetch_one(
    spec: Download,
    cache_dir: Path | None,
    refresh: bool,
    attempts: int,
    timeout: int,
) -> tuple[bytes, str]:
    cache_path = cache_dir / spec.key if cache_dir else None
    if cache_path and cache_path.exists() and not refresh:
        data = cache_path.read_bytes()
        if len(data) >= spec.min_bytes:
            return data, f"cache:{cache_path}"

    errors: list[str] = []
    for attempt in range(1, attempts + 1):
        for url in spec.urls:
            try:
                request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    if response.status != 200:
                        raise RuntimeError(f"HTTP {response.status}")
                    data = response.read()
                if len(data) < spec.min_bytes:
                    raise RuntimeError(
                        f"only {len(data)} bytes, expected at least {spec.min_bytes}"
                    )
                if cache_path:
                    cache_path.parent.mkdir(parents=True, exist_ok=True)
                    cache_path.write_bytes(data)
                return data, url
            except Exception as exc:  # noqa: BLE001 - mirror fallback is intentional
                errors.append(f"{url}: {type(exc).__name__}: {exc}")
        if attempt < attempts:
            time.sleep(attempt * 2)

    raise RuntimeError("; ".join(errors[-6:]))


def download_all(
    specs: Iterable[Download],
    cache_dir: Path | None,
    refresh: bool,
    attempts: int,
    timeout: int,
) -> dict[str, tuple[bytes, str]]:
    specs = tuple(specs)
    results: dict[str, tuple[bytes, str]] = {}
    errors: list[str] = []

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            pool.submit(fetch_one, spec, cache_dir, refresh, attempts, timeout): spec
            for spec in specs
        }
        for future in as_completed(futures):
            spec = futures[future]
            try:
                results[spec.key] = future.result()
                print(f"fetched {spec.label}: {len(results[spec.key][0]):,} bytes", flush=True)
            except Exception as exc:  # noqa: BLE001 - aggregated below
                errors.append(f"{spec.key}: {exc}")
                print(f"  ! failed {spec.label}: {exc}", file=sys.stderr, flush=True)

    if errors:
        raise RuntimeError("failed to download sources:\n" + "\n".join(errors))
    return results


def dedupe_sorted(rules: Iterable[Rule]) -> list[Rule]:
    return sorted(set(rules), key=lambda rule: (rule[0], rule[1]))


def collapse_suffixes(rules: Iterable[Rule]) -> list[Rule]:
    """Drop suffixes already covered by a shorter suffix in the same set."""
    ordered = dedupe_sorted(rules)
    suffixes = {value for rule_type, value in ordered if rule_type == 2}
    result: list[Rule] = []
    for rule_type, value in ordered:
        if rule_type == 2:
            labels = value.split(".")
            if any(".".join(labels[index:]) in suffixes for index in range(1, len(labels))):
                continue
        result.append((rule_type, value))
    return result


def denied_direct_value(value: str, denylist: set[str]) -> bool:
    return any(value == blocked or value.endswith("." + blocked) for blocked in denylist)


def under_any(value: str, suffixes: set[str]) -> bool:
    """Return True when ``value`` equals or is a subdomain of a suffix."""
    labels = value.split(".")
    for index in range(len(labels)):
        if ".".join(labels[index:]) in suffixes:
            return True
    return False


def is_steam_download(value: str) -> bool:
    return under_any(value, STEAM_DOWNLOAD_DOMAINS)


def is_steam_domain(value: str) -> bool:
    return "steam" in value


def safe_direct(rules: Iterable[Rule]) -> list[Rule]:
    result: list[Rule] = []
    for rule_type, value in rules:
        if rule_type in (2, 3) and value in BROAD_DIRECT_SUFFIXES:
            continue
        if rule_type in (2, 3) and value in GENERIC_TLDS:
            continue
        if rule_type in (2, 3) and denied_direct_value(value, NEVER_DIRECT_DOMAINS):
            continue
        if rule_type in (2, 3) and is_steam_domain(value) and not is_steam_download(value):
            continue
        result.append((rule_type, value))
    return result


def safe_cn_domains(rules: Iterable[Rule]) -> list[Rule]:
    """Prevent a malformed upstream entry such as ``com`` from matching all."""
    result: list[Rule] = []
    for rule_type, value in rules:
        if rule_type in (2, 3) and value in GENERIC_TLDS and value != "cn":
            continue
        if rule_type in (2, 3) and denied_direct_value(value, NEVER_DIRECT_DOMAINS):
            continue
        if rule_type in (2, 3) and is_steam_domain(value) and not is_steam_download(value):
            continue
        result.append((rule_type, value))
    return result


def safe_steam_cn(rules: Iterable[Rule]) -> list[Rule]:
    """Keep Steam China platform domains but drop store/community/CM servers."""
    result: list[Rule] = []
    for rule_type, value in rules:
        if rule_type in (2, 3) and value in BROAD_DIRECT_SUFFIXES:
            continue
        if rule_type in (2, 3) and value in GENERIC_TLDS:
            continue
        if rule_type in (2, 3) and denied_direct_value(value, NEVER_DIRECT_DOMAINS):
            continue
        if (
            rule_type == 2
            and under_any(value, STEAM_PROXY_DOMAINS)
            and not under_any(value, DIRECT_PRIORITY_DOMAINS)
        ):
            continue
        result.append((rule_type, value))
    return result


def filter_gfw_rules(rules: Iterable[Rule]) -> list[Rule]:
    """Build the explicit gfw / Telegram PROXY set.

    Custom domains, the explicit Steam / OneDrive DIRECT exceptions and
    iCloud Private Relay rejection are excluded.  Apple, Microsoft, Steam and
    game domains that appear in gfw intentionally stay on the proxy side.
    """
    result: list[Rule] = []
    for rule_type, value in rules:
        if rule_type in (2, 3) and value in GENERIC_TLDS:
            continue
        if rule_type == 2 and under_any(value, DIRECT_PRIORITY_DOMAINS):
            continue
        if rule_type == 2 and under_any(value, ICLOUD_RELAY_DOMAINS):
            continue
        result.append((rule_type, value))
    return result


def filter_proxy_rules(rules: Iterable[Rule]) -> list[Rule]:
    """Build the combined gfw / proxy / Telegram blocklist used for CN sets.

    The reference configuration puts the ``proxy`` rule-set after Apple,
    Microsoft, Steam, games, OneDrive and the ``direct`` set, but before the
    CN CIDR / geosite CN fallbacks.  Domains that must stay DIRECT because
    they are explicit earlier rules are excluded here.
    """
    result: list[Rule] = []
    for rule_type, value in rules:
        if rule_type in (2, 3) and value in GENERIC_TLDS:
            continue
        if rule_type == 2 and under_any(value, DIRECT_PRIORITY_DOMAINS):
            continue
        if rule_type == 2 and under_any(value, ICLOUD_RELAY_DOMAINS):
            continue
        result.append((rule_type, value))
    return result


def strip_proxy_direct(rules: Iterable[Rule], proxy_suffixes: set[str]) -> list[Rule]:
    """Drop DIRECT domain rules that would otherwise override a gfw/proxy rule."""
    result: list[Rule] = []
    for rule_type, value in rules:
        if (
            rule_type == 2
            and not under_any(value, DIRECT_PRIORITY_DOMAINS)
            and under_any(value, proxy_suffixes)
        ):
            continue
        result.append((rule_type, value))
    return result


def drop_under_suffixes(rules: Iterable[Rule], suffixes: set[str]) -> list[Rule]:
    """Drop domain rules covered by a DIRECT suffix set."""
    result: list[Rule] = []
    for rule_type, value in rules:
        if rule_type == 2 and under_any(value, suffixes):
            continue
        result.append((rule_type, value))
    return result


def strip_reject_domains(rules: Iterable[Rule]) -> list[Rule]:
    result: list[Rule] = []
    for rule_type, value in rules:
        if rule_type == 2 and under_any(value, ICLOUD_RELAY_DOMAINS):
            continue
        result.append((rule_type, value))
    return result


def subtract_networks(rules: Iterable[Rule], blocked: Iterable[str]) -> list[Rule]:
    """Remove CIDR rules contained in a higher-priority proxy network."""
    blocked_networks = []
    for value in blocked:
        try:
            blocked_networks.append(ipaddress.ip_network(value))
        except ValueError:
            continue

    result: list[Rule] = []
    for rule_type, value in rules:
        if rule_type in (0, 1):
            try:
                network = ipaddress.ip_network(value)
            except ValueError:
                result.append((rule_type, value))
                continue
            if any(
                network.version == blocked_network.version
                and network.subnet_of(blocked_network)
                for blocked_network in blocked_networks
            ):
                continue
        result.append((rule_type, value))
    return result


def split_even(rules: list[Rule], limit: int, min_parts: int = 2) -> list[list[Rule]]:
    """Split into balanced, stable parts, each no larger than ``limit``."""
    if not rules:
        raise RuntimeError("cannot split an empty rule set")
    if limit < 1 or limit > MAX_RULES_PER_SET:
        raise ValueError(f"split limit must be between 1 and {MAX_RULES_PER_SET}")

    part_count = max(min_parts, math.ceil(len(rules) / limit))
    part_size = math.ceil(len(rules) / part_count)
    return [rules[index : index + part_size] for index in range(0, len(rules), part_size)]


def write_arrs(
    path: Path,
    name: str,
    rules: list[Rule],
    source_note: str,
    generated_at: str,
    routing: int = 1,
) -> dict[str, object]:
    if routing not in (0, 1, 2):
        raise ValueError(f"routing must be 0 (Default), 1 (DIRECT) or 2 (REJECT), got {routing}")
    lines = [
        f"name = {name}",
        f"routing = {routing}",
        f"# Generated at {generated_at}",
        f"# Source: {source_note}",
        "# Rule types: 0 IPv4 CIDR, 1 IPv6 CIDR, 2 domain suffix, 3 domain keyword",
        f"# Rules: {len(rules)}",
        "",
    ]
    lines.extend(f"{rule_type}, {value}" for rule_type, value in rules)
    lines.append("")
    data = "\n".join(lines).encode("utf-8")
    path.write_bytes(data)

    return {
        "file": path.name,
        "name": name,
        "rules": len(rules),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "routing": routing,
    }


def validate_arrs(path: Path, expected_rules: int, expected_routing: int = 1) -> None:
    """Re-parse an output file roughly the way Anywhere does."""
    name = ""
    routing = ""
    count = 0
    seen: set[Rule] = set()

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            key = key.strip().lower()
            if key == "name":
                name = value.strip()
                continue
            if key == "routing":
                routing = value.strip()
                continue
        if "," not in line:
            continue
        prefix, value = line.split(",", 1)
        prefix = prefix.strip()
        value = value.strip()
        if prefix not in {"0", "1", "2", "3"} or not value:
            raise RuntimeError(f"{path}: invalid rule line: {line!r}")
        if len(value.encode("utf-8")) > 65_535:
            raise RuntimeError(f"{path}: rule value is too long")
        count += 1
        seen.add((int(prefix), value))

    if not name:
        raise RuntimeError(f"{path}: missing name header")
    if routing not in {"0", "1", "2"}:
        raise RuntimeError(f"{path}: routing header must be 0, 1 or 2, got {routing!r}")
    if int(routing) != expected_routing:
        raise RuntimeError(
            f"{path}: routing header is {routing}, expected {expected_routing}"
        )
    if count != expected_rules:
        raise RuntimeError(f"{path}: wrote {expected_rules} rules but parsed {count}")
    if count > MAX_RULES_PER_SET:
        raise RuntimeError(f"{path}: {count} rules exceeds the {MAX_RULES_PER_SET} limit")
    if len(seen) != count:
        raise RuntimeError(f"{path}: duplicate rules found")


def module_encoded_size(
    module_name: str,
    sections: list[tuple[str, int, list[Rule]]],
    repo: str,
    subscription_name: str = "Policy.amod",
    updated_at: float = 788_000_000.0,
) -> int:
    """Estimate the UTF-8 JSON size Anywhere stores for a module."""
    module = {
        "id": "00000000-0000-0000-0000-000000000000",
        "name": module_name,
        "enabled": True,
        "subscriptionURL": f"https://github.com/{repo}/releases/latest/download/{subscription_name}",
        "routingRuleSets": [],
        "mitmRuleSets": [],
        "updatedAt": updated_at,
    }
    for index, (name, _routing, rules) in enumerate(sections, start=1):
        module["routingRuleSets"].append(
            {
                "id": f"00000000-0000-0000-0000-{index:012d}",
                "name": name,
                "rules": [{"type": rule_type, "value": value} for rule_type, value in rules],
            }
        )
    encoded = json.dumps(
        module,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return len(encoded)


def write_amod(
    path: Path,
    module_name: str,
    sections: list[tuple[str, int, list[Rule]]],
    source_note: str,
    generated_at: str,
) -> dict[str, object]:
    """Write a module that bundles routing sets with different actions."""
    lines = [
        f"name = {module_name}",
        f"# Generated at {generated_at}",
        f"# Source: {source_note}",
        "",
    ]
    set_info: list[dict[str, object]] = []
    for name, routing, rules in sections:
        if routing not in (0, 1, 2):
            raise ValueError(f"routing must be 0 (Default), 1 (DIRECT) or 2 (REJECT), got {routing}")
        lines.extend(
            [
                "[Routing]",
                f"name = {name}",
                f"routing = {routing}",
                f"# Rules: {len(rules)}",
                "",
            ]
        )
        lines.extend(f"{rule_type}, {value}" for rule_type, value in rules)
        lines.append("")
        set_info.append({"name": name, "rules": len(rules), "routing": routing})

    data = "\n".join(lines).encode("utf-8")
    path.write_bytes(data)
    return {
        "file": path.name,
        "name": module_name,
        "rules": sum(len(rules) for _name, _routing, rules in sections),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "routing": "MODULE",
        "sets": set_info,
    }


def validate_amod(path: Path, expected: list[tuple[str, int, int]]) -> None:
    """Re-parse a generated .amod file and verify every section."""
    module_name = ""
    sections: list[dict[str, object]] = []
    current: dict[str, object] | None = None

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.lower() == "[routing]":
            current = {"name": "", "routing": None, "rules": []}
            sections.append(current)
            continue
        if line.startswith("[") and line.endswith("]"):
            raise RuntimeError(f"{path}: unsupported section {line}")
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            key = key.strip().lower()
            value = value.strip()
            if current is None:
                if key == "name":
                    module_name = value
                continue
            if key == "name":
                current["name"] = value
            elif key == "routing":
                if value not in {"0", "1", "2"}:
                    raise RuntimeError(f"{path}: routing header must be 0, 1 or 2, got {value!r}")
                current["routing"] = int(value)
            continue
        if current is None:
            continue
        if "," not in line:
            raise RuntimeError(f"{path}: invalid rule line: {line!r}")
        prefix, value = line.split(",", 1)
        prefix = prefix.strip()
        value = value.strip()
        if prefix not in {"0", "1", "2", "3"} or not value:
            raise RuntimeError(f"{path}: invalid rule line: {line!r}")
        if len(value.encode("utf-8")) > 65_535:
            raise RuntimeError(f"{path}: rule value is too long")
        current["rules"].append((int(prefix), value))

    if not module_name:
        raise RuntimeError(f"{path}: missing module name header")
    if len(sections) != len(expected):
        raise RuntimeError(f"{path}: wrote {len(sections)} sections, expected {len(expected)}")

    for section, (name, routing, count) in zip(sections, expected):
        if section["name"] != name:
            raise RuntimeError(f"{path}: section name is {section['name']!r}, expected {name!r}")
        if section["routing"] != routing:
            raise RuntimeError(
                f"{path}: section {name!r} routing is {section['routing']!r}, expected {routing}"
            )
        rules = section["rules"]
        if not isinstance(rules, list) or len(rules) != count:
            raise RuntimeError(f"{path}: section {name!r} wrote {count} rules but parsed {len(rules)}")
        if len(set(rules)) != len(rules):
            raise RuntimeError(f"{path}: section {name!r} contains duplicate rules")
        if count > MAX_RULES_PER_SET:
            raise RuntimeError(f"{path}: section {name!r} exceeds the {MAX_RULES_PER_SET} rule limit")


def require(label: str, rules: list[Rule], minimum: int) -> None:
    if len(rules) < minimum:
        raise RuntimeError(f"{label}: only {len(rules)} rules, expected at least {minimum}")


def build(args: argparse.Namespace) -> dict[str, object]:
    now_utc = datetime.now(timezone.utc).replace(microsecond=0)
    release_date = now_utc.astimezone(CHINA_TZ).strftime("%Y.%m.%d")
    generated_at = now_utc.isoformat().replace("+00:00", "Z")
    release_tag = "rules-" + release_date

    cache_dir = Path(args.cache_dir) if args.cache_dir else None
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)

    downloaded = download_all(
        DOWNLOADS,
        cache_dir,
        refresh=args.refresh,
        attempts=args.attempts,
        timeout=args.timeout,
    )

    def text(key: str) -> str:
        return downloaded[key][0].decode("utf-8")

    parsed: dict[str, Parsed] = {}
    for key in (
        "loyalsoldier-direct",
        "loyalsoldier-cncidr",
        "loyalsoldier-apple",
        "loyalsoldier-icloud",
        "loyalsoldier-lancidr",
        "loyalsoldier-private",
        "loyalsoldier-gfw",
        "loyalsoldier-proxy",
        "loyalsoldier-telegramcidr",
        "bm7-chinamax-domain",
        "bm7-chinamax-ip",
        "bm7-apple-domain",
        "bm7-apple",
        "meta-microsoft-cn",
        "meta-steam-cn",
        "meta-games-cn",
        "meta-game-downloads",
        "meta-telegram",
    ):
        parsed[key] = parse_clash(text(key))

    for key in (
        "karing-cn",
        "karing-apple",
        "karing-microsoft-cn",
        "karing-nintendo-cn",
        "karing-steam-cn",
        "karing-games-cn",
        "karing-game-downloads",
        "karing-cn-ip",
        "karing-private-ip",
        "acl4ssr-china-domain",
        "acl4ssr-china-ip",
        "acl4ssr-apple",
    ):
        parsed[key] = parse_karing_json(downloaded[key][0])

    geosite = parse_xray_geosite(downloaded["xray-geosite"][0])
    geoip = parse_xray_geoip(downloaded["xray-geoip"][0])
    parsed["xray-cn"] = xray_site_rules(geosite, ("CN", "GEOLOCATION-CN", "TLD-CN"))
    parsed["xray-apple"] = xray_site_rules(geosite, ("APPLE",))
    parsed["xray-microsoft-cn"] = xray_site_rules(geosite, ("MICROSOFT",), only_cn=True)
    parsed["xray-games-cn"] = xray_site_rules(
        geosite, ("NINTENDO", "STEAM", "EPICGAMES"), only_cn=True
    )
    parsed["xray-cn-ip"] = Parsed(geoip.get("CN", []))
    parsed["xray-private-ip"] = Parsed(geoip.get("PRIVATE", []))

    # Guard against silently publishing a truncated source.
    for key, minimum in {
        "loyalsoldier-direct": 100_000,
        "loyalsoldier-cncidr": 4_000,
        "loyalsoldier-apple": 150,
        "loyalsoldier-icloud": 40,
        "loyalsoldier-lancidr": 20,
        "loyalsoldier-private": 100,
        "loyalsoldier-gfw": 4_000,
        "loyalsoldier-proxy": 10_000,
        "loyalsoldier-telegramcidr": 5,
        "bm7-chinamax-domain": 100_000,
        "bm7-chinamax-ip": 10_000,
        "bm7-apple-domain": 1_300,
        "bm7-apple": 10,
        "meta-microsoft-cn": 100,
        "meta-steam-cn": 5,
        "meta-games-cn": 10,
        "meta-game-downloads": 100,
        "meta-telegram": 10,
        "karing-cn": 100_000,
        "karing-apple": 1_500,
        "karing-microsoft-cn": 150,
        "karing-cn-ip": 4_000,
        "karing-games-cn": 5,
        "karing-game-downloads": 50,
        "acl4ssr-china-domain": 500,
        "acl4ssr-china-ip": 5_000,
        "acl4ssr-apple": 20,
        "xray-cn": 5_000,
        "xray-apple": 1_500,
        "xray-microsoft-cn": 100,
        "xray-games-cn": 10,
        "xray-cn-ip": 4_000,
    }.items():
        require(key, parsed[key].rules, minimum)

    def combine(keys: Iterable[str]) -> list[Rule]:
        rules: set[Rule] = set()
        for key in keys:
            rules.update(parsed[key].rules)
        return dedupe_sorted(rules)

    # Explicit gfw / Telegram PROXY set.  The reference configuration puts
    # gfw before Apple, Microsoft, Steam, games and OneDrive, so those
    # categories are stripped with this suffix set below.
    gfw_force = filter_gfw_rules(
        set(combine(("loyalsoldier-gfw", "meta-telegram")))
        | {(2, domain) for domain in STEAM_PROXY_DOMAINS}
    )
    gfw_suffixes = {value for rule_type, value in gfw_force if rule_type == 2}

    # Combined gfw / proxy / Telegram blocklist for the broad CN sets.  The
    # reference configuration places the proxy rule-set before cncidr and
    # geosite:cn, but after the explicit direct categories.
    proxy_all = filter_proxy_rules(
        set(
            combine(
                (
                    "loyalsoldier-gfw",
                    "loyalsoldier-proxy",
                    "meta-telegram",
                )
            )
        )
        | {(2, domain) for domain in STEAM_PROXY_DOMAINS}
    )
    proxy_suffixes = {value for rule_type, value in proxy_all if rule_type == 2}
    telegram_cidrs = [
        value
        for rule_type, value in parsed["loyalsoldier-telegramcidr"].rules
        if rule_type in (0, 1)
    ]
    telegram_ip = dedupe_sorted(
        (rule_type, value)
        for rule_type, value in parsed["loyalsoldier-telegramcidr"].rules
        if rule_type in (0, 1)
    )

    cn_all = combine(
        (
            "loyalsoldier-direct",
            "karing-cn",
            "bm7-chinamax-domain",
            "xray-cn",
            "acl4ssr-china-domain",
        )
    )
    cn_domains = [rule for rule in cn_all if rule[0] in (2, 3)]
    cn_ip_from_domains = [rule for rule in cn_all if rule[0] in (0, 1)]

    cn_ip_all = set(
        combine(
            (
                "loyalsoldier-cncidr",
                "karing-cn-ip",
                "bm7-chinamax-ip",
                "xray-cn-ip",
                "acl4ssr-china-ip",
            )
        )
    )
    cn_ip_all.update(cn_ip_from_domains)
    cn_ip = dedupe_sorted(rule for rule in cn_ip_all if rule[0] in (0, 1))
    cn_domains = safe_cn_domains(
        dedupe_sorted(cn_domains + [rule for rule in cn_ip_all if rule[0] in (2, 3)])
    )
    # gfw / proxy / Telegram win over every DIRECT set.
    cn_domains = strip_reject_domains(strip_proxy_direct(cn_domains, proxy_suffixes))
    cn_ip = subtract_networks(cn_ip, telegram_cidrs)

    apple = safe_direct(
        combine(
            (
                "loyalsoldier-apple",
                "loyalsoldier-icloud",
                "karing-apple",
                "xray-apple",
                "bm7-apple-domain",
                "bm7-apple",
                "acl4ssr-apple",
            )
        )
    )
    apple_rules = list(apple)
    for cidr in APPLE_CIDRS:
        rule = to_rule(cidr)
        if rule:
            apple_rules.append(rule)
    apple = strip_reject_domains(
        strip_proxy_direct(dedupe_sorted(apple_rules), gfw_suffixes)
    )

    microsoft_cn = safe_direct(
        combine(
            (
                "karing-microsoft-cn",
                "meta-microsoft-cn",
                "xray-microsoft-cn",
            )
        )
    )
    microsoft_cn = strip_reject_domains(
        strip_proxy_direct(microsoft_cn, gfw_suffixes)
    )

    steam_cn = safe_steam_cn(combine(("karing-steam-cn", "meta-steam-cn")))
    steam_cn = strip_reject_domains(strip_proxy_direct(steam_cn, gfw_suffixes))
    steam = dedupe_sorted((2, domain) for domain in STEAM_DOWNLOAD_DOMAINS)
    steam = strip_proxy_direct(steam, gfw_suffixes)

    games_cn = safe_direct(
        combine(
            (
                "karing-games-cn",
                "meta-games-cn",
                "karing-nintendo-cn",
                "xray-games-cn",
            )
        )
    )
    games_cn = strip_reject_domains(strip_proxy_direct(games_cn, gfw_suffixes))

    game_downloads = safe_direct(
        combine(("karing-game-downloads", "meta-game-downloads"))
    )
    game_downloads = strip_reject_domains(
        strip_proxy_direct(game_downloads, gfw_suffixes)
    )

    onedrive_sync = dedupe_sorted((2, domain) for domain in ONEDRIVE_SYNC_DOMAINS)
    onedrive_sync = strip_proxy_direct(onedrive_sync, gfw_suffixes)
    custom_direct = dedupe_sorted((2, domain) for domain in CUSTOM_DIRECT_DOMAINS)
    reject = dedupe_sorted((2, domain) for domain in ICLOUD_RELAY_DOMAINS)

    lan = combine(
        (
            "loyalsoldier-lancidr",
            "loyalsoldier-private",
            "karing-private-ip",
            "xray-private-ip",
        )
    )

    # Final explicit PROXY set: gfw + proxy + Telegram + Steam proxy domains.
    # Domains covered by the explicit DIRECT categories are removed so that
    # Apple / Microsoft / Steam / games / OneDrive / custom / LAN always keep
    # their direct verdict.  The broad CN sets are intentionally not part of
    # this filter: the proxy list already won over them during construction.
    explicit_direct_suffixes = {
        value
        for rules in (
            apple,
            microsoft_cn,
            steam_cn,
            steam,
            games_cn,
            game_downloads,
            onedrive_sync,
            custom_direct,
            lan,
        )
        for rule_type, value in rules
        if rule_type == 2
    }
    proxy_force = drop_under_suffixes(
        filter_gfw_rules(
            set(
                combine(
                    (
                        "loyalsoldier-gfw",
                        "loyalsoldier-proxy",
                        "meta-telegram",
                    )
                )
            )
            | {(2, domain) for domain in STEAM_PROXY_DOMAINS}
        ),
        explicit_direct_suffixes,
    )

    # One module can carry both the PROXY and REJECT sets.  Collapse redundant
    # subdomains so the module stays under Anywhere's 900,000-byte JSON limit;
    # suffix matching semantics are unchanged by the collapse.
    module_proxy = collapse_suffixes(
        dedupe_sorted(set(proxy_force) | set(telegram_ip))
    )
    module_reject = reject
    module_sections = [
        ("Proxy", 0, module_proxy),
        ("Reject", 2, module_reject),
    ]
    module_size = module_encoded_size("Policy", module_sections, args.repo)
    if module_size > MODULE_MAX_ENCODED_BYTES:
        raise RuntimeError(
            f"Policy module encodes to {module_size} bytes, exceeding "
            f"Anywhere's {MODULE_MAX_ENCODED_BYTES}-byte limit"
        )

    require("CN domains", cn_domains, 80_000)
    require("CN IP", cn_ip, 12_000)
    require("Apple", apple, 1_500)
    require("Microsoft CN", microsoft_cn, 100)
    require("Steam CN", steam_cn, 5)
    require("Steam download", steam, 14)
    require("Games CN", games_cn, 10)
    require("Game downloads", game_downloads, 100)
    require("OneDrive sync", onedrive_sync, 3)
    require("Custom direct", custom_direct, 6)
    require("LAN", lan, 100)
    require("GFW proxy", proxy_force, 5_000)
    require("Telegram IP", telegram_ip, 5)
    require("iCloud relay reject", reject, 2)

    # All DIRECT sets can be merged into one subscription.  Deduplicate
    # across sets to stay well below the 200k cap.
    all_direct = dedupe_sorted(
        set(cn_domains)
        | set(cn_ip)
        | set(apple)
        | set(microsoft_cn)
        | set(steam_cn)
        | set(steam)
        | set(games_cn)
        | set(game_downloads)
        | set(onedrive_sync)
        | set(custom_direct)
        | set(lan)
    )
    require("All direct", all_direct, 100_000)
    if len(all_direct) > MAX_RULES_PER_SET:
        raise RuntimeError(
            f"merged DIRECT set has {len(all_direct)} rules, exceeding the "
            f"{MAX_RULES_PER_SET} rule limit"
        )

    cn_parts = split_even(cn_domains, args.limit, min_parts=2)
    outputs: list[tuple[str, str, list[Rule], str, int]] = []
    for index, part in enumerate(cn_parts, start=1):
        outputs.append(
            (
                f"CN-Domains-{index}.arrs",
                f"国内域名直连 {index}/{len(cn_parts)}",
                part,
                "Loyalsoldier + blackmatrix7 + Karing + XTLS Xray + ACL4SSR",
                1,
            )
        )
    outputs.extend(
        [
            (
                "CN-IP.arrs",
                "国内 IP 直连",
                cn_ip,
                "Loyalsoldier + blackmatrix7 + Karing + XTLS Xray + ACL4SSR",
                1,
            ),
            (
                "Apple.arrs",
                "Apple 直连",
                apple,
                "Loyalsoldier + blackmatrix7 + Karing + XTLS Xray + ACL4SSR + Apple CIDR",
                1,
            ),
            (
                "Microsoft-CN.arrs",
                "微软中国区直连",
                microsoft_cn,
                "Karing + MetaCubeX + XTLS Xray microsoft@cn",
                1,
            ),
            (
                "Steam-CN.arrs",
                "Steam 中国区直连",
                steam_cn,
                "Karing + MetaCubeX steam@cn",
                1,
            ),
            (
                "Steam-Direct.arrs",
                "Steam 下载直连",
                steam,
                "Steam download CDN domains",
                1,
            ),
            (
                "Games-CN.arrs",
                "国内游戏平台直连",
                games_cn,
                "MetaCubeX category-games@cn + Karing + XTLS Xray @cn",
                1,
            ),
            (
                "Game-Downloads.arrs",
                "游戏下载 CDN 直连",
                game_downloads,
                "MetaCubeX + Karing category-game-platforms-download",
                1,
            ),
            (
                "OneDrive-Sync.arrs",
                "OneDrive 同步直连",
                onedrive_sync,
                "Reference OneDrive sync domains",
                1,
            ),
            (
                "Custom-Direct.arrs",
                "自定义直连",
                custom_direct,
                "Reference explicit DIRECT domains",
                1,
            ),
            (
                "LAN.arrs",
                "局域网直连",
                lan,
                "Loyalsoldier + Karing + XTLS Xray",
                1,
            ),
            (
                "All-Direct.arrs",
                "全部直连（合并订阅）",
                all_direct,
                "Merged CN + Apple + Microsoft + Steam + Games + Game-Downloads + OneDrive + Custom + LAN",
                1,
            ),
            (
                "GFW-Proxy.arrs",
                "gfw / proxy / Telegram 代理",
                proxy_force,
                "Loyalsoldier gfw + proxy + MetaCubeX telegram + Steam proxy domains",
                0,
            ),
            (
                "Telegram-IP.arrs",
                "Telegram IP",
                telegram_ip,
                "Loyalsoldier telegramcidr",
                0,
            ),
            (
                "iCloud-Relay-Reject.arrs",
                "iCloud 私人中继拦截",
                reject,
                "iCloud Private Relay domains",
                2,
            ),
        ]
    )

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in list(out_dir.glob("*.arrs")) + list(out_dir.glob("*.amod")) + [
        out_dir / "manifest.json",
        out_dir / "RELEASE_NOTES.md",
        out_dir / "SHA256SUMS",
        out_dir / "status.json",
    ]:
        if stale.exists():
            stale.unlink()

    routing_names = {0: "PROXY", 1: "DIRECT", 2: "REJECT"}
    files: list[dict[str, object]] = []
    for filename, name, rules, source, routing in outputs:
        path = out_dir / filename
        info = write_arrs(path, name, rules, source, generated_at, routing=routing)
        validate_arrs(path, len(rules), routing)
        files.append(
            {
                **info,
                "routing": routing_names[routing],
                "source": source,
            }
        )
        print(f"wrote {path} ({len(rules)} rules)", flush=True)

    amod_path = out_dir / "Policy.amod"
    amod_info = write_amod(
        amod_path,
        "Policy",
        module_sections,
        "Merged gfw / proxy / Telegram / Steam PROXY and iCloud Private Relay REJECT",
        generated_at,
    )
    validate_amod(
        amod_path,
        [(name, routing, len(rules)) for name, routing, rules in module_sections],
    )
    amod_info["encoded_bytes"] = module_size
    amod_info["source"] = "Merged gfw / proxy / Telegram / Steam PROXY and iCloud Private Relay REJECT"
    files.append(amod_info)
    print(
        f"wrote {amod_path} ({amod_info['rules']} rules, {module_size} encoded bytes)",
        flush=True,
    )

    source_info: dict[str, dict[str, object]] = {}
    for spec in DOWNLOADS:
        data, url = downloaded[spec.key]
        source_info[spec.key] = {
            "label": spec.label,
            "url": url,
            "bytes": len(data),
        }

    parsed_info = {
        key: {
            "rules": len(value.rules),
            "invalid": value.invalid,
            "skipped": value.skipped,
        }
        for key, value in sorted(parsed.items())
    }

    manifest: dict[str, object] = {
        "generated_at": generated_at,
        "release_tag": release_tag,
        "repo": args.repo,
        "split_limit": args.limit,
        "max_rules_per_set": MAX_RULES_PER_SET,
        "sources": source_info,
        "parsed": parsed_info,
        "files": files,
        "groups": {
            "cn_domains": len(cn_domains),
            "cn_ip": len(cn_ip),
            "apple": len(apple),
            "microsoft_cn": len(microsoft_cn),
            "steam_cn": len(steam_cn),
            "steam_download": len(steam),
            "games_cn": len(games_cn),
            "game_downloads": len(game_downloads),
            "onedrive_sync": len(onedrive_sync),
            "custom_direct": len(custom_direct),
            "lan": len(lan),
            "gfw_proxy": len(proxy_force),
            "telegram_ip": len(telegram_ip),
            "reject": len(reject),
            "policy_module": len(module_proxy) + len(module_reject),
            "all_direct": len(all_direct),
        },
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    checksum_lines = [f"{item['sha256']}  {item['file']}" for item in files]
    (out_dir / "SHA256SUMS").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    status = {
        "updated_at": generated_at,
        "release_tag": release_tag,
        "files": {str(item["file"]): item["rules"] for item in files},
    }
    (out_dir / "status.json").write_text(
        json.dumps(status, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    base_url = f"https://github.com/{args.repo}/releases/latest/download"
    notes = f"""# Anywhere 分流规则 {release_date.replace('.', '-')}

## 订阅

共 2 个：1 个规则订阅 + 1 个模块订阅。

| 类型 | 文件 | 内容 |
| --- | --- | --- |
| 规则订阅 | `All-Direct.arrs` | DIRECT：国内域名/IP、Apple、微软中国区、Steam 中国区与下载、游戏下载、OneDrive 同步、自定义域名、局域网 |
| 模块订阅 | `Policy.amod` | `Proxy` 设为 PROXY；`Reject` 设为 REJECT |

- [All-Direct.arrs]({base_url}/All-Direct.arrs)
- [Policy.amod]({base_url}/Policy.amod)

## 使用方法

1. 路由模式选 **Rule**，默认路由选代理。
2. 在 **Routing** 添加 `All-Direct.arrs`，动作设为 **DIRECT**。
3. 在 **Modules** 添加 `Policy.amod` 模块订阅，并启用模块。
4. 进入该模块，把 `Proxy` 设为 **PROXY**；`Reject` 保持 **REJECT**。
5. 内置服务保持 **Default**。

> `Proxy` 的 PROXY 动作首次导入时手动选一次，订阅刷新不会覆盖。

> 模块和规则订阅分开管理，不能把模块拖到 `All-Direct` 上方。模块内的路由集与 `All-Direct` 同在 User 层，按后缀具体程度匹配；完全相同的规则由独立规则订阅优先。

## 规则内容

- **DIRECT**：国内域名与 IP、Apple/iCloud、微软中国区、Steam 中国区与下载 CDN、国内游戏平台、游戏下载 CDN、OneDrive 同步、自定义域名、局域网。
- **PROXY**：gfw、proxy、Telegram、Steam 商店/社区/登录/CM。
- **REJECT**：`mask.icloud.com`、`mask-h2.icloud.com`。
"""
    (out_dir / "RELEASE_NOTES.md").write_text(notes, encoding="utf-8")

    print(
        f"done: {len(files)} files, "
        f"{sum(len(rules) for _, _, rules, _, _ in outputs):,} rules",
        flush=True,
    )
    return manifest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="dist", help="output directory (default: dist)")
    parser.add_argument(
        "--repo",
        default=os.environ.get("GITHUB_REPOSITORY", DEFAULT_REPO),
        help="owner/repo used in release links",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_SPLIT_LIMIT,
        help=f"maximum rules per file (default: {DEFAULT_SPLIT_LIMIT})",
    )
    parser.add_argument(
        "--cache-dir",
        default=None,
        help="cache downloaded sources in this directory",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="ignore cached sources and download again",
    )
    parser.add_argument("--attempts", type=int, default=2, help="download attempts per mirror")
    parser.add_argument("--timeout", type=int, default=60, help="download timeout in seconds")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.limit > MAX_RULES_PER_SET:
        print(f"error: --limit cannot exceed {MAX_RULES_PER_SET}", file=sys.stderr)
        return 2
    try:
        build(args)
    except Exception as exc:  # noqa: BLE001 - top-level CLI error reporting
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
