import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from nodetools_runtime.oem.vendors.dell.hgx import pxe_binding as px


class TestPreference(unittest.TestCase):
    def setUp(self):
        self.ports = {f"NIC.Slot.{s}-{p}-1": (f"0200000000{s}{p}", f"Root/{s}/NIC")
                      for s in (1, 6) for p in (1, 2)}
        self.attrs = dict(BootMode="Uefi", NumberOfPxeDevices="4", Slot1="Enabled", Slot6="Enabled")
        self.entries = []
        for kind in ("Pxe", "Http"):
            for i in range(1, 5):
                k = f"{kind}Dev{i}"
                self.attrs[k+"Protocol"] = "IPv4"
                self.attrs[k+"VlanEnDis"] = "Disabled"
                for suffix, values in (("EnDis", ["Disabled", "Enabled"]), ("Interface", ["IB", *self.ports])):
                    self.attrs[k+suffix] = values[0]
                    self.entries.append(dict(AttributeName=k+suffix, Hidden=False, ReadOnly=False,
                                             Type="Enumeration", Value=[dict(ValueName=v) for v in values]))
        self.attrs["PxeDev1EnDis"] = "Enabled"
        self.selected = px.select(self.ports, {"slot": "6"}, {})
        self.delta = px.binding(self.attrs, self.entries, self.ports, self.selected)
        self.active = {**self.attrs, **self.delta}
        self.state = (["Boot0002"], ["Boot0002"], self.attrs, {}, self.entries, self.ports)
        self.device = SimpleNamespace(name="test", redfish=Mock(),
                                      options=SimpleNamespace(netboot_dry_run=False, netboot_count=1, netboot_filters={'slot': '6'}))

    def test_select(self):
        self.assertEqual(self.selected, px.select(self.ports, {"uefi_path": "Root/6"}, {}))
        for filters in ({"slot": "6", "port": "2"}, {"mac": "020000000062"}):
            self.assertEqual(px.select(self.ports, filters, {}), ["NIC.Slot.6-2-1"])
        with self.assertRaises(px.CapUnsupported):
            px.select(self.ports, {"uefi_path": "Root/60"}, {})

    def test_binding(self):
        self.assertEqual(len(self.delta), 15)
        for kind in ("Pxe", "Http"):
            for i, key in enumerate(self.selected + list(self.ports)[:2], 1):
                self.assertEqual(self.active[f"{kind}Dev{i}Interface"], key)
                self.assertEqual(self.active[f"{kind}Dev{i}EnDis"], "Enabled")
        self.assertEqual(px.binding(self.active, self.entries, self.ports, list(self.ports)[:2]), {})
        with self.assertRaises(px.CapUnsupported):
            px.binding(self.attrs, self.entries[:-1], self.ports, self.selected)

    def test_job(self):
        with patch.object(px, "state", return_value=(*self.state[:3], self.delta, *self.state[4:])):
            self.assertEqual(px.for_job(self.device)[2], self.delta)
            self.delta["Other"] = "Enabled"
            with self.assertRaises(px.CapUnsupported):
                px.for_job(self.device)

    def test_preflight(self):
        with patch.object(px, "state", return_value=self.state), patch.object(px.jobs, "idle"), \
                patch.object(px.common, "patch", return_value=(200, {})) as write:
            px.plan(self.device, {"slot": "6"}, {}, True)
            plan = px.plan(self.device, {"slot": "6"}, {}, False)
            write.assert_not_called()
            with patch.object(px.netboot, "collect", return_value=None) as collect:
                with self.assertRaises(px.TransportError):
                    px.netboot.apply(self.device, plan)
                write.assert_not_called()
                collect.return_value = plan
                with patch.object(px.jobs, "read", return_value={"Attributes": self.delta}):
                    px.netboot.apply(self.device, plan)
                write.assert_called_once_with(self.device, px.SETTINGS, {"Attributes": self.delta}, etag_source=None)

    def test_order(self):
        items = []
        for kind in ("PXE", "HTTP"):
            for i in (1, 2):
                key = f"Boot{len(items):04d}"
                name = f"{kind} Device {i}: 02:00:00:00:00:6{i} - IPv4"
                items.append((key, dict(Id=key, DisplayName=name)))
        keys = [k for k, _ in items]
        order = ["disk", *reversed(keys), "usb"]
        self.assertEqual(px.prioritize(items, order, self.active, self.ports, self.selected),
                         keys + ["disk", "usb"])
        with self.assertRaises(px.CapUnsupported):
            px.prioritize(items[:-1], order, self.active, self.ports, self.selected)

    def test_guidance(self):
        filters = {"uefi_path": "PciRoot(0x13)/Pci(0x9,0x0)"}
        lines = px.next_steps(self.device, filters)
        self.assertIn("./nodebios test pending", lines[2])
        self.assertIn("apply --dry-run", lines[3])
        self.assertTrue(lines[4].endswith("./nodebios test apply"))
        self.assertIn("Scheduled", lines[6])
        self.assertIn("./nodepower test cycle", lines[7])
        self.assertIn("--uefi-path 'PciRoot(0x13)/Pci(0x9,0x0)' --dry-run", lines[-2])
        order = px.next_steps(self.device, filters, ["Boot0003", "Boot0002"])
        self.assertIn("apply --boot-order Boot0003,Boot0002", order[4])

    def test_boot_order_contract(self):
        target = px.jobs.SETTINGS
        after = {"BootOrder": ["Boot0002", "Boot0001"]}
        plan = px.Preference(target, px.jobs.SYSTEM, {"BootOrder": ["Boot0001", "Boot0002"]},
                             after, {}, set())
        rf = self.device.redfish
        rf.url.return_value = target
        rf._etags = {}
        with patch.object(px.netboot, "collect", return_value=plan), \
                patch.object(px.common, "patch", return_value=(202, {})) as write, \
                patch.object(px.jobs, "read", side_effect=[{"Boot": plan.before}, {"Boot": after}]), \
                patch("time.sleep"):
            with self.assertRaises(px.TransportError):
                px.netboot.apply(self.device, plan)
            write.assert_not_called()
            rf._etags[target] = "etag"
            lines = px.netboot.apply(self.device, plan)
            write.assert_called_once_with(self.device, target, {
                "Boot": after, "@Redfish.SettingsApplyTime": {"ApplyTime": "Deferred"}}, etag_source=target)
            self.assertIn("--boot-order Boot0002,Boot0001", " ".join(lines))
