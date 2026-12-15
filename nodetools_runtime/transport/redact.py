"""Sanitize diagnostic copies only. Never change the actual request."""
import re

_SECRET = re.compile(r"password|passwd|secret|token|authorization|cookie|credential|api[-_]?key|privatekey|^pass$", re.I)


def safe_value(value):
    if isinstance(value, dict):
        return {k: "[redacted]" if _SECRET.search(str(k)) else safe_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [safe_value(v) for v in value]
    if isinstance(value, str):
        value = re.sub(r"(?i)([a-z][a-z0-9+.-]*://)[^/\s?#]*@", r"\1", value)
        return re.sub(r"([?&])([^&=?]+)=([^&#]*)",
                      lambda m: m[1]+m[2]+"=[redacted]" if _SECRET.search(m[2]) else m[0], value)
    return value
