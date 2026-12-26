"""AK820 wired RGB lab. Python 3.9+, Linux for live commands."""
import argparse
import os
from pathlib import Path
import select
import struct
import time

# Descriptor snapshots from 320f:505b, USB bcdDevice 0103. No key events.
USB = bytes.fromhex("12010002000000400f325b5003010102000109023b00020100a0c80904000001030101000921110100012259000705810340000109040100010301020009211101000122c20007058203400001")
HID0 = bytes.fromhex("05010906a101050719e029e71500250175019508810295017508810195057501050819012905910295017503910195057508150026ff00050719002aff00810005ff0903750895018102050c09001580257f95407508b102c0")
HID1 = bytes.fromhex("05010906a101850105071904297015002501750195788102c005010980a101850205011981298315002501950375018102950175058101c0050c0901a1018503150026ff1f19002aff1f751095018100c0061cff0992a101850419002aff00150026ff007508953f9100190029ff8100c005010902a10185050901a1000509190129051500250195057501810295017503810105010930093116008026ff7f75109502810609381581257f750895018106050c0a38021581257f750895018106c0c0")

def reports(data):
    """Decode short items used by this board, including padding."""
    fields = {}
    state = {8: 0}
    pos = 0
    while pos < len(data):
        tag = data[pos]
        count = (0, 1, 2, 4)[tag & 3]
        pos += 1
        if tag == 254 or pos + count > len(data):
            raise ValueError("unsupported or truncated HID item")
        value = int.from_bytes(data[pos:pos+count], 'little')
        pos += count
        group, code = (tag >> 2) & 3, tag >> 4
        if group == 1:
            if code in (10, 11):
                raise ValueError("global stack unsupported")
            state[code] = value
        elif group == 0 and code in (8, 9, 11):
            key = state[8], {8:'IN', 9:'OUT', 11:'FEATURE'}[code]
            fields[key] = fields.get(key, 0) + state[7] * state[9]
    return {k: (bits + 7)//8 + bool(k[0]) for k, bits in fields.items()}


def device(quiet=False):
    matches = []
    for p in Path('/sys/bus/hid/devices').glob('0003:320F:505B.*'):
        parent = p.resolve().parent
        if (parent/'bInterfaceNumber').read_text().strip() == '01':
            matches.append((p, parent.parent))
    if len(matches) != 1:
        raise ValueError("Connect exactly one wired 320f:505b.")
    p, root = matches[0]
    if (root/'descriptors').read_bytes() != USB or (p/'report_descriptor').read_bytes() != HID1:
        raise ValueError("USB or interface 1 descriptor differs. Stopping.")
    peers = list(root.glob('*:1.0/0003:320F:505B.*/report_descriptor'))
    if len(peers) != 1 or peers[0].read_bytes() != HID0:
        raise ValueError("Interface 0 mismatch.")
    nodes = list((p/'hidraw').glob('hidraw*'))
    if len(nodes) != 1:
        raise ValueError("Expected one vendor hidraw node.")
    node = Path('/dev')/nodes[0].name
    if not quiet:
        print('Matched all three descriptors. Device', node, 'visible:', node.exists())
    return node


def request():
    # Fixed READ_CONFIG only. No arbitrary opcode, address or payload.
    return struct.pack('<BHBBHB56x', 4, 5+29, 5, 29, 0, 0)


def decode(packet):
    if len(packet) != 64 or packet[:8] != request()[:8]:
        raise ValueError('Unexpected response header, status or size.')
    return packet[8:37]


def sample(node):
    if device(quiet=True) != node:
        raise ValueError('Device changed.')
    fd = os.open(node, os.O_RDWR | os.O_NONBLOCK)
    try:
        if os.write(fd, request()) != 64:
            raise IOError('Short request.')
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            if not select.select([fd], [], [], max(0, deadline-time.monotonic()))[0]:
                break
            packet = os.read(fd, 128)
            if not packet:
                raise IOError('Disconnected.')
            if packet[0] == 4:
                return decode(packet)
        raise TimeoutError('No configuration reply.')
    finally:
        os.close(fd)


PALETTE = [('red','ff0000'), ('orange','ff6000'), ('yellow','ffff00'),
           ('green','00ff00'), ('cyan','00ffff'), ('blue','0000ff'),
           ('violet','8000ff'), ('white','ffffff')]


def color_name(cfg):
    if len(cfg) != 29:
        raise ValueError('Expected 29 bytes')
    index = cfg[9]
    if index == 8 and cfg[5] in (1, 255):
        return 'multicolor'
    if index < len(PALETTE) and cfg[5] == 0:
        name, rgb = PALETTE[index]
        if cfg[6:9].hex() == rgb:
            return name
    return 'unrecognized color combination'


def compare(a, b, c):
    labels = {0:'profile', 1:'mode', 2:'brightness', 3:'speed', 4:'direction',
              5:'random', 6:'red', 7:'green', 8:'blue', 9:'color preset', 18:'variant/area'}
    if any(len(x) != 29 for x in (a,b,c)):
        raise ValueError('Expected three 29-byte snapshots.')
    rows = []
    for i, (x,y,z) in enumerate(zip(a,b,c)):
        if x != y or y != z:
            rows.append(f'{i:02d} {labels.get(i, "unmapped")}: {x} -> {y} -> {z} '
                        + ('restored' if x == z else 'NOT restored'))
    return rows


def track_modes(read, pause=time.sleep):
    """Observe mode transitions until the user's original mode returns."""
    prev = read()
    path = [prev[1]]
    print(f'Start {prev[1]:02X} | {prev.hex(" ")}')
    if prev[1] == 7:
        print('Already at 07. No change needed.')
        return path
    print('Tap Fn + Backslash once. Wait for each new line before repeating.', flush=True)
    for _ in range(300):
        pause(0.4)
        cfg = read()
        if cfg[1] == prev[1]:
            continue
        pause(0.15)
        if read() != cfg:
            continue
        path.append(cfg[1])
        extra = [f'{i}={v:02X}' for i,v in enumerate(cfg) if i != 1 and prev[i] != v]
        print(f'Mode {cfg[1]:02X} | other changes: {", ".join(extra) or "none"}', flush=True)
        prev = cfg
        if cfg[1] == 7:
            print('STOP. Mode 07 reached.')
            break
        if cfg[1] in path[:-1] or len(path) >= 33:
            print('STOP. Repeated mode or step limit before 07.')
            break
    else:
        print('STOP. Timed out before 07.')
    print('Sequence:', ' -> '.join(f'{v:02X}' for v in path))
    print('Last stable mode snapshot:', prev.hex(' '))
    return path


# Physical shortcut order from the recorded mode cycle. Names from community driver.
ORDER = (7,8,9,10,11,12,13,14,15,17,16,18,1,2,3,4,5,6)
NAMES = ('-', 'corrugated', 'cloud', 'serpentine', 'spectrum', 'breath',
         'normal', 'reaction', 'ripples', 'traverse', 'stars', 'flowers',
         'roll', 'wave', 'cartoon', 'rain', 'scan', 'surmount', 'speed')
BASE = bytes.fromhex('00 07 04 02 00 00 00 ff 00 03 00 00 00 00 00 00 00 00 00 00 ff 00 00 00 00 00 00 00 00')


def route(current):
    if current not in ORDER:
        raise ValueError('Mode outside observed cycle. No shortcut prediction.')
    idx = ORDER.index(current)
    return ORDER[idx:] + ORDER[:idx]


def show_order(current):
    print('Fn + backslash taps | ID | driver label')
    for taps, mid in enumerate(route(current)):
        print(f'{taps:19} | {mid:02X} | {NAMES[mid]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['inspect','offline','experiment','speed','modes','order','status'])
    args = parser.parse_args()
    if args.action == 'order':
        show_order(BASE[1])
        return
    if args.action == 'status':
        cfg = sample(device())
        print('Color:', color_name(cfg), '| brightness:', cfg[2], '| speed:', cfg[3])
        print('Changes from green 07 baseline:', [f'{i}={b:02X}' for i,b in enumerate(cfg) if b != BASE[i]])
        show_order(cfg[1])
        return
    for i, descriptor in enumerate((HID0,HID1)):
        for (rid, kind), size in reports(descriptor).items():
            print(f'Interface {i} | ID {rid or "none"} | {kind:7} | {size} bytes')
    if args.action == 'offline':
        return
    node = device()
    if args.action == 'modes':
        track_modes(lambda: sample(node))
        return
    if args.action in ('experiment','speed'):
        if not node.exists():
            raise IOError('Run in your local Linux terminal with hidraw access.')
        snapshots = []
        steps = ['Close RGB apps. Leave brightness at baseline.',
                     'Change ONLY brightness by one step using the keyboard.',
                     'Restore the original brightness using the keyboard.']
        if args.action == 'speed':
            steps = ['Close RGB apps. Leave speed unchanged.',
                     'Tap Fn + the =/+ key once and wait two seconds.',
                     'Tap Fn + the minus key once and wait two seconds.']
        for step in steps:
            input(step + ' Press Enter when ready. ')
            a = sample(node)
            time.sleep(0.2)
            if sample(node) != a:
                raise ValueError('Unstable readings. Repeat with other apps closed.')
            snapshots.append(a)
            print('Config:', a.hex(' '), color_name(a))
        print(*compare(*snapshots) or ['No change detected.'], sep='\n')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, EOFError) as error:
        raise SystemExit(str(error))
