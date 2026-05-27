# python-can-gs-usb-bsd

A `python-can` backend that talks to gs_usb USB-to-CAN adapters
(candleLight, Klipper bridge firmware on BTT Manta, etc.) in pure
userspace via libusb. Built primarily so Klipper can run on FreeBSD.

Install:
    pkg install py311-pyusb libusb        # FreeBSD
    pip install python-can-gs-usb-bsd

Usage with python-can:
    import can
    bus = can.Bus(interface="gs_usb_bsd", channel="<device-serial>", bitrate=1_000_000)

Status: pre-release. See `docs/` for protocol details.
