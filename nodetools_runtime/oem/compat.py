"""Preserve public import and certificate identities while moving implementations."""
import sys


def preserve_legacy_identity(module_name, legacy_name, class_names, alias=True):
    """Expose the same class objects, without copying code or extending support."""
    module = sys.modules[module_name]
    for name in class_names:
        getattr(module, name).__module__ = legacy_name
    if alias:
        sys.modules[legacy_name] = module
    else:
        legacy = sys.modules[legacy_name]
        for name in class_names:
            setattr(legacy, name, getattr(module, name))
