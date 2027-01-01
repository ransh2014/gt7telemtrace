import threading

from gt7telem import headless


def test_needs_a_console_ip(monkeypatch):
    monkeypatch.delenv("GT7_PS_IP", raising=False)
    monkeypatch.setattr(headless.config, "load", lambda: {"PS_IP": "192.168.1.1"})
    lines = []
    assert headless.serve(headless.build_parser().parse_args([]), threading.Event(), out=lines.append) == 2
    assert "No console IP" in lines[0]


def test_env_and_flags_feed_the_forward_list(monkeypatch):
    monkeypatch.setenv("GT7_FORWARD", "127.0.0.1:33741, 127.0.0.1:33742")
    args = headless.build_parser().parse_args(["--forward", "127.0.0.1:33743"])
    assert headless._forward_specs(args) == ["127.0.0.1:33743", "127.0.0.1:33741", "127.0.0.1:33742"]


def test_local_only_service_starts_serves_and_stops_cleanly(monkeypatch):
    import socket
    import urllib.request

    from gt7telem.core import udp
    from gt7telem.web import webui_server
    monkeypatch.setattr(udp, "set_ip", lambda ip: None)
    monkeypatch.setattr(udp, "_ensure_started", lambda: None)      # no real sockets or heartbeats in a unit test
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    args = headless.build_parser().parse_args(["--ip", "10.9.8.7", "--local-only", "--port", str(port)])
    stop, lines = threading.Event(), []
    t = threading.Thread(target=lambda: headless.serve(args, stop, out=lines.append), daemon=True)
    t.start()
    try:
        for _ in range(50):
            if webui_server.is_running():
                break
            stop.wait(0.1)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/overlay/builder", timeout=5) as r:
            assert r.status == 200
        assert not any("Login code" in ln for ln in lines)          # local-only: no code is printed
    finally:
        stop.set()
        t.join(5)
    assert not webui_server.is_running()
