"""ODM module registry."""

from functools import partial
from nodetools_runtime.core import model
from ..errors import CapUnsupported
from .vendors.kaytus.hgx import monitor as kaytus_monitor
from .vendors.smc import monitor as smc_monitor
from .vendors.smc.hgx import firmware as smc_firmware
from nodetools_runtime.oem.vendors.hpe.generic.models import HpeGeneric
from nodetools_runtime.oem.vendors.hpe.generic.dl325_gen10_plus import HpeDl325
from nodetools_runtime.oem.vendors.hpe.generic.dl380_gen11 import HpeDl380Gen11
from nodetools_runtime.core.inventory import RESOURCE_ID_KEYS
from nodetools_runtime.oem.vendors.aivres.hgx.models import Aivres
from nodetools_runtime.oem.vendors.ami.hgx import Ami
from .base import Oem
from nodetools_runtime.oem.vendors.byd.hgx import Byd
from nodetools_runtime.oem.vendors.cisco.hgx import CiscoHgx
from nodetools_runtime.oem.vendors.compal.hgx import Compal
from nodetools_runtime.oem.vendors.dell.hgx import Dell
from nodetools_runtime.oem.vendors.dell.hgx.models import xe9780
from nodetools_runtime.oem.vendors.dell.nvl.common import DellNvl
from nodetools_runtime.oem.vendors.wistron.nvl.gb300.powershelf import DeltaPowerShelf
from nodetools_runtime.oem.vendors.wistron.nvl.gb300.powershelf import DeltaPowerShelfGb300
from nodetools_runtime.oem.vendors.wistron.nvl.gb300.powershelf import legacy_psu_readings
from nodetools_runtime.oem.vendors.nvidia.hgx.dgx import Dgx
from nodetools_runtime.oem.vendors.nvidia.hgx.dgx_b200 import DgxB200
from nodetools_runtime.oem.vendors.nvidia.hgx import dgx_b300
from nodetools_runtime.oem.vendors.hpe.hgx import HpeHgx
from nodetools_runtime.oem.vendors.nvidia.nvl.gb300.nvswitch_tray import NvidiaN5500
from nodetools_runtime.oem.vendors.nvidia.nvl.common import NvidiaNvl
from nodetools_runtime.oem.vendors.hpe.nvl.gb200.compute_tray import HpeGb200
from nodetools_runtime.oem.vendors.hpe.nvl.gb300.compute_tray import HpeGb300
from nodetools_runtime.oem.vendors.lenovo.nvl.gb300.compute_tray import LenovoNvl
from nodetools_runtime.oem.vendors.smc.nvl.gb300.powershelf import LiteOnPowerShelf
from nodetools_runtime.oem.vendors.gigabyte.hgx import Gigabyte
from nodetools_runtime.oem.vendors.gigabyte.hgx.models.b300 import GigabyteB300
from nodetools_runtime.oem.vendors.gigabyte.nvl.gb300.compute_tray import GigabyteGb300
from .redfish import ReadOnlyCompute, RedfishDiscovery
from nodetools_runtime.oem.vendors.inventec.nvl.common import Inventec
from nodetools_runtime.oem.vendors.kaytus.hgx.kr9288_x3 import KaytusKr9288
from nodetools_runtime.oem.vendors.lenovo.hgx import Lenovo
from nodetools_runtime.oem.vendors.netweb.hgx import Netweb
from nodetools_runtime.oem.vendors.smc.hgx.models import Smc
from nodetools_runtime.oem.vendors.smc.hgx.b300 import SmcB300
from nodetools_runtime.oem.vendors.smc.hgx.b200 import SmcB200
from nodetools_runtime.oem.vendors.smc.nvl.gb300.compute_tray import SmcGb300
from nodetools_runtime.oem.vendors.smc.nvl.common import SmcNvl
from nodetools_runtime.oem.vendors.aivres.nvl.common import AivresNvl
from nodetools_runtime.oem.vendors.kaytus.nvl.common import KaytusNvl
from nodetools_runtime.oem.vendors.wiwynn.nvl.common import WiwynnNvl
from nodetools_runtime.oem.vendors.smc.nvl.gb300.powershelf import MegmeetPowerShelf
from nodetools_runtime.oem.vendors.smc.nvl.gb300.powershelf import FlexPowerShelf
from nodetools_runtime.oem.vendors.wistron.nvl.common import Wistron
from nodetools_runtime.oem.vendors.wistron.nvl.gb300.compute_tray import WistronGb300

_MODULES = {
    "gb200": NvidiaNvl(),
    "dell": Dell(),
    "lenovo": Lenovo(),
    "smc": Smc(),
    "ami": Ami(),
    "byd": Byd(),
    "giga": Gigabyte(),
    "dgx": Dgx(),
    "wistron": Wistron(),
    "inventec": Inventec(),
    "aivres": Aivres(),
    "compal": Compal(),
    "netweb": Netweb(),
}

_NVL_COMPUTE = ReadOnlyCompute()
_GENERIC_FALLBACKS = {"hpe": HpeGeneric(name="generic", family="generic")}
_GENERIC_COMPUTE = ReadOnlyCompute(name="generic", family="generic")
_DGX_B300 = dgx_b300.DgxB300()

_PLATFORM_MODULES = {
    ("hgx", "gigabyte", "compute", "b300"): GigabyteB300(),
    ("nvl", "gigabyte", "compute", "gb300"): GigabyteGb300(),
    ("nvl", "nvidia", "nvswitch", "gb300"): NvidiaN5500(),
    ("nvl", "wistron", "compute", "gb300"): WistronGb300(),
    ("nvl", "delta", "powershelf", "gb300"): DeltaPowerShelfGb300(),
    ("nvl", "dell", "compute", None): DellNvl(),
    ("nvl", "lenovo", "compute", "gb300"): LenovoNvl(),
    ("nvl", "hpe", "compute", "gb200"): HpeGb200(),
    ("nvl", "hpe", "compute", "gb300"): HpeGb300(),
    ("hgx", "hpe", "compute", None): HpeHgx(),
    ("hgx", "cisco", "compute", None): CiscoHgx(),
    ("hgx", "dgx", "compute", "b200"): DgxB200(),
    ("hgx", "dgx", "compute", "b300"): _DGX_B300,
    ("nvl", "smc", "compute", "gb300"): SmcGb300(),
    ("nvl", "smc", "compute", None): SmcNvl(),
    ("nvl", "wiwynn", "compute", None): WiwynnNvl(),
    ("nvl", "aivres", "compute", None): AivresNvl(),
    ("nvl", "kaytus", "compute", None): KaytusNvl(),
}

_ROLE_MODULES = {
    ("liteon", "powershelf"): LiteOnPowerShelf(),
    ("delta", "powershelf"): DeltaPowerShelf(),
    ("flex", "powershelf"): FlexPowerShelf(),
    ("megmeet", "powershelf"): MegmeetPowerShelf(),
}

# Older shelves may report only the platform vendor or no vendor at all.
_POWER_SHELF_PSU_FALLBACKS = dict.fromkeys(
    ("delta", "unknown", "nvidia", "dgx"), legacy_psu_readings
)

_GENERIC = Oem()
_PRODUCT_ADAPTERS = {
    "dgx300": _DGX_B300,
    "dl325": HpeDl325(), "dl380": HpeDl380Gen11(), "xe9780": xe9780.XE9780(),
    "smc300": SmcB300(), "smc200": SmcB200(), "kr9288": KaytusKr9288(),
}
_HGX_FALLBACKS = {"kaytus": KaytusKr9288.fallback}


def _read_models(platform):
    return {(p.vendor, p.name): _PRODUCT_ADAPTERS[p.adapter]
            for p in model.PRODUCTS if p.platform == platform}


_GENERIC_READ_MODELS = _read_models("generic")
_HGX_READ_MODELS = _read_models("hgx")


from .catalog import build_vendor_catalog, nvl_registration

# Coverage/organization view. Vendor aliases alone must not select component models.
VENDORS = build_vendor_catalog(
    _MODULES, _PLATFORM_MODULES, _ROLE_MODULES, _GENERIC_READ_MODELS, _HGX_READ_MODELS
)

from .product_roles import check_nvl_identity, for_product_component, register_product_roles, select_component
register_product_roles(VENDORS)


_IDENTITY_HANDLERS = {"Dell": xe9780}
_HOST_HANDLERS = (*_IDENTITY_HANDLERS.values(), dgx_b300)
_SSH_CONSOLES = {"dell-xe9780": xe9780.ssh_console}


def ssh_console(host, user, port, address):
    handler = _SSH_CONSOLES.get(host.vars.get("sol_ssh_profile"))
    if handler:
        return handler(host, user, port, address)


def identity_member(vendor, members):
    handler = _IDENTITY_HANDLERS.get(vendor)
    return handler.identity_member(members) if handler else members[0]


def direct_identity(vendor, redfish):
    if handler := _IDENTITY_HANDLERS.get(vendor):
        return handler.direct_identity(redfish)


def host_manager_candidate(controllers):
    return sum(bool(h.host_manager_candidate(controllers)) for h in _HOST_HANDLERS) == 1


def compute_host(systems):
    matches = [host for h in _HOST_HANDLERS if (host := h.host_pair(systems))]
    return matches[0] if len(matches) == 1 else None


def configured_product(variables):
    """Use the registered product only as a routing hint."""
    if variables.get("system_model"):
        return variables["system_model"]
    gpu = variables.get("gpu")
    if not gpu or variables.get("platform") != "hgx":
        return ""
    matches = [product for (vendor, product), generation in model._MODEL_GENERATIONS.items()
               if vendor == variables.get("oem") and generation == gpu.lower()
               and ((vendor, product) in _HGX_READ_MODELS or
                    model._MODEL_PLATFORMS.get((vendor, product)) == "hgx")]
    return matches[0] if len(matches) == 1 else ""


def firmware_summary(device):
    """Select a model-specific summary only for matching compute inventory."""
    if device.role == "compute" and model.platform_for(device) == "hgx":
        vendor = model.odm_for(device)
        for (brand, _), adapter in _HGX_READ_MODELS.items():
            reader = getattr(adapter, "firmware_summary", None)
            if reader and brand == vendor:
                result = reader(device)
                if result is not None:
                    return result
    return None


def hgx_read_adapter(device):
    if device.role != "compute" or model.platform_for(device) != "hgx":
        return None
    product = model.hardware_identity(device).get("model") or configured_product(device.vars)
    key = (model.odm_for(device), str(product).strip().upper())
    if key not in _HGX_READ_MODELS:
        return None
    expected = model._MODEL_GENERATIONS.get(key)
    if expected and model.generation_for(device) != expected:
        return None
    adapter = _HGX_READ_MODELS[key]
    if adapter is None:
        raise CapUnsupported(f"disabled HGX adapter for {key[0]} {key[1]}")
    return adapter

_DISCOVERED_INFRA = RedfishDiscovery()

# ODM tokens as returned by model.classify, including aliases.
_ALIASES = {
    "gigabyte": "giga",
}


def get(odm):
    key = _ALIASES.get(odm, odm)
    return _MODULES.get(key, _GENERIC)


def for_device(device, capability=None, *, configured_read=False):
    if (verified := hgx_read_adapter(device)) is not None:
        return verified
    platform = model.platform_for(device)
    odm = model.odm_for(device)
    # Inlet normally skips profile discovery. Probe only opted-in HGX models.
    if (configured_read and capability == "inlet" and platform == "hgx" and device.role == "compute"
            and not model.hardware_identity(device).get("model")
            and not any(device.vars.get(k) for k in ("gpu", "generation", "system_model"))):
        for (vendor, _), candidate in _HGX_READ_MODELS.items():
            if vendor == odm and getattr(candidate, "matches_inlet_system", None):
                if candidate.matches_inlet_system(device):
                    return candidate
    configured = device.vars.get("platform")
    if configured in ("gb200", "gb300") or (configured == "nvl" and not device.vars.get("generation")):
        if configured == "nvl":
            configured = device.vars.get("gpu") or "unknown"
        if device.role == "compute" and nvl_registration(VENDORS, odm, configured, device.role)[0] is None:
            return _NVL_COMPUTE
        if configured in VENDORS.get(odm, {}).get("nvl", {}):
            check_nvl_identity(device, odm, configured)
        if device.role in ("nvswitch", "powershelf"):
            return select_component(VENDORS, device, odm, configured, _DISCOVERED_INFRA)
    product_vendor = device.vars.get("product_vendor")
    if product_vendor and platform == "nvl" and device.role in ("nvswitch", "powershelf"):
        return for_product_component(
            VENDORS, product_vendor, model.generation_for(device), device.role, odm)
    if platform == "generic" and device.role == "compute":
        product = str(model.hardware_identity(device).get("model") or
                      device.vars.get("system_model") or "").strip().upper()
        adapter = _GENERIC_READ_MODELS.get((odm, product))
        if adapter is not None and model.generation_for(device) == model._MODEL_GENERATIONS.get((odm, product)):
            return adapter
        return _GENERIC_FALLBACKS.get(odm, _GENERIC_COMPUTE)
    key = (platform, odm, device.role)
    generation = model.generation_for(device)
    for variant in (generation, None):
        if (*key, variant) in _PLATFORM_MODULES:
            module = _PLATFORM_MODULES[(*key, variant)]
            if module is None:
                raise CapUnsupported(f"disabled adapter for {odm}/{generation}/{device.role}")
            return module
    module = _ROLE_MODULES.get((odm, device.role))
    if module is not None:
        return module
    if device.role in ("nvswitch", "powershelf"):
        scoped = any(device.vars.get(field) for field in RESOURCE_ID_KEYS)
        if not scoped and platform == "nvl":
            adapter, _ = nvl_registration(VENDORS, odm, generation, "compute")
            if getattr(adapter, "legacy_infrastructure", False):
                return adapter
        return _DISCOVERED_INFRA
    if platform == "hgx" and device.role == "compute" and odm in _HGX_FALLBACKS:
        fallback = _HGX_FALLBACKS[odm](model.hardware_identity(device), capability)
        if fallback:
            return get(fallback)
    if platform == "nvl" and device.role == "compute":
        adapter, _ = nvl_registration(VENDORS, odm, generation, "compute")
        return adapter or _NVL_COMPUTE
    adapter = get(odm)
    if platform == "hgx" and adapter.family != "hgx":
        return _GENERIC
    return adapter


def powershelf_psu_fallback(device):
    if device.vars.get("product_vendor") or device.vars.get("platform") in ("gb200", "gb300", "nvl"):
        reader = getattr(device.odm, "legacy_psu_reader", None)
        return reader(device) if reader else []
    reader = _POWER_SHELF_PSU_FALLBACKS.get(model.odm_for(device))
    return reader(device) if reader else []


def names():
    return sorted(_MODULES)

# Vendor drivers implement the common collect(host, capability, options) contract.
from .vendors.nvidia.nvl import nvos


MONITOR_READERS = {
    "smc200": partial(smc_monitor.hgx, gpu_sensor=True),
    "smc300": partial(smc_monitor.hgx, gpu_sensor=True),
    "nvl": smc_monitor.nvl,
    "kaytus": kaytus_monitor.summary,
}
MONITOR_PATHS = {"smc200": (smc_monitor.GPU_PATH,), "smc300": (smc_monitor.GPU_PATH,), "nvl": (smc_monitor.GPU_PATH,),
                 "kaytus": (kaytus_monitor.PATH,)}


from .vendors.nvidia.hgx import firmware as dgx_firmware

FIRMWARE_ADAPTERS = {
    smc_firmware.MODEL: smc_firmware,
    **dict.fromkeys(dgx_firmware.MODELS, dgx_firmware),
}


def monitor_plan(variables):
    """Return an optional model-specific summary reader."""
    if variables.get("gpu") and variables.get("platform") == "hgx":
        variables = dict(variables, system_model=configured_product(variables))
    key = (str(variables.get("oem", "")).lower(),
           str(variables.get("system_model", "")).strip().upper())
    if variables.get("role", "compute") != "compute":
        return None
    if variables.get("platform", "hgx") != "hgx":
        return smc_monitor.layout(variables)
    adapter = _HGX_READ_MODELS.get(key)
    choose = getattr(adapter, "monitor_plan", None)
    return choose(variables) if choose else smc_monitor.layout(variables)


def task_metadata(task):
    from .vendors.ami.tasks import fields
    decoders = {"Public": fields}
    extensions = task.get("Oem") or {}
    return [item for namespace, decoder in decoders.items()
            for item in decoder(extensions.get(namespace))]


def help_examples(command):
    """Expose offline examples without selecting or contacting a device."""
    from . import vendors
    return vendors.help_examples(command)
