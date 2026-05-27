import pytest
from can.exceptions import CanError, CanInitializationError, CanOperationError
from python_can_gs_usb_bsd import errors


def test_protocol_error_inherits_can_error():
    assert issubclass(errors.GsUsbProtocolError, CanError)


def test_init_error_is_can_init_error():
    assert issubclass(errors.GsUsbInitError, CanInitializationError)


def test_op_error_is_can_op_error():
    assert issubclass(errors.GsUsbOpError, CanOperationError)


def test_no_device_error_is_init_error():
    assert issubclass(errors.GsUsbNoDeviceError, errors.GsUsbInitError)
