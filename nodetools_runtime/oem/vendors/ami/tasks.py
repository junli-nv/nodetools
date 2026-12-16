"""AMI Public task extension fields used by HGX BMC implementations."""


def fields(extension):
    if not isinstance(extension, dict):
        return []
    return [(key, extension[key]) for key in ("Type", "Trigger")
            if isinstance(extension.get(key), str) and extension[key]]
