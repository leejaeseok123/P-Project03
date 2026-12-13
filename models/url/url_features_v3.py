"""Experimental canonical URL features; not used by the serving V2 model."""

import ipaddress
from urllib.parse import urlsplit, urlunsplit

from .url_features_v2 import FEATURES_V2, extract_features_v2

FEATURES_STRUCTURAL = [name for name in FEATURES_V2 if name not in {"IsHTTPS", "SchemeKnown"}]
PREPROCESSING_VERSION = "canonical-http-root-v1"


def canonicalize_url(url: str) -> str:
    """Unify origin spelling while preserving non-root paths, queries and fragments.

    A missing scheme uses HTTPS only to define model features. This function
    does not navigate to, or establish the security of, the supplied URL.
    """
    if not isinstance(url, str) or not url.strip() or len(url.strip()) > 8192:
        raise ValueError("A URL string between 1 and 8192 characters is required")
    url = url.strip()
    if "\\" in url or any(ord(char) < 32 or ord(char) == 127 for char in url):
        raise ValueError("Ambiguous URL characters")
    candidate = "https:" + url if url.startswith("//") else url if "://" in url else "https://" + url
    parsed = urlsplit(candidate)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("An HTTP(S) hostname is required")
    host = parsed.hostname.rstrip(".").lower()
    try:
        address = ipaddress.ip_address(host)
        host = f"[{address.compressed}]" if address.version == 6 else address.compressed
    except ValueError:
        host = host.encode("idna").decode("ascii")
    if not host or any(char.isspace() for char in host):
        raise ValueError("Invalid hostname")
    port = parsed.port
    if port is not None and port != (443 if scheme == "https" else 80):
        host += f":{port}"
    # Keep credential-bearing phishing URLs as training examples, without
    # exposing their contents in reports or contacting their destinations.
    userinfo = parsed.netloc.rsplit("@", 1)[0] + "@" if "@" in parsed.netloc else ""
    return urlunsplit((scheme, userinfo + host, parsed.path or "/", parsed.query, parsed.fragment))


def extract_features_v3(url: str, *, structural_only: bool = False) -> dict:
    normalized = canonicalize_url(url)
    if structural_only:
        # Remove the prefix from ALL counts/ratios, not just two columns.
        values = extract_features_v2(normalized.split("://", 1)[1])
        return {name: values[name] for name in FEATURES_STRUCTURAL}
    return extract_features_v2(normalized)
