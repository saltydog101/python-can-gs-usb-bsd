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
[klipper-canbus-bsd](https://github.com/<owner>/klipper-canbus-bsd) to
apply the small patch and configure Klipper.

`printer.cfg` after the patch:

```ini
[mcu toolhead]
canbus_interface: 1A2B3C4D     # gs_usb device serial
canbus_uuid:      aabbccddeeff  # MCU UUID on that bus
```

## Architecture

Three layers:

- `usb_io.py` — pyusb wrapper, device enumeration, bulk + control transfers.
- `protocol.py` + `bittiming.py` — pure-Python gs_usb protocol, no USB knowledge.
- `bus.py` — `python-can` `BusABC` adapter, RX thread, error surfacing.

See `docs/` (in the design repo) for the full spec.

## License

BSD-2-Clause.
