"""Passively log CD2 USB status reports to a new JSONL file."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

import hid

def capture(path, seconds):
    matches = [d for d in hid.enumerate(0x37d7, 0x6001) if d['usage_page']==0xffa0]
    if len(matches)!=1:
        raise SystemExit(f"Expected one CD2 status interface, found {len(matches)}")
    device=hid.device()
    fields=('initial_tx','retry_tx','valid_frames','expired','bad_checksums','rx_bytes')
    with path.open('x',encoding='utf-8') as output:
        device.open_path(matches[0]['path'])
        try:
            start=time.monotonic()
            while time.monotonic()-start < seconds:
                raw=bytes(device.read(64,1000))
                if len(raw)<11 or raw[:4]!=bytes.fromhex('5aa5ef08'):
                    continue
                row={'utc':datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                     'elapsed_s':round(time.monotonic()-start,3),'raw':raw.hex(),
                     'checksum_ok':sum(raw[2:10])%256==raw[10]}
                if row['checksum_ok']:
                    row['link']=raw[7]
                    if len(raw)>=27 and raw[16:20]==b'CD2\x01':
                        row.update(zip(fields,raw[20:26]))
                        row['display_mode']=raw[26]
                print(json.dumps(row),file=output,flush=True)
        finally:
            device.close()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('new_log_file',type=Path)
    p.add_argument('--seconds',type=int,default=180)
    args=p.parse_args()
    if args.seconds<1: p.error('seconds must be positive')
    capture(args.new_log_file,args.seconds)
