import pytest
from nodetools_runtime.audit import read_audit
from nodetools_runtime.core.inventory import Host
from nodetools_runtime.transport.redfish import Redfish

@pytest.mark.parametrize("status,count,members,expected",[
    (200,0,[],"read_ok"),(200,1,[],"failed"),(500,0,[],"failed"),(200,None,[],"failed")])
def test_only_confirmed_empty_eventlog_counts_as_success(monkeypatch,status,count,members,expected):
    host=Host("node","192.0.2.10",{"platform":"hgx","oem":"smc","generation":"b300"},["compute"])
    case=next(c for c in read_audit.cases_for("compute") if c["id"]=="nodeeventlog")
    monkeypatch.setattr(Redfish,"get_raw",lambda *a,**k:(status,{"Members":members,"Members@odata.count":count}))
    def invoke(*a,**k):
        rf=Redfish("192.0.2.10",None,None)
        try:rf.get_raw("/redfish/v1/Systems/1/LogServices/Log1/Entries?$top=256")
        finally:rf.close()
        return {"lines":[],"error":None}
    monkeypatch.setattr(read_audit,"_invoke",invoke)
    result=read_audit.run_case(host,case)
    assert result["state"]==expected
    assert result["empty_log"]==(expected=="read_ok")
