"""Compare the stored key assignments on a wired AK820 with reference records."""
import csv
import os
from pathlib import Path
import select
import struct
import time
import ak820_lab as lab

def references():
    with Path(__file__).with_name('keys.csv').open(newline='') as f:
        return {int(row['slot']):(row['key'],bytes.fromhex(row['expected_hex']))
                for row in csv.DictReader(f)}

def requests():
    for offset in range(0,384,56):
        size = min(56,384-offset)
        body = struct.pack('<BBHB56x',7,size,offset,0)
        yield struct.pack('<BH',4,sum(body))+body

def read_map(exchange):
    data = bytearray()
    for packet in requests():
        reply = exchange(packet)
        if len(reply)!=64 or reply[:8]!=packet[:8]:
            raise ValueError('Unexpected reply at offset '+str(len(data)))
        data.extend(reply[8:8+packet[4]])
    return bytes(data)

def query(node):
    if lab.device(quiet=True) != node:
        raise ValueError('Device changed')
    fd = os.open(node,os.O_RDWR|os.O_NONBLOCK)
    def exchange(packet):
        if os.write(fd,packet)!=64:
            raise IOError('Short request')
        end = time.monotonic()+1
        while time.monotonic()<end:
            if not select.select([fd],[],[],max(0,end-time.monotonic()))[0]:
                break
            reply = os.read(fd,128)
            if not reply:
                raise IOError('Device disconnected')
            if reply[0]==4:
                return reply
        raise TimeoutError('No keymap reply. Close other RGB utilities.')
    try:
        return read_map(exchange)
    finally:
        os.close(fd)

def compare(data):
    if len(data)!=384:
        raise ValueError('Expected 384 bytes')
    return [(i,label,v.hex(),data[3*i:3*i+3].hex())
            for i,(label,v) in references().items() if data[3*i:3*i+3]!=v]

def report(data):
    differences = compare(data)
    print(f'Labeled keys matching: {82-len(differences)}/82')
    for i in (13,85,103):
        print(i,references().get(i,('unlabeled',))[0],data[3*i:3*i+3].hex(' '))
    print('Different labeled slots (slot, label, expected, observed):', differences[:8])
    if len(differences)>8:
        print('Further differences omitted. Check record format before interpreting.')

if __name__=='__main__':
    try:
        node=lab.device()
        data=query(node)
        if data!=query(node):
            raise ValueError('Two keymap reads disagreed.')
        report(data)
    except (OSError,ValueError) as err:
        raise SystemExit(str(err))
