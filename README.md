# AJAZZ AK820 · Linux USB HID experiments

How does the wired AK820 report changes to its lighting and stored key assignments? These Python tools compare USB HID responses with physical keyboard shortcuts and a reference keymap.

On one wired board, **82 of 82 labeled key assignments matched** the reference. Cycling through **18 lighting modes** revealed an unexpected detail. Mode `0x11` appeared before `0x10`, so sorting the numeric IDs would predict the wrong shortcut sequence.

## Try it without a keyboard

Use Python 3.9 or later on Linux. The tools use only the standard library. Run these commands from the repository root.

```bash
python3 ak820_lab.py offline
python3 ak820_lab.py order
python3 -m unittest -v
```

The first command decodes the embedded USB HID report descriptors. The second shows the measured shortcut order starting at mode `0x07`. The tests check packet handling, recorded observations and simulated device replies. They do not contact a keyboard.

## Results from the wired AK820

| Experiment | Observation |
| --- | --- |
| Change brightness, then restore it | Byte 2 moved from 4 to 3 and back to 4. |
| Adjust speed with Fn + Plus and Fn + Minus | Byte 3 ranged from 0 to 4 while brightness stayed at 4. |
| Press Fn + Right in reaction mode | The preset index at byte 9 advanced modulo 9 across 11 presses. See [cycle.csv](cycle.csv). |
| Press Fn + Right in mode 0x11 | Only byte 18 changed, cycling through 0, 1, 2, 3 and 0. See [variant_trace.csv](variant_trace.csv). |
| Read the keymap twice | Both reads agreed. All 82 labeled slots matched [keys.csv](keys.csv), including the Windows key at slot 13. |

Offsets start at zero within the 29-byte configuration payload. The keymap has 128 three-byte records. The comparison covers only labeled slots. A stored assignment cannot tell us whether Linux delivers the expected key event.

## Live checks on Linux

Tested on a wired AK820 with USB ID `320f:505b` and device release field `0103`. Other revisions and wireless variants are untested. Close other lighting utilities and connect one matching keyboard. The tools check the USB and both HID descriptors before querying the device. Stop if they differ.

```bash
python3 ak820_lab.py inspect
python3 ak820_lab.py status
python3 keycheck.py
```

Live queries require existing access to the vendor hidraw node. The scripts send fixed requests for configuration or keymap data. They do not program settings, flash firmware or log keystrokes. The keymap comparison can display custom assignments, so review its output before sharing.

### Reproduce the lighting experiments

Start at a middle brightness and speed. Record your settings first. Physical shortcuts change the keyboard, so restore your settings manually if interrupted.

| Command | Action |
| --- | --- |
| `python3 ak820_lab.py experiment` | Follow prompts to change brightness one step and restore it. |
| `python3 ak820_lab.py speed` | Change speed and restore it using the prompted shortcuts. |
| `python3 ak820_lab.py modes` | Press Fn + backslash once per update to observe the cycle. |
| `python3 variant.py` | Follow prompts to test four Fn + Right presses in mode 0x11. |

## References

The configuration fields, driver labels and packet conventions draw on [unnamed0631/ak820](https://github.com/unnamed0631/ak820/blob/bd91d50777016d7563f4468ff88cb287dd486448/linux/ak820/evision.py) and [HaritMT25/evision-rgb](https://github.com/HaritMT25/evision-rgb). Slot labels were checked against the [community layout](https://github.com/unnamed0631/ak820/blob/bd91d50777016d7563f4468ff88cb287dd486448/data/layout.json). The CSV files contain reference assignments and selected configuration measurements. No vendor firmware or desktop driver is bundled.
