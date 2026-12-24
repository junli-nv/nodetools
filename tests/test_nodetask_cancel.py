from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from nodetools_runtime.commands import management_cli as cli
from nodetools_runtime.errors import CapUnsupported, TransportError
from nodetools_runtime.oem.vendors.dell.hgx import activation as a

ID = "JID_123456"
PATH = a.JOBS + "/" + ID


@pytest.fixture
def job():
    row = {"@odata.id": PATH, "Id": ID, "Name": a.CONFIG, "JobState": "Starting",
           "PercentComplete": 0, "JobStatus": "OK", "Oem": {"Dell": {"OemJobState": "Scheduled"}}}
    data = {a.SYSTEM: {"@odata.id": a.SYSTEM, "Manufacturer": "Dell Inc.", "Model": "PowerEdge XE9780"},
            PATH: row, a.JOBS + "?$expand=*($levels=1)": {
                "@odata.id": a.JOBS, "Members": [], "Members@odata.count": 0}}
    rf = Mock()
    rf.get.side_effect = data.get
    rf.delete.return_value = (200, {})
    return SimpleNamespace(name="dell01", vars={}, redfish=rf), row, data


def test_cancel_one_and_preview(job):
    d, row, data = job
    assert "would cancel" in a.cancel_task(d, ID, True)[0]
    d.redfish.delete.assert_not_called()
    assert "verified" in a.cancel_task(d, ID, False)[0]
    d.redfish.delete.assert_called_once_with(PATH)


@pytest.mark.parametrize("changes", [{"JobState": "Running"}, {"JobState": "Completed"},
                                    {"JobState": "Exception"}, {"PercentComplete": 20},
                                    {"Id": "JID_5"}, {"JobState": "Unknown"}, {"Oem": {}}])
def test_reject_unsafe_job(job, changes):
    d, row, data = job
    row.update(changes)
    with pytest.raises(CapUnsupported):
        a.cancel_task(d, ID, False)
    d.redfish.delete.assert_not_called()


@pytest.mark.parametrize("value", ["1", "JID_1/../2", "JID_CLEARALL", "", "JID_1?x"])
def test_invalid_id(job, value):
    d, _, _ = job
    with pytest.raises(CapUnsupported):
        a.cancel_task(d, value, False)
    d.redfish.get.assert_not_called()
    d.redfish.delete.assert_not_called()


def test_cancel_rejected_or_still_present(job):
    d, row, data = job
    d.redfish.delete.return_value = 400, {"error": {"@Message.ExtendedInfo": [{"MessageId": "IDRAC.2.19.JCP015"}]}}
    with pytest.raises(CapUnsupported, match="JCP015"):
        a.cancel_task(d, ID, False)
    d.redfish.delete.assert_called_once_with(PATH)
    d.redfish.delete.reset_mock()
    d.redfish.delete.return_value = 202, {}
    data[a.JOBS + "?$expand=*($levels=1)"].update({"Members": [row], "Members@odata.count": 1})
    with pytest.raises(TransportError, match="unconfirmed"):
        a.cancel_task(d, ID, False)
    d.redfish.delete.assert_called_once_with(PATH)


@pytest.mark.parametrize("args,write", [([], False), ([ID], False), (["--task", ID], False),
                                       ([ID, "cancel", "--dry-run"], False), ([ID, "cancel"], True)])
def test_cli_dispatch(monkeypatch, args, write):
    selected = Mock(return_value=0)
    monkeypatch.setattr(cli.firmware_cli, "run_selected", selected)
    assert cli.main(["dell01", *args], "nodetask") == 0
    assert selected.call_args.kwargs["write"] is write


@pytest.mark.parametrize("flags", [
    ["--force"], ["--clear-all"], ["--clear-all", "--force", "--dry-run"],
    [ID, "--clear-all", "--force"], ["--task", ID, "--clear-all", "--force"],
    [ID, "cancel", "--force"], ["--clear-all", "--for"],
])
def test_invalid_clear(monkeypatch, flags):
    selected = Mock()
    monkeypatch.setattr(cli.firmware_cli, "run_selected", selected)
    with pytest.raises(SystemExit):
        cli.main(["dell01", *flags], "nodetask")
    selected.assert_not_called()


@pytest.mark.parametrize("preview", [True, False])
def test_clear_selection(monkeypatch, preview):
    selected = Mock(return_value=0)
    monkeypatch.setattr(cli.firmware_cli, "run_selected", selected)
    cli.main(["dell01", "--clear-all", "--dry-run" if preview else "--force"], "nodetask")
    assert selected.call_args.kwargs == {"single": True, "write": not preview}


def test_clear_queue(job):
    d, row, data = job
    adapter = Mock()
    assert "Empty" in a.clear_task_queue(adapter, d, False)[0]
    q = data[a.JOBS + "?$expand=*($levels=1)"]
    row.update(JobState="Running", PercentComplete=20, Oem={})
    q["Members"] = [row]
    with pytest.raises(TransportError):
        a.clear_task_queue(adapter, d, False)
    q["Members@odata.count"] = 1
    assert ID in a.clear_task_queue(adapter, d, True)[1]
    adapter._racadm.assert_not_called()
    adapter._racadm.return_value = "RAC1032: JID_CLEARALL_FORCE job(s) was cancelled by the user."
    assert "120" in a.clear_task_queue(adapter, d, False)[0]
    adapter._racadm.assert_called_once_with(d, "jobqueue", "delete", "-i", "JID_CLEARALL_FORCE")
    d.redfish.delete.assert_not_called()
    for result in ["unconfirmed", TransportError("timeout"), TransportError("racadm not found")]:
        adapter._racadm.reset_mock()
        adapter._racadm.side_effect = [result]
        with pytest.raises(TransportError):
            a.clear_task_queue(adapter, d, False)
        assert adapter._racadm.call_count == 1


def test_other_adapters_reject_without_io(job):
    from nodetools_runtime import oem
    d, _, _ = job
    for cls in (oem.DgxB200, oem.HpeDl380Gen11, oem.LenovoNvl, oem.SmcB300, oem.DellNvl, oem.Dell):
        adapter = object.__new__(cls)
        with pytest.raises(CapUnsupported):
            adapter.clear_task_queue(d, False)
        with pytest.raises(CapUnsupported):
            adapter.cancel_task(d, ID, False)
    assert not d.redfish.mock_calls
