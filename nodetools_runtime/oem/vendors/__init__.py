"""Vendor/BMC adapter namespace."""

from . import aivres, byd, compal, dell, gigabyte, hpe, lenovo, netweb, nvidia, smc, wistron


def help_examples(command):
    """Yield vendor-owned example groups in display order."""
    for vendor in (smc, dell, hpe, aivres, byd, compal, netweb, nvidia, lenovo, wistron, gigabyte):
        yield from vendor.HELP_EXAMPLES.get(command, ())
