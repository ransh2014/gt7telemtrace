"""Packet forwarding: every datagram the console sends is copied unchanged to the configured host:port targets."""
import socket

from gt7telem.core import udp


def test_parse_accepts_and_rejects():
    ok, bad = udp.parse_forward_targets(["127.0.0.1:33741", "127.0.0.1:33741", "nope", "127.0.0.1:0",
                                         "127.0.0.1:99999", "127.0.0.1:abc", "", f"127.0.0.1:{udp.RECV_PORT}"])
    assert ok == [("127.0.0.1", 33741)]          # duplicate collapsed
    assert len(bad) == 5                         # nope, :0, :99999, :abc, own port; blank is just ignored
    assert any("loop" in b for b in bad)


def test_forward_sends_exact_bytes(monkeypatch):
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rx.bind(("127.0.0.1", 0))
    rx.settimeout(2.0)
    port = rx.getsockname()[1]
    monkeypatch.setattr(udp, "_forward_targets", [])
    monkeypatch.setattr(udp, "_forward_sock", None)
    assert udp.set_forward_targets([f"127.0.0.1:{port}"]) == []
    try:
        udp._forward(b"\x01\x02\x03raw-encrypted")
        data, _ = rx.recvfrom(4096)
        assert data == b"\x01\x02\x03raw-encrypted"
    finally:
        rx.close()
        udp.set_forward_targets([])


def test_forward_with_no_targets_is_a_noop(monkeypatch):
    monkeypatch.setattr(udp, "_forward_targets", [])
    udp._forward(b"x")   # must not raise
