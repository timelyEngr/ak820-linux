"""Read-only validation of the predicted mode 11 shortcut behavior."""
import time
import ak820_lab as lab


def test_variant(read, prompt=input):
    base = read()
    mode = base[1]
    if mode not in lab.ORDER or base[2] == 0:
        raise ValueError('Expected a standard mode with brightness above zero.')
    steps = lab.route(mode).index(0x11)
    if steps:
        prompt(f'Tap Fn + backslash {steps} times to enter hex 11, then Enter. ')
    start = read()
    if start[1] != 0x11:
        raise ValueError(f'Found {start[1]:02X}. Run again to recalculate the remaining taps.')
    rows = [start]
    for i in range(4):
        prompt(f'{i+1}/4: Press Fn + Right once, then Enter. ')
        row = read()
        print('Changed offsets:',[(j,b) for j,b in enumerate(row) if b!=rows[-1][j]])
        rows.append(row)
        if row[1] != 0x11 or row[18] != (rows[-2][18]+1)%4:
            print('Prediction failed. Stop and keep this output.')
            break
    print('Byte 18:', [r[18] for r in rows])
    if steps and rows[-1][1] == 0x11:
        prompt(f'Tap Fn + backslash {lab.route(0x11).index(mode)} times to return, then Enter. ')
    end = read()
    print('Differences from starting configuration (index, before, after):',
          [(i,a,b) for i,(a,b) in enumerate(zip(base,end)) if a!=b])
    return rows


if __name__=='__main__':
    node = lab.device()
    def stable():
        time.sleep(0.35)
        cfg = lab.sample(node)
        time.sleep(0.2)
        if cfg != lab.sample(node):
            raise ValueError('Unstable configuration.')
        return cfg
    test_variant(stable)
