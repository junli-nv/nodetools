"""Compal HGX full Web SEL export and completeness checks."""
import datetime
import time
from .webclient import WebClient
from nodetools_runtime.errors import TransportError

def fetch(c):
    latest=0;baseline=set()
    for _ in range(100):
        batch=c.request("/api/logs/event?LASTEVENTID="+str(latest))
        rows=[r for r in batch if "id" in r]
        if not rows:break
        baseline.update(int(r["id"]) for r in rows)
        top=max(int(r["id"]) for r in rows)
        if top<=latest:raise RuntimeError("Latest-ID scan did not advance")
        latest=top
        if len(rows)<500:break
    else:raise RuntimeError("Latest-ID scan limit reached")
    result={};cursor=latest;expected=None
    for _ in range(100):
        data=c.request("/api/logs/eventlog?EVENTID="+str(cursor))
        rows=[r for r in data if "id" in r]
        counts=[int(r["event_log_count"]) for r in data if "event_log_count" in r]
        if expected is None and counts:expected=counts[0]
        if not rows:break
        before=len(result)
        result.update({int(r["id"]):r for r in rows})
        if len(result)==before:raise RuntimeError("Pagination did not advance")
        cursor=min(int(r["id"]) for r in rows)-1
        if cursor<=0 or baseline.issubset(result):break
    else:raise RuntimeError("Page limit reached")
    missing=baseline-set(result)
    if missing or (not baseline and expected!=0):
        raise RuntimeError("Incomplete snapshot: %s initial record IDs missing; logs may have been cleared"%len(missing))
    # Print in record order so the newest events appear at the bottom.
    return [result[k] for k in sorted(result)]

COLUMNS=["ID","Record Type","Timestamp","Generator ID/Manufacturer ID","Sensor Name","Sensor Type","Sensor Num","EventDir","Data","Description"]

def escape_cell(value):
    text=" ".join(str(value if value is not None else "").split())
    return text.replace(chr(92),chr(92)*2).replace("|",chr(92)+"|")

def hexfield(value,width,fallback=""):
    if value is None:return fallback
    return format(int(value),"0%dX"%width)+"h"

def webtime(r):
    if r.get("record_type")=="oem_record" and r.get("event_description")=="oem_non_timestamped":
        return "Pre-init Timestamp"
    d=datetime.datetime.fromtimestamp(int(r["timestamp"]),datetime.timezone.utc)
    suffix="th" if 10<=d.day%100<=20 else {1:"st",2:"nd",3:"rd"}.get(d.day%10,"th")
    months="January February March April May June July August September October November December".split()
    return "%s %s%s %s, %s:%02d:%02d %s"%(months[d.month-1],d.day,suffix,d.year,d.hour%12 or 12,d.minute,d.second,"am" if d.hour<12 else "pm")

def line(r,sensors=None):
    fields=[hexfield(r["id"],4),r.get("record_type_value",r.get("recordtype_id","")),"","","","","","","",""]
    fields[9]=(r.get("event_description") or "").replace("_"," ")
    oem=r.get("oem_id")
    manufacturer=r.get("manufacture_id")
    if oem:
        fields[8]=" ".join(str(oem)[i:i+2]+"h" for i in range(0,len(str(oem))-1,2))
        if manufacturer:
            fields[2]=webtime(r)
            fields[3]=str(int(str(manufacturer),0) if str(manufacturer).startswith("0x") else int(manufacturer))+"h"
    else:
        name=r.get("sensor_name","Unknown")
        sensor_type=r.get("sensor_type","")
        if r.get("record_type")=="oem_record":
            sensor_type="OEM_RECORD"
        elif r.get("event_reading_class")=="oem":
            sensor_type="OEM"
        elif sensors:
            sensor=sensors.get((str(r.get("sensor_number")),str(r.get("ipmb_lun"))))
            if sensor and sensor.get("name") is not None:name=sensor["name"]
        generator=(int(r.get("GenID2",0))<<8)|int(r.get("GenID1",0))
        fields[2:9]=[webtime(r),hexfield(generator,4),name,sensor_type,hexfield(r.get("sensor_number"),2),r.get("event_direction","")," ".join(hexfield(r.get("event_data"+str(i)),2,r.get("eventdata"+str(i)+"_id","")) for i in range(1,4))]
    return " | ".join(escape_cell(x) for x in fields)

def read(device):
    options=getattr(device,"options",None)
    timeout=getattr(options,"timeout",30) or 30
    budget=getattr(options,"node_timeout",None)
    started=getattr(device,"deadline_start",None) or time.monotonic()
    deadline=started+budget if budget else None
    client=None
    try:
        client=WebClient(device.address,device.cred("bmc_username"),device.cred("bmc_password"),
                         timeout=timeout,verbose=getattr(options,"debug",False),deadline=deadline)
        data=client.request("/api/sensors")
        if not isinstance(data,list):
            raise TransportError("Compal Web returned an invalid sensor collection")
        sensors={(str(row.get("sensor_number")),str(row.get("owner_lun"))):row
                 for row in reversed(data)}
        return [line(row,sensors) for row in fetch(client)]
    except (RuntimeError,ValueError,OSError) as exc:
        raise TransportError("Compal Web SEL: "+str(exc)) from None
    finally:
        if client is not None:client.close()
