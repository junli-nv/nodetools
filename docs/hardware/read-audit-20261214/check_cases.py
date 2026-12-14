import json
from pathlib import Path
from nodetools_runtime import redfish_snapshot as rf
root=Path(__file__).resolve().parent
paths=json.loads((root/"paths.json").read_text())
def load_sample(key):
    snap=rf.load(root.parent/paths[key])
    if "supplement" in snap:
        snap["resources"]={p:snap["resources"][p] for p in snap["supplement"]["captured_at"]}
    return snap

def load(label):
 return load_sample(label)["resources"]
for label in ("shelf-a","shelf-b"):
 rec=load(label)
 base="/redfish/v1/Chassis/PowerShelf_0/PowerSubsystem/PowerSupplies/5"
 s=rec[base]["body"]["Status"]
 m=rec[base+"/Metrics"]["body"]
 assert s["Health"]=="Critical" and s["State"]=="Disabled" and m["OutputPowerWatts"]["Reading"]==0
 assert m["InputVoltage"]["Reading"]>0
 print(label,s,m["OutputPowerWatts"]["Reading"])
for name,total,absent in [("ssd-absent",4,4),("individual-temp",27,4)]:
 sensors=[r["body"] for p,r in load(name).items() if "/Sensors/" in p]
 assert len(sensors)==total
 assert sum(s["Status"]["State"]=="Absent" and s["Reading"] is None for s in sensors)==absent
 assert sum(isinstance(s["Reading"],(float,int)) for s in sensors)==total-absent
 print(name,total,absent)
r=load("switch-temp")
assert r["/redfish/v1/Chassis/MGX_BMC_0/Sensors?$expand=."]["status"]==404
assert sum(x["status"]==200 for x in r.values())==2
assert len(load("pwr")["/redfish/v1/UpdateService/FirmwareInventory?$expand=."]["body"]["Members"])==4
assert load("cp")["/redfish/v1/Systems/system"]["body"]["PowerState"]=="On"
print("switch, firmware and host power evidence OK")
