# -*- coding: utf-8 -*-
"""
Dynamic Database Entity Matcher for Semantic AI Compiler (F06).

Grounds Vietnamese natural-language directives against live Facility and
LogisticsOrder records stored in the active database (including newly uploaded
Data Center datasets) with accent-insensitive matching and zero false positives
on vague commands.
"""

import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple


# Generic Vietnamese operational / administrative stopwords that must NOT alone trigger a facility match
STOPWORDS = {
    "khu", "che", "xuat", "cong", "nghiep", "kcx", "kcn", "cum",
    "kho", "tong", "bai", "ve", "tinh", "nha", "may", "xuong",
    "cong", "ty", "tnhh", "cp", "co", "phan", "sx", "san", "xuat",
    "xnk", "dau", "tu", "hang", "tieu", "dung", "cang", "icd", "depot",
    "quan", "phuong", "tp", "hcm", "tphcm", "ho", "chi", "minh", "q7", "q1",
    "mo", "rong", "bac", "nam", "dong", "tay", "trung", "tam",
    "uu", "tien", "bao", "ve", "cuu", "ho", "may", "bom", "nhan", "luc",
    "don", "giao", "xe", "tai", "duong", "ngap", "mua", "trieu",
    "benh", "vien", "y", "te", "thuoc", "gia", "tri", "cao", "vip",
    "tai", "o", "cho", "va", "cac", "cua", "voi", "trong", "den", "tu",
}


def normalize_vi(text: str) -> str:
    """Lowercase, fold Vietnamese accents (đ->d), and collapse punctuation into spaces."""
    if not text:
        return ""
    s = text.lower().replace("đ", "d")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^a-z0-9=]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _extract_fid_tags(text: str) -> List[str]:
    return [m.lower() for m in re.findall(r"fid\s*=\s*(\d+)", text or "", flags=re.IGNORECASE)]


def _extract_facility_distinctive_phrases(name: str) -> Tuple[str, List[str]]:
    """
    Extract normalized core name and distinctive non-stopword n-grams for a facility.
    Example:
      'Khu chế xuất (KCX) Tân Thuận (fid=76)' -> ('khu che xuat kcx tan thuan', ['tan thuan'])
      'Công ty TNHH SX Hàng tiêu dùng Bình Tiên - Biti's (fid=87)' -> (..., ['binh tien', 'biti s', 'bitis'])
    """
    no_fid = re.sub(r"\(\s*fid\s*=\s*\d+\s*\)", " ", name or "", flags=re.IGNORECASE)
    full_norm = normalize_vi(no_fid)

    # Also build compact apostrophe-free variant for brands like "Biti's" -> "bitis"
    compact_norm = normalize_vi(re.sub(r"['’]", "", no_fid))

    tokens = [t for t in full_norm.split() if t and t not in STOPWORDS and not t.isdigit()]
    compact_tokens = [t for t in compact_norm.split() if t and t not in STOPWORDS and not t.isdigit()]

    phrases: List[str] = []
    # Contiguous distinctive phrase from cleaned tokens
    if len(tokens) >= 2:
        phrases.append(" ".join(tokens))
        # Also include 2-word distinctive spans (e.g., "tan thuan", "tan tao", "vinh loc", "linh trung", "cat lai")
        for i in range(len(tokens) - 1):
            phrases.append(f"{tokens[i]} {tokens[i + 1]}")
    elif len(tokens) == 1 and len(tokens[0]) >= 5:
        phrases.append(tokens[0])

    # Single distinctive brand tokens (length >= 5, e.g., "bitis", "cholimex", "furukawa", "pouyuen", "nidec")
    for tok in compact_tokens:
        if len(tok) >= 5 and tok not in STOPWORDS:
            phrases.append(tok)

    # Deduplicate while preserving order
    deduped = list(dict.fromkeys(p for p in phrases if len(p) >= 4))
    return full_norm, deduped


def match_facilities_in_command(
    user_command: str,
    facilities: List[Dict[str, Any]],
    preferred_dataset_version_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Match Facility entries referenced in a Vietnamese user command.
    Prioritizes exact fid=XX tags and facilities inside preferred_dataset_version_id.
    """
    if not user_command or not facilities:
        return []

    cmd_norm = normalize_vi(user_command)
    cmd_compact = normalize_vi(re.sub(r"['’]", "", user_command))
    cmd_fids = set(_extract_fid_tags(user_command))

    # Avoid false facility matches on explicit medical hospital delivery commands unless fid= or explicit kho/kcx/kcn mentioned
    has_explicit_facility_cue = bool(
        cmd_fids or re.search(r"\b(kcx|kcn|khu che xuat|khu cong nghiep|nha may|xuong|kho|cang|icd|bao ve|may bom)\b", cmd_norm)
    )
    has_explicit_order_cue = bool(re.search(r"\b(don hang|giao don|giao hang|ord_|dh_)\b", cmd_norm))

    scored: List[Tuple[int, int, Dict[str, Any]]] = []
    for fac in facilities:
        fid_id = str(fac.get("id", ""))
        fac_name = str(fac.get("name", ""))
        fac_ver = fac.get("dataset_version_id")
        is_preferred = 1 if (preferred_dataset_version_id and fac_ver == preferred_dataset_version_id) else 0

        score = 0
        # 1. Exact UUID match
        if fid_id and fid_id.lower() in user_command.lower():
            score = 100

        # 2. Exact fid=XX tag match
        fac_fids = set(_extract_fid_tags(fac_name))
        if score == 0 and cmd_fids and fac_fids and (cmd_fids & fac_fids):
            score = 95

        # 3. Full normalized name or distinctive phrase match
        if score == 0:
            full_norm, phrases = _extract_facility_distinctive_phrases(fac_name)
            if len(full_norm) >= 8 and full_norm in cmd_norm:
                score = 90
            elif not (has_explicit_order_cue and not has_explicit_facility_cue):
                best_len = 0
                for ph in phrases:
                    if f" {ph} " in f" {cmd_norm} " or f" {ph} " in f" {cmd_compact} ":
                        if len(ph) > best_len:
                            best_len = len(ph)
                if best_len >= 5:
                    score = 70 + min(15, best_len)

        if score > 0:
            scored.append((score, is_preferred, fac))

    if not scored:
        return []

    # Sort by highest match score, then active dataset version preference
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)

    top_score = scored[0][0]
    # Keep high-precision matches: if exact ID/fid=XX (>=95) or full name (>=90) matched,
    # do NOT dilute with looser partial substring matches from unrelated facilities.
    if top_score >= 95:
        scored = [s for s in scored if s[0] >= 95]
    elif top_score >= 90:
        scored = [s for s in scored if s[0] >= 90]
    else:
        scored = [s for s in scored if s[0] >= top_score - 3]

    # Prefer matches inside the active/preferred dataset version when available
    if preferred_dataset_version_id and any(s[1] == 1 for s in scored):
        scored = [s for s in scored if s[1] == 1]

    # Deduplicate by normalized core facility name (excluding fid tag)
    seen_names = set()
    results: List[Dict[str, Any]] = []
    for _, _, fac in scored:
        norm_key = normalize_vi(re.sub(r"\(\s*fid\s*=\s*\d+\s*\)", "", fac.get("name", ""), flags=re.IGNORECASE))
        if norm_key in seen_names:
            continue
        seen_names.add(norm_key)
        results.append(fac)

    return results


def match_orders_in_command(
    user_command: str,
    orders: List[Dict[str, Any]],
) -> List[str]:
    """Match real LogisticsOrder IDs or customer/destination codes mentioned in the command."""
    if not user_command or not orders:
        return []

    cmd_norm = normalize_vi(user_command)
    matched_ids: List[str] = []
    for o in orders:
        oid = str(o.get("id", ""))
        cust = str(o.get("customer_node_code", ""))
        dest = str(o.get("destination_node", ""))
        if oid and oid.lower() in user_command.lower():
            matched_ids.append(oid)
            continue
        if cust and len(cust) >= 5 and normalize_vi(cust) in cmd_norm:
            matched_ids.append(cust)
            continue
        if dest and len(dest) >= 6 and normalize_vi(dest) in cmd_norm:
            matched_ids.append(dest)
    return list(dict.fromkeys(matched_ids))
