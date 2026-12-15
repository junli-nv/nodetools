"""Explicit defaults for synthetic BMC inventories."""
DEFAULTS = """[all:vars]
oem=dell
platform=hgx
bmc_username=fixture
bmc_password=fixture
ipmi_bmc_username=fixture
ipmi_bmc_password=fixture
"""
NVL = DEFAULTS.replace("oem=dell", "oem=smc").replace("platform=hgx", "platform=nvl\ngpu=gb300")
