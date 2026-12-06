import socket
import threading
import time
import pytest
import importlib.util
from pathlib import Path

# Dynamically import simple_IMSI-catcher.py (hyphen in filename)
CATCHER_PATH = Path(__file__).resolve().parent.parent / "skytracker_onboard" / "src" / "simple_IMSI-catcher.py"
spec = importlib.util.spec_from_file_location("simple_imsi_catcher", str(CATCHER_PATH))
catcher_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(catcher_mod)


def test_gsmtap_header_layout():
    """Verify GSMTapHeader ctypes struct layout and byte length."""
    import ctypes
    assert ctypes.sizeof(catcher_mod.GSMTapHeader) == 16


def test_extract_imsi_payload_short_and_malformed():
    """Verify robust handling of truncated or corrupted UDP packets without exceptions."""
    class MockMonitor:
        def __init__(self):
            self.cell_info = None
            self.identities = []
        def update_cell_info(self, mcc, mnc, lac, cell):
            self.cell_info = (mcc, mnc, lac, cell)
        def process_identity(self, arfcn, i1, i2, t1, t2, b):
            self.identities.append((arfcn, i1, i2, t1, t2))

    mock = MockMonitor()

    # Empty payload
    catcher_mod.extract_imsi_payload(b"", mock)
    # Payload less than header
    catcher_mod.extract_imsi_payload(b"\x02\x04\x01\x00\x00", mock)
    # Truncated BCCH packet (header only, no payload)
    hdr_bytes = bytes([2, 4, 1, 0, 0, 100, 50, 20, 0, 0, 0, 1, 1, 0, 0, 0])
    catcher_mod.extract_imsi_payload(hdr_bytes, mock)
    # Truncated paging packet
    hdr_non_bcch = bytes([2, 4, 1, 0, 0, 100, 50, 20, 0, 0, 0, 1, 0, 0, 0, 0])
    catcher_mod.extract_imsi_payload(hdr_non_bcch + b"\x00" * 10, mock)

    assert mock.cell_info is None
    assert len(mock.identities) == 0


def test_synthetic_cell_identity_packet():
    """Test parsing of a synthetic GSMTAP BCCH packet carrying System Information Type 3."""
    class MockMonitor:
        def __init__(self):
            self.mcc = None
            self.mnc = None
            self.lac = None
            self.cell = None
        def update_cell_info(self, mcc, mnc, lac, cell):
            self.mcc = mcc
            self.mnc = mnc
            self.lac = lac
            self.cell = cell

    mock = MockMonitor()

    # Build 16-byte GSMTapHeader with sub_type = 0x01 (BCCH)
    header = bytearray(16)
    header[0] = 0x02   # version
    header[1] = 0x04   # hdr_len (in 32-bit words) = 16 bytes
    header[2] = 0x01   # type
    header[4] = 0x00   # arfcn MSB
    header[5] = 0x64   # arfcn LSB = 100
    header[12] = 0x01  # sub_type = 0x01 (BCCH)

    # Build payload:
    # 0x12 (18) is msg_type = 0x1b (SysInfo 3)
    # 0x13, 0x14 = cell id
    # 0x15, 0x16 = MCC bytes
    # 0x17 = MNC byte
    # 0x18, 0x19 = LAC bytes
    payload = bytearray(0x20)
    payload[0x12] = 0x1b  # SysInfo 3
    payload[0x13] = 0x12  # cell MSB
    payload[0x14] = 0x34  # cell LSB -> cell = 0x1234 (4660)
    payload[0x15] = 0x20  # MCC hex
    payload[0x16] = 0x08  # MCC low nibble -> '02' + '8' -> '028'
    payload[0x17] = 0x10  # MNC hex -> '01'
    payload[0x18] = 0x04  # LAC MSB
    payload[0x19] = 0xd2  # LAC LSB -> 0x04d2 (1234)

    full_packet = bytes(header) + bytes(payload[16:])
    catcher_mod.extract_imsi_payload(full_packet, mock)

    assert mock.cell == 0x1234
    assert mock.lac == 0x04d2


def test_udp_listener_loopback():
    """Verify launch_udp_listener receives UDP packets on loopback interface."""
    # Find free UDP port
    temp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    temp_sock.bind(('127.0.0.1', 0))
    test_port = temp_sock.getsockname()[1]
    temp_sock.close()

    received_packets = []

    def callback(data):
        received_packets.append(data)

    listener_thread = threading.Thread(
        target=catcher_mod.launch_udp_listener,
        args=(test_port, callback),
        daemon=True
    )
    listener_thread.start()
    time.sleep(0.1)

    # Send synthetic UDP packet
    client_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    test_msg = b"GSMTAP_TEST_PACKET_LOOPBACK"
    client_sock.sendto(test_msg, ('127.0.0.1', test_port))
    client_sock.close()

    # Wait for receipt
    start_time = time.time()
    while not received_packets and time.time() - start_time < 2.0:
        time.sleep(0.05)

    assert len(received_packets) == 1
    assert received_packets[0] == test_msg
