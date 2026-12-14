from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json,sys
from nodetools_runtime import read_audit as audit,runtime,redfish_snapshot as rf
from nodetools_runtime.inventory import Host
from nodetools_runtime.caps import tray_monitor
from nodetools_runtime import oem,cli
root=Path(__file__).resolve().parent
paths=json.loads((root/"paths.json").read_text())
def load_sample(key):
    snap=rf.load(root.parent/paths[key])
    if "supplement" in snap:
        snap["resources"]={p:snap["resources"][p] for p in snap["supplement"]["captured_at"]}
    return snap

cases=json.loads((root/"cases.json").read_text())
nv=json.loads((root/"nvos.json").read_text())
build=runtime.build_device
def block(*a,**kw):
 raise RuntimeError("online access disabled")
def device(h,opts,*args,**kw):
 return build(h,opts,apply_deadline=False,load_profile=False,redfish_factory=lambda *a,**kw:transport,ipmi_factory=lambda *a,**kw:None)
def ssh(h,opts,cmd,deadline):
 r=nv[label]
 assert r["path"]==("nvos:lm5066i-vin-iin-pin" if cmd==runtime.nvos._HSC else "nvos:"+cmd)
 return SimpleNamespace(stdout=r["stdout"],stderr="",returncode=r["status"])
errors=[]
with patch("socket.socket.connect",block),patch("subprocess.Popen",block),patch.object(runtime,"build_device",device),patch.object(runtime.nvos,"_ssh",ssh):
 for k,tests in cases.items():
  snap=load_sample(k)
  role=snap["device"]["role"]
  selectors={c["id"]:c for c in audit.cases_for(role)}
  for label,spec in tests.items():
   h=Host("snapshot",address="snapshot",variables=dict(snap["device"]),groups=[role])
   if label.endswith("_bmc") and label.startswith("nvswtemp"): h.vars["nvswitch_sensor_backend"]="bmc"
   transport=rf.Replay(snap)
   r=audit.run_case(h,selectors[spec["case"]])
   if r["error"] or r["rows"]!=spec["rows"] or transport.missing or transport.failed:
    errors.append((k,label,r["rows"],spec["rows"],r["error"],sorted(transport.missing)[:4]))
  print(k,len(tests),"cases")
  if k=="cp":
   transport=rf.Replay(snap)
   opts=cli.Options(audit.parse_args(["nodemon","snapshot"]))
   d=device(h,opts)
   d.odm=oem.for_device(d,"monitor",configured_read=True)
   rows=tray_monitor.collect_summary(d)
   print("monitor",[(v["kind"],v["value"]) for v in rows])
   assert {r["kind"] for r in rows if r.get("value") is not None}=={f[0] for f in tray_monitor.FIELDS}
   assert not transport.missing and len(transport.requests)==4
   d.close()
print("failures",errors)
sys.exit(bool(errors))
