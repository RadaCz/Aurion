import socket

from tools.play_launcher_v1 import beta_start_ok, stack_healthy


def _unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_stack_healthy_false_on_missing_port():
    assert stack_healthy(_unused_port(), timeout=0.3) is False


def test_beta_start_ok_false_on_missing_port():
    assert beta_start_ok(_unused_port(), timeout=0.3) is False
