"""Déclencheur local de collecte SILLAGE IA.

Ne réentraîne pas M1–M3.
Ne promeut pas les candidats OFF/CAA en preuves RAG.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIR = ROOT / "automation"
CONFIG = DIR / "collection_config.json"
LOGS = DIR / "logs"
STATUS = DIR / "last_collection.json"
LOCK = DIR / "collection.lock"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def save_status(data):
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATUS.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    tmp.replace(STATUS)


def lock_file(handle):
    if os.name == "nt":
        import msvcrt
        handle.seek(0)
        if handle.read(1) == b"":
            handle.seek(0)
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(
            handle.fileno(),
            fcntl.LOCK_EX | fcntl.LOCK_NB
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()

    if not CONFIG.exists():
        raise SystemExit(
            "Configuration absente : " + str(CONFIG)
        )

    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    command = config.get("command", [])
    enabled = config.get("enabled", False)

    if args.check:
        print("===== SILLAGE COLLECTION =====")
        print("Configuration :", CONFIG)
        print("Active :", enabled)
        print("Commande :", command)
        print("Logs :", LOGS)
        print("Statut :", STATUS)
        print("Aucune collecte lancée.")
        return

    if not args.run:
        parser.error("Utiliser --check ou --run")

    if not enabled:
        raise SystemExit(
            "Collecte désactivée : enabled=false"
        )

    if (
        not isinstance(command, list)
        or not command
        or not all(isinstance(x, str) and x for x in command)
    ):
        raise SystemExit(
            "Commande invalide : liste d'arguments requise."
        )

    DIR.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)

    with LOCK.open("a+b") as handle:
        try:
            lock_file(handle)
        except (OSError, BlockingIOError):
            print("COLLECTION_ALREADY_RUNNING")
            return

        started = utc_now()
        run_id = datetime.now(timezone.utc).strftime(
            "%Y%m%dT%H%M%SZ"
        )
        log_path = LOGS / f"collection_{run_id}.log"

        state = {
            "status": "RUNNING",
            "started_utc": started,
            "command": command,
            "log": str(log_path)
        }
        save_status(state)

        try:
            with log_path.open("w", encoding="utf-8") as log:
                result = subprocess.run(
                    command,
                    cwd=ROOT,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    shell=False,
                    check=False,
                    timeout=7200
                )
            code = result.returncode
            error = None
        except subprocess.TimeoutExpired:
            code = -1
            error = "COLLECTION_TIMEOUT"
        except Exception as exc:
            code = -1
            error = f"{type(exc).__name__}: {exc}"

        state.update({
            "status": "SUCCESS" if code == 0 else "FAILED",
            "finished_utc": utc_now(),
            "exit_code": code,
            "error": error
        })
        save_status(state)
        print(json.dumps(
            state, ensure_ascii=False, indent=2
        ))

        if code != 0:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
