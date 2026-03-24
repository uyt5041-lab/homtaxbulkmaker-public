import atexit
import json
from pathlib import Path
import os
import signal
import shutil
import socket
import subprocess
import sys
import threading
import time
from typing import Optional
from urllib.request import urlopen
import webbrowser

PORT_SCAN_MAX_TRIES = 20
APP_PORT_START = 8501
PROCESS_WAIT_TIMEOUT_SEC = 3.0
BROWSER_DISCONNECT_GRACE_SEC = 8.0
SESSION_POLL_INTERVAL_SEC = 1.0
HEALTHCHECK_TIMEOUT_SEC = 0.2
BROWSER_POLL_INTERVAL_SEC = 0.25
BROWSER_OPEN_MAX_WAIT_SEC = 20.0
HAS_LSOF = shutil.which("lsof") is not None
RUNTIME_STATE_ENV = "HOMETAX_RUNTIME_STATE_PATH"


def _pick_available_port(start_port: int = 8501, max_tries: int = 50) -> int:
    for port in range(start_port, start_port + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.2)
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start_port


def _listening_pids(port: int):
    if not HAS_LSOF:
        return []
    try:
        output = subprocess.check_output(
            ["lsof", "-nP", "-iTCP:%d" % port, "-sTCP:LISTEN", "-t"],
            text=True,
        )
    except Exception:
        return []
    pids = []
    for line in output.splitlines():
        line = line.strip()
        if line.isdigit():
            pids.append(int(line))
    return sorted(set(pids))


def _process_command(pid: int) -> str:
    if os.name == "nt":
        try:
            output = subprocess.check_output(
                ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                text=True,
            ).strip()
            if output and "No tasks are running" not in output:
                return output.split(",")[0].strip('"')
        except Exception:
            return ""
    try:
        return subprocess.check_output(
            ["ps", "-p", str(pid), "-o", "command="],
            text=True,
        ).strip()
    except Exception:
        return ""


def _is_managed_process(command: str) -> bool:
    lowered = command.lower()
    managed_markers = (
        "hometaxbulkmaker",
        "run_desktop.py",
        "streamlit_app.py",
    )
    return any(marker in lowered for marker in managed_markers)


def _is_pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _terminate_pid(pid: int) -> None:
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                check=False,
                capture_output=True,
                text=True,
            )
        except Exception:
            return
        deadline = time.time() + PROCESS_WAIT_TIMEOUT_SEC
        while time.time() < deadline:
            if not _is_pid_alive(pid):
                return
            time.sleep(0.1)
        return

    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return

    deadline = time.time() + PROCESS_WAIT_TIMEOUT_SEC
    while time.time() < deadline:
        if not _is_pid_alive(pid):
            return
        time.sleep(0.1)

    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        return


def _cleanup_managed_servers(start_port: int = 8501, max_tries: int = 50) -> None:
    if not HAS_LSOF:
        return
    for port in range(start_port, start_port + max_tries):
        for pid in _listening_pids(port):
            command = _process_command(pid)
            if _is_managed_process(command):
                _terminate_pid(pid)


def _is_streamlit_alive(port: int) -> bool:
    url = f"http://localhost:{port}/_stcore/health"
    try:
        with urlopen(url, timeout=HEALTHCHECK_TIMEOUT_SEC) as response:
            return response.status == 200
    except Exception:
        return False


def _is_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(HEALTHCHECK_TIMEOUT_SEC)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _find_existing_streamlit_port(start_port: int = 8501, max_tries: int = 50):
    if os.name == "nt":
        return None
    for port in range(start_port, start_port + max_tries):
        if _is_streamlit_alive(port):
            return port
    return None


def _monitor_browser_sessions() -> None:
    from streamlit.runtime.runtime import Runtime

    had_active_session = False
    disconnected_since = None

    while True:
        try:
            runtime = Runtime.instance()
            active_sessions = runtime._session_mgr.num_active_sessions()  # noqa: SLF001
        except Exception:
            time.sleep(SESSION_POLL_INTERVAL_SEC)
            continue

        if active_sessions > 0:
            had_active_session = True
            disconnected_since = None
        elif had_active_session:
            if disconnected_since is None:
                disconnected_since = time.time()
            elif time.time() - disconnected_since >= BROWSER_DISCONNECT_GRACE_SEC:
                runtime.stop()
                return

        time.sleep(SESSION_POLL_INTERVAL_SEC)


def _runtime_state_path() -> Path:
    env_path = os.environ.get(RUNTIME_STATE_ENV)
    if env_path:
        return Path(env_path)

    try:
        from app.config import APP_HOME

        base_dir = APP_HOME
    except Exception:
        base_dir = Path.home() / ".hometaxbulkmaker"

    state_dir = Path(base_dir) / "run"
    state_dir.mkdir(parents=True, exist_ok=True)
    return state_dir / "desktop_runtime.json"


def _load_runtime_state() -> dict:
    state_path = _runtime_state_path()
    if not state_path.exists():
        return {}
    try:
        return json.loads(state_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_runtime_state(pid: int, port: int) -> None:
    state_path = _runtime_state_path()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"pid": int(pid), "port": int(port)}
    state_path.write_text(json.dumps(payload), encoding="utf-8")


def _clear_runtime_state(pid: Optional[int] = None) -> None:
    state_path = _runtime_state_path()
    if not state_path.exists():
        return
    if pid is not None:
        state = _load_runtime_state()
        if state.get("pid") not in {None, int(pid)}:
            return
    try:
        state_path.unlink()
    except OSError:
        return


def _handle_existing_instance() -> bool:
    state = _load_runtime_state()
    pid = state.get("pid")
    port = state.get("port")
    if not pid or pid == os.getpid():
        return False

    if _is_pid_alive(int(pid)):
        command = _process_command(int(pid))
        if _is_managed_process(command):
            if port and (_is_port_open(int(port)) or _is_streamlit_alive(int(port))):
                webbrowser.open(f"http://localhost:{int(port)}")
                return True
            _terminate_pid(int(pid))
    _clear_runtime_state()
    return False


def main() -> None:
    if _handle_existing_instance():
        return

    _cleanup_managed_servers(APP_PORT_START, PORT_SCAN_MAX_TRIES)
    existing_port = _find_existing_streamlit_port(APP_PORT_START, PORT_SCAN_MAX_TRIES)
    if existing_port is not None:
        webbrowser.open(f"http://localhost:{existing_port}")
        return

    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    app_path = base_dir / "streamlit_app.py"
    sys.path.insert(0, str(base_dir))
    port = _pick_available_port(APP_PORT_START, PORT_SCAN_MAX_TRIES)
    _write_runtime_state(os.getpid(), port)
    atexit.register(_clear_runtime_state, os.getpid())

    def open_browser() -> None:
        url = f"http://localhost:{port}"
        max_attempts = max(1, int(BROWSER_OPEN_MAX_WAIT_SEC / BROWSER_POLL_INTERVAL_SEC))
        for _ in range(max_attempts):
            try:
                if _is_port_open(port) or _is_streamlit_alive(port):
                    webbrowser.open(url)
                    return
            except Exception:
                pass
            time.sleep(BROWSER_POLL_INTERVAL_SEC)

    threading.Thread(target=open_browser, daemon=True).start()
    threading.Thread(target=_monitor_browser_sessions, daemon=True).start()
    from streamlit import config as streamlit_config
    from streamlit.web import bootstrap

    streamlit_config.set_option("global.developmentMode", False)
    streamlit_config.set_option("server.headless", True)
    streamlit_config.set_option("server.port", port)
    streamlit_config.set_option("browser.gatherUsageStats", False)
    bootstrap.run(
        str(app_path),
        False,
        [],
        {
            "global.developmentMode": False,
            "server.headless": True,
            "server.port": port,
            "browser.gatherUsageStats": False,
        },
    )


if __name__ == "__main__":
    main()
