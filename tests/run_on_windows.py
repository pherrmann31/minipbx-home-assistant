"""Run the Core-based tests on Windows without invoking the POSIX runner."""

import sys
from types import ModuleType

import pytest


class WindowsTestBootstrap:
    """Let Windows asyncio create its loopback wakeup socket."""

    def pytest_configure(self) -> None:
        import pytest_socket

        # Home Assistant's test plugin still restricts connection destinations.
        # This only skips its additional ban on constructing TCP sockets.
        pytest_socket.disable_socket = lambda **kwargs: None


if __name__ == "__main__":
    plugins = []
    if sys.platform == "win32":
        # The test plugin imports these POSIX-only modules via Core's CLI runner.
        # Empty modules satisfy the imports, but any actual use still fails.
        for module in ("fcntl", "resource"):
            sys.modules[module] = ModuleType(module)
        plugins.append(WindowsTestBootstrap())
    sys.exit(pytest.main(sys.argv[1:], plugins=plugins))
