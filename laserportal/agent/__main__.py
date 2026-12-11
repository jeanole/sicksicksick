"""Start the agent:  python -m laserportal.agent [--config agent.json]

On the laser PC this runs in 32-bit Python, started at logon of the station's Windows
account (scripts/install_agent_task.ps1), not as a Windows service: EzCad DLLs can open
message boxes, which hang a service (spec section 9).
"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import socket
import sys

import uvicorn

from .. import crashreport
from .api import create_app
from .config import AgentConfig
from .controller import AgentError, Controller
from .driver_host import ProcessDriver
from .drivers import make_driver
from .system import LoggingDriver, make_board_owner_check, setup_call_log


def build(cfg: AgentConfig) -> Controller:
    kwargs = dict(ezcad_dir=cfg.ezcad_dir, dll_name=cfg.dll_name, owner_window=cfg.owner_window,
                  calling_convention=cfg.calling_convention, string_encoding=cfg.string_encoding,
                  mark_seconds=cfg.mock_mark_seconds, trace_path=os.path.join(cfg.log_dir, "dll_trace.log"),
                  test_mode=bool(cfg.test_mode))
    if cfg.isolate_driver:
        driver = ProcessDriver(cfg.driver, kwargs, call_timeout=cfg.call_timeout, mark_timeout=cfg.mark_timeout)
        # The child kills itself on a hang first; the controller's own limit is a backstop.
        controller_timeout = cfg.call_timeout + 10
    else:
        driver = make_driver(cfg.driver, **kwargs)
        controller_timeout = cfg.call_timeout
    driver = LoggingDriver(driver, setup_call_log(cfg.log_dir))
    os.makedirs(cfg.template_dir, exist_ok=True)
    return Controller(
        driver,
        cfg.template_dir,
        door_input_bit=cfg.door_input_bit,
        door_open_level=cfg.door_open_level,
        start_input_bit=cfg.start_input_bit,
        door_close_output_bit=cfg.door_close_output_bit,
        door_close_pulse_ms=cfg.door_close_pulse_ms,
        start_active_level=cfg.start_active_level,
        inputs_while_marking=bool(cfg.inputs_while_marking),
        door_opens_after_mark=bool(cfg.door_opens_after_mark),
        start_ack_after_fault=bool(cfg.start_ack_after_fault),
        cycle_output_bit=cfg.cycle_output_bit,
        cycle_output_level=int(cfg.cycle_output_level),
        mark_input_condition=cfg.mark_input_condition,
        mark_input_wait=float(cfg.mark_input_wait),
        board_owner_check=make_board_owner_check(cfg.board_owner_processes),
        call_timeout=controller_timeout,
        mark_timeout=None if cfg.isolate_driver else cfg.mark_timeout,
        pen_adjust=bool(cfg.pen_adjust),
        require_laser_ready=bool(cfg.require_laser_ready),
        test_mode=bool(cfg.test_mode) and cfg.driver == "ezcad",
        io_signals=cfg.io_signals,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Laser marking agent")
    parser.add_argument("--config", help="JSON settings file")
    args = parser.parse_args()
    run(AgentConfig.load(args.config))


def run(cfg: AgentConfig) -> None:
    os.makedirs(cfg.log_dir, exist_ok=True)
    # Everything the console window shows also goes to agent-console.log (the Logs page shows it).
    crashreport.capture_console(cfg.log_dir, "agent")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        # Rotated at 5 MB (agent.log.1 .. .5): it runs for months on the laser PC.
        handlers=[logging.StreamHandler(),
                  logging.handlers.RotatingFileHandler(os.path.join(cfg.log_dir, "agent.log"), maxBytes=5_000_000,
                                                       backupCount=5, encoding="utf-8")],
    )
    # Under 'run' the portal reports a crash of the agent (it sees the agent end); started alone, the
    # agent reports the dump of its own previous run at the next start.
    crashreport.install(cfg.log_dir, "agent", check_previous=not os.environ.get("LASERPORTAL_PARENT_PID"))
    if cfg.host not in ("127.0.0.1", "::1", "localhost"):
        logging.warning("agent bound to %s; the spec expects 127.0.0.1 only", cfg.host)
    # The port first, the board second: a second agent (the program started twice) must stop here,
    # before lmc1_Initial, not after it has opened the board the running agent is marking with.
    try:
        sock = listen_socket(cfg.host, cfg.port)
    except OSError as e:
        logging.error("agent port %d is in use (%s): not starting, the laser board is not touched", cfg.port, e)
        raise SystemExit("agent port %d is in use (%s): is SickShitServer already running? "
                         "The laser board was not touched." % (cfg.port, e))
    controller = build(cfg)
    controller.defensive = bool(cfg.defensive)
    if cfg.defensive or not cfg.auto_connect:
        logging.warning("not connecting at start (%s): the laser board is not touched until someone "
                        "connects at the station", "defensive start" if cfg.defensive else "laser.auto_connect is off")
    elif cfg.auto_connect:
        try:
            controller.connect()
        except AgentError as e:
            logging.warning("auto-connect failed: %s %s", e.message, e.detail or "")
    app = create_app(controller, cfg.api_key)
    try:
        uvicorn.Server(uvicorn.Config(app, host=cfg.host, port=cfg.port, log_level="info",
                                    log_config=crashreport.uvicorn_log_config())).run(sockets=[sock])
    finally:
        controller.shutdown()
        sock.close()


def listen_socket(host: str, port: int) -> socket.socket:
    """The agent's port, taken before anything else. On Windows exclusively: no other program may
    bind it next to the agent. Elsewhere with SO_REUSEADDR, as uvicorn does, for a quick restart."""
    host = "127.0.0.1" if host == "localhost" else host
    sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32":
            sock.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", -5), 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        sock.listen(128)
    except OSError:
        sock.close()
        raise
    return sock


if __name__ == "__main__":
    main()
