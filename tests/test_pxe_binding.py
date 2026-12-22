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

    def test_pending_diagnostics_block_writes(self):
        delta = px.enable_changes(self.attrs, self.entries)
        pending = dict(delta, HttpDev2EnDis="Disabled", AdminPassword="private-test-value")
        state = (*self.state[:3], pending, *self.state[4:])
        with patch.object(px, "state", return_value=state), patch.object(px.jobs, "create_job") as create:
            for call in (lambda: px.initialize(self.device),
                         lambda: px.plan(self.device, {"slot": "6"}, {}, False)):
                for _ in range(2):
                    with self.assertRaises(px.CapUnsupported) as error:
                        call()
                    text = str(error.exception)
                    self.assertIn("HttpDev2EnDis current=Disabled pending=Disabled target=Enabled", text)
                    self.assertIn("./nodebios test pending", text)
                    self.assertNotIn("private-test-value", text)
                    self.assertNotIn("HttpDev3EnDis", text)
            create.assert_not_called()
            self.device.redfish.patch.assert_not_called()

    def test_enabled_switch_with_pending_disable(self):
        state = (*self.state[:2], self.active, {"HttpDev2EnDis": "Disabled"}, self.entries, self.ports)
        with patch.object(px, "state", return_value=state), patch.object(px.jobs, "create_job") as create:
            with self.assertRaises(px.CapUnsupported) as error:
                px.initialize(self.device)
            self.assertIn("HttpDev2EnDis current=Enabled pending=Disabled target=Enabled", str(error.exception))
            create.assert_not_called()
            self.device.redfish.patch.assert_not_called()

    def test_non_deferred_diagnostics(self):
        with patch.object(px.jobs, "check_host"), patch.object(px.jobs, "orders", return_value=([], [])):
            for timing in ("OnReset", None):
                settings = {"@Redfish.SettingsApplyTime": {"ApplyTime": timing}} if timing else {}
                with patch.object(px.jobs, "read", side_effect=[{}, settings]):
                    with self.assertRaises(px.CapUnsupported) as error:
                        px.initialize(self.device)
                self.assertIn("ApplyTime=" + (timing or "<missing>"), str(error.exception))
                self.assertIn("./nodebios test jobs", str(error.exception))
            self.device.redfish.patch.assert_not_called()

    def test_init_and_repeat(self):
        delta = px.enable_changes(self.attrs, self.entries)
        self.assertEqual(set(delta), set(px.SWITCHES) - {"PxeDev1EnDis"})
        pending = (*self.state[:3], delta, *self.state[4:])
        reordered = (*self.state[:4], self.entries[::-1], None)
        with patch.object(px, "state", side_effect=[self.state, reordered, pending, pending, pending]), \
                patch.object(px, "scheduled", side_effect=[None, None, "JID_1", "JID_1"]), \
                patch.object(px.jobs, "idle"), patch.object(px.jobs, "create_job", return_value="JID_1") as create, \
                patch.object(px.common, "patch", return_value=(200, {})) as write:
            px.initialize(self.device)
            self.assertIn("already Scheduled", px.initialize(self.device)[0])
            create.assert_called_once_with(self.device)
            write.assert_called_once_with(self.device, px.SETTINGS, {"Attributes": delta})
            for call in px.state.call_args_list:
                self.assertEqual(call.kwargs, {"with_ports": False})

    def test_enable_only_refuses_readonly(self):
        next(r for r in self.entries if r["AttributeName"] == "HttpDev4EnDis")["ReadOnly"] = True
        with self.assertRaises(px.CapUnsupported):
            px.enable_changes(self.attrs, self.entries)

    def test_init_noop_and_conflicts(self):
        current = (*self.state[:2], self.active, {}, self.entries, self.ports)
        conflict = (*self.state[:3], {"Other": "Enabled"}, self.entries, self.ports)
        with patch.object(px, "state", side_effect=[current, conflict]), \
                patch.object(px.jobs, "create_job") as create:
            self.assertIn("No changes", px.initialize(self.device)[0])
            with self.assertRaises(px.CapUnsupported):
                px.initialize(self.device)
            create.assert_not_called()
            self.device.redfish.patch.assert_not_called()

    def test_host_without_version_pin(self):
        self.device.vars = {}
        host = dict(Model="PowerEdge XE9780", Manufacturer="Dell Inc.", BiosVersion="99.7")
        with patch.object(px.jobs, "read", return_value=host):
            self.assertEqual(px.jobs.check_host(self.device), host)
            host["Model"] = "Other"
            with self.assertRaises(px.CapUnsupported):
                px.jobs.check_host(self.device)

    def test_slot_with_missing_mac(self):
        missing, valid = self.selected
        self.ports[missing] = (None, "")
        selected = px.select(self.ports, {"slot": "6"}, {})
        self.assertEqual(selected, [valid])
        with self.assertRaises(px.CapUnsupported):
            px.select(self.ports, {"slot": "6", "port": "1"}, {})
        self.attrs.update({k: "Enabled" for k in px.SWITCHES})
        delta = px.binding(self.attrs, self.entries, self.ports, selected)
        self.assertEqual(delta, {"PxeDev1Interface": valid, "HttpDev1Interface": valid})
        active = {**self.attrs, **delta}
        self.assertEqual(px.binding(active, self.entries, self.ports, selected), {})
        pending = (*self.state[:3], delta, self.entries, self.ports)
        with patch.object(px, "state", return_value=pending):
            self.assertEqual(px.for_job(self.device)[2], delta)
            delta["HttpDev2Interface"] = missing
            with self.assertRaises(px.CapUnsupported):
                px.for_job(self.device)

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
        with patch.object(px, "state", return_value=self.state), patch.object(px.jobs, "queue", return_value=[]), \
                patch.object(px.common, "patch", return_value=(200, {})) as write:
            px.plan(self.device, {"slot": "6"}, {}, True)
            plan = px.plan(self.device, {"slot": "6"}, {}, False)
            write.assert_not_called()
            with patch.object(px.netboot, "collect", return_value=None) as collect:
                with self.assertRaises(px.TransportError):
                    px.netboot.apply(self.device, plan)
                write.assert_not_called()
                self.device.options.netboot_plans = {"test": plan}
                collect.return_value = plan
                with patch.object(px.jobs, "read", return_value={"Attributes": self.delta}), \
                        patch.object(px, "for_job", return_value=(*self.state[:2], self.delta)), \
                        patch.object(px.jobs, "create_job", return_value="JID_1 Scheduled") as create:
                    px.netboot.apply(self.device, plan)
                create.assert_called_once_with(self.device)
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
        lines = px.next_steps(self.device, filters, "JID_1 Scheduled")
        self.assertIn("./nodepower test cycle --backend redfish", lines[1])
        self.assertIn("--uefi-path 'PciRoot(0x13)/Pci(0x9,0x0)' --dry-run", lines[2])
        self.assertNotIn("nodebios test apply", " ".join(lines))

    def test_repeated_prefer(self):
        pending = (*self.state[:3], self.delta, *self.state[4:])
        job = dict(Id="JID_15", Name=px.jobs.CONFIG, JobState="Starting", JobStatus="OK",
                   Oem={"Dell": {"OemJobState": "Scheduled"}})
        queue = []
        with patch.object(px, "state", return_value=pending), \
                patch.object(px.jobs, "queue", return_value=queue), \
                patch.object(px.jobs, "read", return_value=job), \
                patch.object(px.jobs, "create_job", return_value="JID_15 Scheduled") as create, \
                patch.object(px.common, "patch") as write:
            def request(preview=False):
                return px.plan(self.device, {"slot": "6"}, {}, preview)
            request(True)
            create.assert_not_called()
            for n in range(3):
                plan = request()
                self.device.options.netboot_plans = {"test": plan}
                with patch.object(px.netboot, "collect", side_effect=lambda *args: request()):
                    lines = px.netboot.apply(self.device, plan)
                self.assertIn("JID_15", " ".join(lines))
                if not n:
                    queue.append(job)
            create.assert_called_once_with(self.device)
            with self.assertRaises(px.CapUnsupported):
                px.plan(self.device, {"slot": "1"}, {}, False)
            job["Oem"]["Dell"]["OemJobState"] = "Running"
            with self.assertRaises(px.CapUnsupported):
                request()
            queue.append(dict(job, Id="JID_16"))
            with self.assertRaises(px.CapUnsupported):
                request()
            write.assert_not_called()
            self.device.redfish.post.assert_not_called()

    def test_already_active(self):
        current = (["Boot0002"], ["Boot0002"], self.active, {}, self.entries, self.ports)
        with patch.object(px, "state", return_value=current), patch.object(px.jobs, "check_host"), \
                patch.object(px.netboot, "boot_items"), patch.object(px, "prioritize", return_value=current[0]), \
                patch.object(px.jobs, "queue", return_value=[]), patch.object(px.jobs, "create_job") as create:
            plan = px.plan(self.device, {"slot":"6"}, {}, False)
            with patch.object(px.netboot, "collect", return_value=plan):
                self.assertIn("No changes required", " ".join(px.netboot.apply(self.device, plan)))
            create.assert_not_called()
            self.device.redfish.patch.assert_not_called()

    def test_boot_order_contract(self):
        target = px.jobs.SETTINGS
        after = {"BootOrder": ["Boot0002", "Boot0001"]}
        plan = px.Preference(target, px.jobs.SYSTEM, {"BootOrder": ["Boot0001", "Boot0002"]},
                             after, {}, set())
        plan.current, plan.needs_job, plan.existing = plan.before["BootOrder"], True, None
        self.device.options.netboot_plans = {"test": plan}
        rf = self.device.redfish
        rf.url.return_value = target
        rf._etags = {}
        with patch.object(px.netboot, "collect", return_value=plan), \
                patch.object(px.common, "patch", return_value=(202, {})) as write, \
                patch.object(px.jobs, "read", side_effect=[{"Boot": plan.before}, {"Boot": after}]), \
                patch.object(px, "for_job", return_value=(plan.current, after["BootOrder"], {})), \
                patch.object(px.jobs, "queue", return_value=[]), \
                patch.object(px.jobs, "create_job", return_value="JID_2 Scheduled") as create, \
                patch("time.sleep"):
            with self.assertRaises(px.TransportError):
                px.netboot.apply(self.device, plan)
            write.assert_not_called()
            rf._etags[target] = "etag"
            lines = px.netboot.apply(self.device, plan)
            write.assert_called_once_with(self.device, target, {
                "Boot": after, "@Redfish.SettingsApplyTime": {"ApplyTime": "Deferred"}}, etag_source=target)
            create.assert_called_once_with(self.device)
            self.assertIn("JID_2 Scheduled", " ".join(lines))


def test_batch_pxe_plans():
    from unittest.mock import patch
    import pytest
    sample = TestPreference()
    sample.setUp()
    opts = SimpleNamespace(netboot_count=2, netboot_dry_run=False, netboot_filters={"slot": "6"})
    nodes = [SimpleNamespace(options=opts, name=f"x{i}", address=f"192.0.2.{i}", redfish=Mock())
             for i in (1, 2)]
    def collect(d, *args):
        return px.plan(d, opts.netboot_filters, {}, False)
    with patch.object(px, "state", return_value=sample.state), \
            patch.object(px.jobs, "queue", return_value=[]), \
            patch.object(px.netboot, "collect", side_effect=collect), \
            patch.object(px.common, "patch", return_value=(200, {})) as write, \
            patch.object(px.jobs, "read", return_value={"Attributes": sample.delta}), \
            patch.object(px, "for_job", return_value=(*sample.state[:2], sample.delta)), \
            patch.object(px.jobs, "create_job", side_effect=["JID_1", "JID_2"]) as create:
        opts.netboot_plans = plans = {d.name: collect(d) for d in nodes}
        with pytest.raises(px.CapUnsupported, match="identity"):
            px.netboot.apply(nodes[0], plans["x2"])
        plans["x2"].bmc_address = nodes[0].address
        with pytest.raises(px.CapUnsupported, match="duplicate"):
            px.netboot.apply(nodes[0], plans["x1"])
        write.assert_not_called()
        plans["x2"].bmc_address = nodes[1].address
        for i, d in enumerate(nodes, 1):
            assert f"JID_{i}" in " ".join(px.netboot.apply(d, plans[d.name]))
        assert [c.args[0].name for c in write.call_args_list] == ["x1", "x2"]
        assert create.call_count == 2


def test_xe_batch_cli(tmp_path, monkeypatch, capsys):
    from threading import Barrier
    from inventory_fixtures import DEFAULTS
    from nodetools_runtime import cli
    from nodetools_runtime.core import runtime

    inv = tmp_path / "hosts.ini"
    inv.write_text(DEFAULTS + "[compute]\nx1 host=192.0.2.1\nx2 host=192.0.2.2\n")
    sample = TestPreference()
    sample.setUp()
    barrier = Barrier(2)
    submitted = []

    def build(host, options, **kwargs):
        barrier.wait(timeout=5)
        return SimpleNamespace(name=host.name, address=host.address, options=options, vars=host.vars,
                               redfish=Mock(read_error=None), close=Mock())

    def collect(device, action, options):
        return px.plan(device, options.netboot_filters, {}, options.netboot_dry_run)

    def create(device):
        submitted.append(device.name)
        return "JID_" + device.name[-1] + " Scheduled"

    monkeypatch.setattr(runtime, "build_device", build)
    monkeypatch.setattr(runtime.oem, "for_device", lambda *a, **k: SimpleNamespace())
    monkeypatch.setattr(px, "state", lambda device: sample.state)
    monkeypatch.setattr(px.jobs, "queue", lambda device: [])
    monkeypatch.setattr(px.jobs, "read", lambda *a: {"Attributes": sample.delta})
    monkeypatch.setattr(px, "for_job", lambda d: (*sample.state[:2], sample.delta))
    monkeypatch.setattr(px.jobs, "create_job", create)
    monkeypatch.setattr(runtime.subjects, "handler_for", lambda subject: collect)
    monkeypatch.setattr(px.netboot, "collect", collect)
    monkeypatch.setattr(px.common, "patch", Mock(return_value=(200, {})))
    args = ["nodenetboot", "-i", str(inv), "x1,x2", "prefer", "--slot", "6", "--jobs", "2"]
    assert cli.main(args + ["--dry-run"]) == 0
    px.common.patch.assert_not_called()
    assert not submitted
    assert cli.main(args) == 0
    assert sorted(submitted) == ["x1", "x2"]
    assert px.common.patch.call_count == 2
    output = capsys.readouterr().out
    assert "JID_1" in output and "JID_2" in output
