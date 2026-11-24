#!/usr/bin/env python3
"""Exercise receive-stream reconnects and SSB/digital state changes."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request


async def exercise(base, seconds):
    from aiohttp import ClientSession, WSMsgType
    from ssb.radio_server.profiles import HEADER

    async with ClientSession() as session:
        async def get_state():
            async with session.get(base + "/v1/state", timeout=2) as response:
                response.raise_for_status()
                return await response.json()

        async def change_mode(mode):
            async with session.post(base + "/v1/signal-mode", json={"mode": mode}, timeout=2) as response:
                response.raise_for_status()
                requested = await response.json()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                state = await get_state()
                legacy = state.get("legacy_dsp") or {}
                if legacy.get("applied_signal_mode") == mode:
                    return {"request": requested, "state": state}
                await asyncio.sleep(.1)
            raise RuntimeError(f"DSP did not apply signal mode {mode}")

        async def stream_phase(label, mode, state_before):
            sockets = await asyncio.gather(
                session.ws_connect(base + "/v1/audio"),
                session.ws_connect(base + "/v1/listen"),
            )
            names = ("raw", "processed")
            counts = {name: {"packets": 0, "gaps": 0, "overflow_flags": 0, "last_seq": None}
                      for name in names}
            start = time.monotonic()
            try:
                while time.monotonic() - start < seconds:
                    for name, ws in zip(names, sockets):
                        try:
                            msg = await ws.receive(timeout=.1)
                        except asyncio.TimeoutError:
                            continue
                        if msg.type != WSMsgType.BINARY:
                            raise RuntimeError(f"{name} stream closed: {msg.type}")
                        seq, _, _, flags = HEADER.unpack_from(msg.data)
                        item = counts[name]
                        if item["last_seq"] is not None:
                            item["gaps"] += max(0, seq - item["last_seq"] - 1)
                        item["last_seq"] = seq
                        item["packets"] += 1
                        item["overflow_flags"] += bool(flags & 1)
            finally:
                await asyncio.gather(*(ws.close() for ws in sockets), return_exceptions=True)
            state_after = await get_state()
            return {"label": label, "requested_mode": mode,
                    "applied_mode_before": (state_before.get("legacy_dsp") or {}).get("applied_signal_mode"),
                    "streams": counts, "elapsed_s": round(time.monotonic() - start, 3),
                    "state_after": state_after}

        phases = []
        state = await get_state()
        phases.append(await stream_phase("initial_ssb", "ssb", state))
        await asyncio.sleep(1)
        digital = await change_mode("digital")
        phases.append(await stream_phase("digital", "digital", digital["state"]))
        await asyncio.sleep(1)
        ssb = await change_mode("ssb")
        phases.append(await stream_phase("reconnected_ssb", "ssb", ssb["state"]))
        final_state = await get_state()
        return {"tune_enabled": False, "ptt_enabled": False,
                "phase_seconds": seconds, "mode_changes": [digital["request"], ssb["request"]],
                "phases": phases, "final_state": final_state}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--input-device", type=int, required=True)
    parser.add_argument("--seconds-per-phase", type=int, default=10)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    # The runner is invoked from the repository root while the app package
    # lives below --app; the server subprocess itself uses that directory as
    # its working directory.
    sys.path.insert(0, str(args.app.resolve()))
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.pop("SSB_RADIO_TOKEN", None)
    command = [sys.executable, "-m", "ssb.radio_server.server", "--device", str(args.input_device),
               "--input", "if", "--carrier", "12000", "--sideband", "usb", "--mode", "contest",
               "--block", "256", "--legacy-dsp", "dpdfnet", "--dsp-settings", str(args.config.resolve())]
    log = (out / "server.log").open("w")
    server = subprocess.Popen(command, cwd=args.app.resolve(), env=env, stdout=log, stderr=subprocess.STDOUT)
    base = "http://127.0.0.1:8765"
    result = {"server_pid": server.pid, "server_command": command,
              "input_mode": "12kHz IF", "carrier_hz": 12000, "sideband": "usb"}
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if server.poll() is not None:
                raise RuntimeError(f"server exited with {server.returncode}")
            try:
                with urllib.request.urlopen(base + "/v1/state", timeout=1) as response:
                    state = json.load(response)
                break
            except Exception:
                time.sleep(.25)
        else:
            raise RuntimeError("server did not become ready")
        if state.get("audio", {}).get("receiver") != "if":
            raise RuntimeError("IF receiver is not active")
        if (state.get("legacy_dsp") or {}).get("model", {}).get("profile") != "dpdfnet8":
            raise RuntimeError("DPDFNet8 is not active")
        result["started_state"] = state
        result.update(asyncio.run(exercise(base, args.seconds_per_phase)))
    except Exception as exc:
        result["error"] = repr(exc)
        raise
    finally:
        if server.poll() is None:
            server.terminate()
        try:
            server.wait(timeout=8)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
        log.close()
        result["server_exit"] = server.returncode
        result["finished_local"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        (out / "recovery.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
