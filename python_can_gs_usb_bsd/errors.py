"""Exception types for the gs_usb_bsd backend.

All exceptions inherit from python-can's exception hierarchy so existing
consumers (Klipper, application code) can catch them with stock
`can.exceptions` classes.
"""
from can.exceptions import CanError, CanInitializationError, CanOperationError


class GsUsbProtocolError(CanError):
    """Base class for gs_usb-specific errors."""


class GsUsbInitError(CanInitializationError, GsUsbProtocolError):
    """Raised during device open / configuration."""


class GsUsbOpError(CanOperationError, GsUsbProtocolError):
    """Raised during runtime send/recv."""


class GsUsbNoDeviceError(GsUsbInitError):
    """No gs_usb device matched the requested channel."""


class GsUsbAmbiguousChannelError(GsUsbInitError):
    """Multiple devices matched an index-style channel; recommend serial."""


class GsUsbUnsupportedBitrateError(GsUsbInitError):
    """Requested bitrate not representable on this device."""
