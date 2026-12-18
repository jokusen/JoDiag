"""Explicit adapter-only WLAN/BLE probes and bounded WLAN CAN capture."""
import argparse
import asyncio
import json
from pathlib import Path
import re
from uuid import UUID
from .elm_probe import COMMANDS, MAX_REPLY, probe, parse_body, summarize
from .live import READS
from .live_run import capture
from .tcp_transport import TcpTransport, validate_endpoint

def tcp_probe(host,port):
    with TcpTransport(host,port) as t:return probe(t)

def ble_settings(address,tx,rx):
    if not isinstance(address,str) or not re.fullmatch(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}",address):
        raise ValueError("Explicit BLE MAC address required (Windows/Linux)")
    return address,str(UUID(tx)),str(UUID(rx))

async def ble_probe(address,tx,rx,*,response=True,client_factory=None):
    """Only adapter information; verified UART-style GATT IDs required."""
    address,tx,rx=ble_settings(address,tx,rx)
    if type(response) is not bool:raise ValueError("Invalid GATT write mode")
    if client_factory is None:
        from bleak import BleakClient
        client_factory=BleakClient
    buf=bytearray()
    event=asyncio.Event()
    error=[]
    active=False
    def on_data(_sender,data):
        if error:return
        if not active:
            error.append("Unsolicited BLE data")
        elif len(buf)+len(data)>MAX_REPLY:
            error.append("Oversized BLE reply")
        else:buf.extend(data)
        if error or b">" in buf:event.set()
    replies={}
    async with client_factory(address,timeout=10) as client:
        await asyncio.wait_for(client.start_notify(rx,on_data),5)
        try:
            for command in COMMANDS:
                if error:raise ValueError(error[0])
                buf.clear();event.clear();active=True
                await asyncio.wait_for(client.write_gatt_char(tx,(command+"\r").encode("ascii"),response=response),3)
                await asyncio.wait_for(event.wait(),3)
                active=False
                if error:raise ValueError(error[0])
                replies[command]=parse_body(bytes(buf),command)
        finally:
            active=False
            await asyncio.wait_for(client.stop_notify(rx),5)
    return summarize(replies)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    for name in ("tcp-probe","tcp-read"):
        a=sub.add_parser(name);a.add_argument("--host",required=True);a.add_argument("--port",type=int,required=True)
        a.add_argument("--confirm-adapter",action="store_true")
        if name=="tcp-read":
            a.add_argument("--log",required=True,type=Path)
            a.add_argument("--pid",choices=sorted(READS-{"0100"}),action="append",default=[])
            a.add_argument("--samples",type=int,choices=range(1,21),default=1)
            a.add_argument("--dtc",action="store_true")
            a.add_argument("--multiframe-dtc",action="store_true")
            a.add_argument("--confirm-stationary-read",action="store_true")
    b=sub.add_parser("ble-probe")
    for key in ("address","tx","rx"):b.add_argument("--"+key,required=True)
    b.add_argument("--confirm-adapter",action="store_true")
    b.add_argument("--without-response",action="store_true")
    a=p.parse_args()
    if not a.confirm_adapter:p.error("Confirm the exclusive, verified ELM adapter")
    if a.action=="ble-probe":
        print(json.dumps(asyncio.run(ble_probe(a.address,a.tx,a.rx,response=not a.without_response)),indent=2));return 0
    validate_endpoint(a.host,a.port)
    if a.action=="tcp-probe":print(json.dumps(tcp_probe(a.host,a.port),indent=2));return 0
    if not a.confirm_stationary_read:p.error("Explicit stationary vehicle and CAN protocol confirmation required")
    result=capture(a.host,a.port,a.log,a.pid,a.samples,confirmed=True,read_dtc=a.dtc,multiframe=a.multiframe_dtc,
                   factory=TcpTransport,notify=lambda row:print(json.dumps(row)))
    print("Capture ended: "+result)
    return 0 if result=="ok" else 1

if __name__=="__main__":raise SystemExit(main())
