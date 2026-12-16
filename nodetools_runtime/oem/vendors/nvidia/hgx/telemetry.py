"""DGX full metric-report reads from func-dgx.sh."""
from nodetools_runtime.errors import TransportError
from nodetools_runtime.oem.base import _jq_r
from nodetools_runtime.subjects import common, firmware

ROOT="/redfish/v1/TelemetryService/MetricReports"


def read(adapter,device):
    page=ROOT
    pages=set()
    members=set()
    lines=[]
    expected=None
    while page:
        if page in pages or (page!=ROOT and not page.startswith(ROOT+"?")):
            raise TransportError("invalid DGX telemetry page")
        pages.add(page)
        data=common.resource(device,page,required=True)
        rows=data.get("Members")
        if not isinstance(rows,list):
            raise TransportError("missing DGX metric-report collection")
        if expected is None and isinstance(data.get("Members@odata.count"),int):
            expected=data["Members@odata.count"]
        for member in rows:
            path=firmware.link(member)
            if not path or not path.startswith(ROOT+"/") or path in members:
                raise TransportError("invalid or duplicate DGX metric-report member")
            members.add(path)
            if path.rsplit("/",1)[-1]=="NvidiaNMMetrics_0":
                continue
            report=member if isinstance(member,dict) and "MetricValues" in member else common.resource(device,path,required=True)
            metrics=report.get("MetricValues")
            if not isinstance(metrics,list):
                raise TransportError("missing MetricValues at "+path)
            for metric in metrics:
                if not isinstance(metric,dict):
                    raise TransportError("invalid DGX metric row")
                lines.append(adapter._label(device,"{} {} {} {}".format(
                    path.rsplit("/",1)[-1],metric.get("Timestamp") or "NA",
                    metric.get("MetricProperty") or "NA",_jq_r(metric.get("MetricValue")))))
        page=data.get("Members@odata.nextLink")
        if page is not None and not isinstance(page,str):
            raise TransportError("invalid DGX telemetry next page")
    if expected is not None and len(members)!=expected:
        raise TransportError("incomplete DGX metric-report collection")
    return lines or [adapter._label(device,"No telemetry metrics reported")]
