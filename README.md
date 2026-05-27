# python-can-gs-usb-bsd

A pure-userspace [python-can](https://python-can.readthedocs.io/) backend
for gs_usb USB-to-CAN devices: candleLight, CANable v1, BigTreeTech Manta
boards running Klipper's USB-to-CAN bridge firmware, and similar.

Built primarily so [Klipper](https://www.klipper3d.org/) can run on FreeBSD
(which has no SocketCAN), but works on any OS where libusb works.

## Status

Pre-release. Tested against:

- Klipper USB-to-CAN bridge firmware on BigTreeTech Manta M5P
- (Add devices here as you verify them.)

Not supported: CAN-FD.

## Install

FreeBSD 14.x:

```sh
pkg install py311-pyusb libusb
pip install python-can-gs-usb-bsd
```

Linux / macOS for development:

```sh
pip install python-can-gs-usb-bsd
```

## Usage

Find your device's USB serial number:

```sh
# FreeBSD:
usbconfig list | grep -i 1d50
usbconfig -d ugen0.X dump_device_desc | grep iSerialNumber
# Linux:
lsusb -v 2>/dev/null | grep -B2 'iSerial'
```

Then in code:

```python
import can
bus = can.Bus(
    interface="gs_usb_bsd",
    channel="1A2B3C4D",          # device serial number
    bitrate=1_000_000,
)
bus.send(can.Message(arbitration_id=0x123, data=[1, 2, 3]))
print(bus.recv(timeout=1.0))
```

For single-device setups, `channel="gs_usb0"` selects the first detected
device in USB enumeration order. Prefer serial numbers for stability.

## Klipper

Klipper's host-side CAN code hardcodes `bustype="socketcan"`. Use the
companion repo
[klipper-canbus-bsd](https://github.com/saltydog101/klipper-canbus-bsd) to
apply the small patch and configure Klipper.

`printer.cfg` after the patch:

```ini
[mcu toolhead]
canbus_interface: 1A2B3C4D     # gs_usb device serial
canbus_uuid:      aabbccddeeff  # MCU UUID on that bus
```

## Troubleshooting

### USB permissions (FreeBSD)

A non-root user cannot open USB devices by default. Common symptoms:
`USBError: [Errno 13] Access denied` wrapped in `GsUsbOpError`.

Add a devfs rule. For example, allow members of the `dialer` group to
access ugen devices:

    # /etc/devfs.rules
    [localrules=10]
    add path 'ugen*' mode 0660 group dialer

Enable it in /etc/rc.conf:

    devfs_system_ruleset="localrules"

Add the Klipper user to `dialer`:

    pw groupmod dialer -m klipper

Then `service devfs restart` and re-plug the device.

### Finding the device serial

On FreeBSD:

    usbconfig list | grep -i 1d50
    # e.g.   ugen0.4: <openmoko candleLight> at usbus0 ...
    usbconfig -d ugen0.4 dump_device_desc | grep iSerialNumber

The serial value is between the angle brackets in the second command's
output. Use that string verbatim in `canbus_interface:`.

### Listing devices the backend can see

Once installed, you can list all gs_usb-compatible devices visible to the
backend:

    python -c "from python_can_gs_usb_bsd.usb_io import enumerate, make_pyusb_backend; b = make_pyusb_backend(); [print(b.get_serial(d)) for d in enumerate(b)]"

If this prints nothing while `usbconfig` shows the device, the VID/PID may
not be in the backend's known list yet — file an issue with the device's
VID/PID.

### Klipper compatibility

The Klipper patch is generated against current Klipper master. If `git
apply` fails on your Klipper checkout, the upstream code has likely
diverged; regenerate the patch from your checkout or open an issue.

Klipper's `scripts/canbus_query.py` (used to discover MCU UUIDs) also
hardcodes `socketcan` — it currently won't work on FreeBSD without a
matching patch. Discover MCU UUIDs from a Linux machine plugged into the
same CAN bus, or work around by trial.

## Architecture

Three layers:

- `usb_io.py` — pyusb wrapper, device enumeration, bulk + control transfers.
- `protocol.py` + `bittiming.py` — pure-Python gs_usb protocol, no USB knowledge.
- `bus.py` — `python-can` `BusABC` adapter, RX thread, error surfacing.

See `docs/` (in the design repo) for the full spec.

## License

BSD-2-Clause.
