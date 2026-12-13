"""Additional URL signals; all values are features, never verdict rules."""

from collections import Counter
import math
import re
from urllib.parse import unquote, urlsplit

from .url_features_v2 import FEATURES_V2, extract_features_v2, extractor
from .url_features_v3 import canonicalize_url

PREPROCESSING_VERSION = "canonical-enhanced-v1"
EXTRA_FEATURES = [
    "HostEntropy", "PathEntropy", "HostDigitRatio", "HostHyphens", "HostMaxTokenLength",
    "HostMaxDigitRun", "PathDepth", "PathMaxSegmentLength", "PathDigitRatio", "PathDots",
    "HasUserInfo", "HasNonDefaultPort", "HasPunycode", "PercentEncodedCount", "EncodedDelimiterCount",
    "FragmentLength", "FragmentEntropy", "QueryParamCount", "QueryURLCount", "AuthTokenCount",
    "FinanceTokenCount", "UrgencyTokenCount", "DownloadExtension", "HasDoubleSlashPath",
    "DomainLabelLengthMax", "HostnameTokenCount", "PathTokenCount", "BrandInOtherDomainSubdomain",
]
FEATURES_ENHANCED = FEATURES_V2 + EXTRA_FEATURES
AUTH = ("login", "signin", "verify", "verification", "authenticate", "password", "account", "credential", "로그인", "인증")
FINANCE = ("bank", "payment", "billing", "wallet", "invoice", "refund", "결제", "계좌", "환불")
URGENCY = ("suspend", "expire", "urgent", "confirm", "unlock", "정지", "긴급", "만료")
BRANDS = ("google", "naver", "kakao", "paypal", "microsoft", "apple", "amazon")


def entropy(value):
    if not value:
        return 0.0
    n = len(value)
    return -sum((count / n) * math.log2(count / n) for count in Counter(value).values())


def extract_with_context(url):
    """Return features, canonical spelling and the domain used for splitting."""
    normalized = canonicalize_url(url)
    result = extract_features_v2(normalized)
    parsed = urlsplit(normalized)
    host = parsed.hostname or ""
    path = unquote(parsed.path, errors="replace")
    text = unquote(normalized, errors="replace").lower()
    host_tokens = re.findall(r"[a-z0-9]+", host)
    path_tokens = re.findall(r"[a-z0-9]+", path.lower())
    segments = [part for part in path.split("/") if part]
    params = parsed.query.split("&") if parsed.query else []
    parts = extractor(host)
    extra = {
        "HostEntropy": entropy(host), "PathEntropy": entropy(path),
        "HostDigitRatio": sum(c.isascii() and c.isdigit() for c in host) / max(len(host), 1),
        "HostHyphens": host.count("-"), "HostMaxTokenLength": max(map(len, host_tokens), default=0),
        "HostMaxDigitRun": max(map(len, re.findall(r"[0-9]+", host)), default=0),
        "PathDepth": len(segments), "PathMaxSegmentLength": max(map(len, segments), default=0),
        "PathDigitRatio": sum(c.isascii() and c.isdigit() for c in path) / max(len(path), 1),
        "PathDots": path.count("."), "HasUserInfo": int("@" in parsed.netloc),
        "HasNonDefaultPort": int(parsed.port is not None), "HasPunycode": int("xn--" in host),
        "PercentEncodedCount": len(re.findall(r"%[0-9a-fA-F]{2}", normalized)),
        "EncodedDelimiterCount": len(re.findall(r"%(?:2f|3a|40|3f|3d|26)", normalized, flags=re.I)),
        "FragmentLength": len(parsed.fragment), "FragmentEntropy": entropy(unquote(parsed.fragment)),
        "QueryParamCount": len(params),
        "QueryURLCount": sum("://" in unquote(part.partition("=")[2]).lower() for part in params),
        "AuthTokenCount": sum(token in text for token in AUTH),
        "FinanceTokenCount": sum(token in text for token in FINANCE),
        "UrgencyTokenCount": sum(token in text for token in URGENCY),
        "DownloadExtension": int(bool(re.search(r"\.(?:apk|exe|scr|msi|dmg|zip)$", path, flags=re.I))),
        "HasDoubleSlashPath": int("//" in path),
        "DomainLabelLengthMax": max(map(len, host.split(".")), default=0),
        "HostnameTokenCount": len(host_tokens), "PathTokenCount": len(path_tokens),
        "BrandInOtherDomainSubdomain": sum(brand in parts.subdomain and brand not in parts.domain for brand in BRANDS),
    }
    registered = ".".join(value for value in (parts.domain, parts.suffix) if value) if parts.suffix else host
    return {**result, **extra}, normalized, registered


def extract_features_v4(url):
    return extract_with_context(url)[0]
