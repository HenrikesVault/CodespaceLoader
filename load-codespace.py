#!/usr/bin/env python3
"""
load-codespace.py - GitHub Codespace SSH loader with JSON configs.

Usage:
  load-codespace.py                create a config and save it as <name>.json
  load-codespace.py <name>         run a saved config
  load-codespace.py --all          run all saved configs asynchronously
  load-codespace.py --list         list saved configs
"""

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CODESPACE = "glorious-fishstick-5gwpv4rqv54x3jvw"
KEEP_ACTIVE_INTERVAL = 10


def prompt_user(prompt_text, valid_responses=None, default=None):
    while True:
        response = input(prompt_text).strip().lower()
        if not response and default is not None:
            return default
        if valid_responses is None or response in valid_responses:
            return response
        print(f"Please enter one of: {', '.join(valid_responses)}")


def config_path(name):
    if not name.endswith(".json"):
        name += ".json"
    return SCRIPT_DIR / name


def load_config(name):
    path = config_path(name)
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    return {
        "name": name,
        "codespace": cfg.get("codespace", DEFAULT_CODESPACE),
        "reconnect": bool(cfg.get("reconnect", True)),
        "on_load_command": cfg.get("on_load_command", "none"),
        "keep_interactive": bool(cfg.get("keep_interactive", True)),
        "keep_active": bool(cfg.get("keep_active", False)),
    }


def save_config(cfg):
    path = config_path(cfg["name"])
    data = {
        "codespace": cfg["codespace"],
        "reconnect": cfg["reconnect"],
        "on_load_command": cfg["on_load_command"],
        "keep_interactive": cfg["keep_interactive"],
        "keep_active": cfg["keep_active"],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return path


def create_config():
    print("=" * 50)
    print("GitHub Codespace SSH Loader - Create Config")
    print("=" * 50)

    codespace = prompt_user(
        "\nCodespace name? (use 'gh codespace list' if unsure): ",
        default=DEFAULT_CODESPACE,
    )
    reconnect = prompt_user(
        "Reconnect on shutdown/logout? [y/n]: ",
        valid_responses=["y", "n", "yes", "no"],
        default="y",
    ) in ["y", "yes"]
    on_load_command = prompt_user(
        "Run a command on load? [type the command, or 'none']: ",
        default="none",
    )
    keep_interactive = prompt_user(
        "Keep terminal interactive? [y/n]: ",
        valid_responses=["y", "n", "yes", "no"],
        default="y",
    ) in ["y", "yes"]
    keep_active = prompt_user(
        "Keep terminal active ('whoami' every 10s)? [y/n]: ",
        valid_responses=["y", "n", "yes", "no"],
        default="n",
    ) in ["y", "yes"]

    while True:
        name = input("Config name? (e.g. webserver): ").strip().replace(".json", "")
        if not name:
            print("Config name cannot be empty.")
            continue
        if not all(c.isalnum() or c in "_-" for c in name):
            print("Use only letters, numbers, '_' and '-'.")
            continue
        break

    cfg = {
        "name": name,
        "codespace": codespace,
        "reconnect": reconnect,
        "on_load_command": on_load_command,
        "keep_interactive": keep_interactive,
        "keep_active": keep_active,
    }
    path = save_config(cfg)
    print(f"\nSaved config to {path}")
    print(f"To use: {Path(sys.argv[0]).name} {name}")


def run_session_pexpect(cfg):
    try:
        import pexpect
    except ImportError:
        return False

    attempt = 0
    max_delay = 60
    codespace = cfg["codespace"]
    on_load = cfg["on_load_command"]
    reconnect = cfg["reconnect"]

    while True:
        attempt += 1
        if attempt > 1:
            delay = min(2 ** (attempt - 1), max_delay)
            print(f"\n[{cfg['name']}] Reconnecting in {delay} seconds...")
            time.sleep(delay)

        print(f"\n[{cfg['name']}] Connecting to codespace: {codespace}")

        try:
            child = pexpect.spawn("gh codespace ssh -c " + codespace)
        except Exception as e:
            print(f"[{cfg['name']}] Failed to start SSH: {e}")
            if not reconnect:
                break
            continue

        try:
            index = child.expect([r"Welcome to Ubuntu", pexpect.EOF, pexpect.TIMEOUT], timeout=120)
            if index == 0:
                if on_load and on_load.lower() != "none":
                    print(f"\n[{cfg['name']}] Running on-load command: {on_load}")
                    child.sendline(on_load)
        except pexpect.EOF:
            pass
        except pexpect.TIMEOUT:
            print(f"\n[{cfg['name']}] Welcome banner not detected within timeout; continuing anyway.")

        try:
            child.interact()
            exit_code = child.exitstatus
            print(f"\n[{cfg['name']}] Connection closed (exit code: {exit_code})")
        except pexpect.EOF:
            print(f"\n[{cfg['name']}] Connection closed by remote host.")
        except pexpect.TIMEOUT:
            print(f"\n[{cfg['name']}] Connection timed out.")

        if not reconnect:
            break

    return True


def _monitor_stream(process, cfg, state):
    welcome_marker = "Welcome to Ubuntu"
    buffer = ""

    while True:
        if process.poll() is not None:
            state["disconnected"] = True
            break
        try:
            char = process.stdout.read(1)
            if not char:
                continue
            buffer += char
            sys.stdout.write(char)
            sys.stdout.flush()
            if welcome_marker in buffer:
                state["detected"] = True
                buffer = ""
            if len(buffer) > 100:
                buffer = buffer[-100:]
        except (OSError, ValueError):
            state["disconnected"] = True
            break


def run_config_streaming(cfg):
    attempt = 0
    max_delay = 60
    codespace = cfg["codespace"]
    on_load = cfg["on_load_command"]
    reconnect = cfg["reconnect"]
    keep_interactive = cfg["keep_interactive"]

    while True:
        attempt += 1
        if attempt > 1:
            delay = min(2 ** (attempt - 1), max_delay)
            print(f"\n[{cfg['name']}] Reconnecting in {delay} seconds...")
            time.sleep(delay)

        print(f"\n[{cfg['name']}] Connecting to codespace: {codespace}")

        cmd = ["gh", "codespace", "ssh", "-c", codespace]
        if keep_interactive:
            cmd.extend(["--", "-t"])

        try:
            process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                bufsize=0,
                universal_newlines=True,
            )
        except Exception as e:
            print(f"[{cfg['name']}] Failed to start SSH: {e}")
            if not reconnect:
                break
            continue

        state = {"disconnected": False, "detected": False}
        thread = threading.Thread(target=_monitor_stream, args=(process, cfg, state), daemon=True)
        thread.start()

        while not state["disconnected"]:
            if state["detected"]:
                if on_load and on_load.lower() != "none":
                    print(f"\n[{cfg['name']}] Running on-load command: {on_load}")
                    process.stdin.write(on_load + "\n")
                    process.stdin.flush()
                state["detected"] = False
            if process.poll() is not None:
                state["disconnected"] = True
                break
            time.sleep(0.1)

        exit_code = process.poll()
        print(f"\n[{cfg['name']}] Connection closed (exit code: {exit_code})")

        if not reconnect:
            break


def run_keep_active(cfg):
    attempt = 0
    max_delay = 60
    codespace = cfg["codespace"]
    reconnect = cfg["reconnect"]
    interval = KEEP_ACTIVE_INTERVAL
    grace = 30

    while True:
        attempt += 1
        if attempt > 1:
            delay = min(2 ** (attempt - 1), max_delay)
            print(f"\n[{cfg['name']}] keep-active: reconnecting in {delay} seconds...")
            time.sleep(delay)

        print(f"\n[{cfg['name']}] keep-active session connecting: {codespace}")

        cmd = ["gh", "codespace", "ssh", "-c", codespace, "--", "-t"]
        try:
            process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                bufsize=0,
                universal_newlines=True,
            )
        except Exception as e:
            print(f"[{cfg['name']}] keep-active: failed to start SSH: {e}")
            if not reconnect:
                break
            continue

        state = {"disconnected": False, "detected": False}
        thread = threading.Thread(target=_monitor_stream, args=(process, cfg, state), daemon=True)
        thread.start()

        started = False
        last_whoami = time.time()
        connected_at = time.time()

        while not state["disconnected"]:
            now = time.time()
            if not started and (state["detected"] or now - connected_at >= grace):
                started = True
                last_whoami = now
            if started and now - last_whoami >= interval:
                if process.poll() is None:
                    print(f"\n[{cfg['name']}] keep-active: sending 'whoami'")
                    process.stdin.write("whoami\n")
                    process.stdin.flush()
                last_whoami = now
            if process.poll() is not None:
                state["disconnected"] = True
                break
            time.sleep(0.2)

        print(f"\n[{cfg['name']}] keep-active session closed.")

        if not reconnect:
            break


def run_config(cfg):
    if cfg["keep_active"]:
        print(f"\n[{cfg['name']}] keep-active enabled: sending 'whoami' every {KEEP_ACTIVE_INTERVAL}s")
        t = threading.Thread(target=run_keep_active, args=(cfg,), daemon=True)
        t.start()
    if run_session_pexpect(cfg):
        return
    print("pexpect not available; using streaming fallback.")
    run_config_streaming(cfg)


def list_configs():
    configs = sorted(SCRIPT_DIR.glob("*.json"))
    if not configs:
        print("No configs found.")
        return
    for path in configs:
        print(path.stem)


def run_all():
    configs = sorted(SCRIPT_DIR.glob("*.json"))
    if not configs:
        print("No configs found. Create one first: run with no arguments.")
        return
    threads = []
    for path in configs:
        cfg = load_config(path.stem)
        t = threading.Thread(target=run_config, args=(cfg,), daemon=True)
        t.start()
        threads.append(t)
    print(f"Started {len(threads)} config(s). Press Ctrl+C to stop all.")
    try:
        for t in threads:
            t.join()
    except KeyboardInterrupt:
        print("\nStopped.")


def main():
    args = sys.argv[1:]

    if not args:
        create_config()
    elif args[0] in ("--all", "-a"):
        run_all()
    elif args[0] in ("--list", "-l"):
        list_configs()
    else:
        name = args[0].replace(".json", "")
        cfg = load_config(name)
        if cfg is None:
            print(f"Config '{name}' not found.")
            print("Available configs:")
            list_configs()
            return 1
        run_config(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
