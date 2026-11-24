"""Headless experimental server: python -m ssb.radio_server.server."""
import argparse
import asyncio
import ssl
import os
import time
from aiohttp import web
from .capture import Capture
from .profiles import PROFILES
from .radio import Radio
from .browser import auth_middleware, register
from .filters import Pipeline
from .dsp_worker import DSPWorker

def make_app(profile, device, serial, token="", allow_tune=False, receiver=None):
    capture, radio = Capture(profile, receiver), Radio()
    sockets = set()

    if receiver is not None and not isinstance(receiver, Pipeline):
        receiver = Pipeline(receiver)
        capture.receiver = receiver
    if getattr(receiver, "legacy", None):
        capture.worker = DSPWorker(capture)
    app = web.Application(middlewares=[auth_middleware(token)], client_max_size=4096)
    register(app, token)

    async def startup(app):
        try:
            await radio.start(serial)
            capture.start(device)
            if capture.worker: capture.worker.start()
        except BaseException:
            try:
                capture.stop()
            finally:
                await radio.stop()
                if getattr(receiver, "legacy", None): receiver.close()
            raise

    async def shutdown(app):
        await asyncio.gather(*(ws.close() for ws in list(sockets)), return_exceptions=True)

    async def cleanup(app):
        try:
            capture.stop()
        finally:
            if capture.worker: await capture.worker.stop()
            if getattr(receiver, "legacy", None): receiver.close()
            await radio.stop()

    async def state(request):
        return web.json_response({"audio": capture.state(), "radio": radio.state(),
                                  "filters": receiver.filters.settings if receiver else None,
                                  "legacy_dsp": dict(engine=receiver.legacy.engine, nominal_delay_ms=receiver.legacy.delay_ms, tracker=receiver.legacy.tracker_status, monitor=receiver.legacy.monitor, output=receiver.legacy.output_meter, vad=receiver.legacy.vad.state() if receiver.legacy.vad else None, model=dict(profile=receiver.legacy.dpdf.profile,native_sr=receiver.legacy.dpdf.native_sr,startup_padding=receiver.legacy.dpdf.startup_padding,packet_ms=receiver.legacy.dpdf.packet_size//48,buffer_ms=receiver.legacy.config['dpdf_buffer_ms']) if receiver.legacy.dpdf else None, scheduler=receiver.legacy.schedule_state() if hasattr(receiver.legacy,'schedule_state') else None, active_notches=receiver.legacy.active_notches, signal_mode=receiver.legacy.signal_mode, applied_signal_mode=receiver.legacy.applied_signal_mode, analysis=receiver.legacy.analysis.state() if receiver.legacy.analysis else None) if getattr(receiver, "legacy", None) else None,
                                  "server_monotonic_ns": time.monotonic_ns()})

    async def configure_filters(request):
        if receiver is None:
            raise web.HTTPServiceUnavailable(text="AF receiver not configured")
        try:
            receiver.filters.configure(await request.json())
        except (ValueError, TypeError) as exc:
            raise web.HTTPBadRequest(text=str(exc))
        return web.json_response(receiver.filters.settings)

    async def signal_mode(request):
        if not getattr(receiver, "legacy", None):
            raise web.HTTPServiceUnavailable(text="Legacy DSP not configured")
        try:
            body = await request.json()
            receiver.legacy.set_signal_mode(body["mode"])
        except (ValueError, KeyError, TypeError):
            raise web.HTTPBadRequest(text="Expected mode ssb or digital")
        return web.json_response({"requested": receiver.legacy.signal_mode,
                                  "applied": receiver.legacy.applied_signal_mode})

    async def tune(request):
        if not allow_tune:
            raise web.HTTPForbidden(text="CAT writes disabled")
        try:
            body = await request.json()
            hz = body["hz"]
            if type(hz) is not int or not 30000 <= hz <= 74800000:
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            raise web.HTTPBadRequest(text="Expected integer hz in supported receive range")
        try:
            result = await radio.tune(hz)
        except RuntimeError as exc:
            raise web.HTTPServiceUnavailable(text=str(exc))
        return web.json_response(result, status=200 if result["ok"] else 502)

    async def read_until_close(ws):
        async for _ in ws:
            pass

    async def audio(request):
        processed = request.path == "/v1/listen"
        if processed and receiver is None:
            raise web.HTTPServiceUnavailable(text="AF receiver not configured")
        ws = web.WebSocketResponse(compress=False)
        await ws.prepare(request)
        sockets.add(ws)
        reader = asyncio.create_task(read_until_close(ws))
        q = capture.subscribe(processed)
        try:
            while not reader.done() and not ws.closed and request.transport and not request.transport.is_closing():
                if processed and capture.worker and capture.worker.error: break
                try:
                    packet, at = await asyncio.wait_for(q.get(), 0.5)
                except asyncio.TimeoutError:
                    continue
                if (time.monotonic_ns() - at)/1e6 > profile.max_queue_ms:
                    capture.expired += 1
                    continue
                # Bound application-level stalls. TCP/OS buffers and the
                # receiving client still require separate measurement.
                try:
                    await asyncio.wait_for(ws.send_bytes(packet), profile.max_queue_ms/1000)
                except asyncio.TimeoutError:
                    break
        except (ConnectionError, RuntimeError):
            pass
        finally:
            capture.unsubscribe(q)
            sockets.discard(ws)
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
            await ws.close()
        return ws

    async def scope(request):
        ws = web.WebSocketResponse(compress=False)
        await ws.prepare(request)
        sockets.add(ws)
        reader = asyncio.create_task(read_until_close(ws))
        last = None
        try:
            while not reader.done() and not ws.closed and request.transport and not request.transport.is_closing():
                data = radio.scope()
                key = (data.get("updated"), data.get("ok")) if data else None
                if data is not None and key != last:
                    await asyncio.wait_for(ws.send_json(data), 0.25)
                    last = key
                await asyncio.sleep(0.01)
        except (ConnectionError, RuntimeError, asyncio.TimeoutError):
            pass
        finally:
            sockets.discard(ws)
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
            await ws.close()
        return ws

    app.on_startup.append(startup)
    app.on_shutdown.append(shutdown)
    app.on_cleanup.append(cleanup)
    app.add_routes([web.get("/v1/state", state), web.post("/v1/tune", tune), web.post("/v1/filters", configure_filters), web.post("/v1/signal-mode", signal_mode),
                    web.get("/v1/audio", audio), web.get("/v1/listen", audio), web.get("/v1/scope", scope)])
    return app

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--list-devices", action="store_true")
    p.add_argument("--device", type=int, help="explicit USB audio input index")
    p.add_argument("--serial", help="explicit CI-V serial path; omit for audio only")
    p.add_argument("--mode", choices=PROFILES, default="contest")
    p.add_argument("--bind", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--allow-tune", action="store_true")
    p.add_argument("--input", choices=("af", "if"), help="Enable headless AF listening; explicit radio USB output mode")
    p.add_argument("--carrier", type=float, default=12000)
    p.add_argument("--sideband", choices=("usb", "lsb"), default="usb")
    p.add_argument("--block", type=int, choices=(64, 128, 256, 512, 1024), help="Override capture block for tests")
    p.add_argument("--cert", help="Trusted HTTPS certificate chain (PEM)")
    p.add_argument("--key", help="HTTPS private key (PEM)")
    p.add_argument("--legacy-dsp", choices=("front", "conventional", "dpdfnet"))
    p.add_argument("--dsp-settings", help="Local JSON file with worklet params/notches")
    a = p.parse_args()
    if a.list_devices:
        import sounddevice as sd
        print(sd.query_devices())
        return
    if a.device is None:
        p.error("--device is required; select the radio USB codec explicitly")
    token = os.environ.get("SSB_RADIO_TOKEN", "")
    if a.bind not in ("127.0.0.1", "::1") and len(token) < 24:
        p.error("LAN binding requires SSB_RADIO_TOKEN (at least 24 characters)")
    if bool(a.cert) != bool(a.key):
        p.error("--cert and --key must be supplied together")
    tls = None
    if a.cert:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(a.cert, a.key)
    profile = PROFILES[a.mode]
    if a.block:
        from dataclasses import replace
        profile = replace(profile, block=a.block, queue_blocks=max(1, int(profile.max_queue_ms*48/a.block)))
    receiver = None
    if a.input:
        from .dsp import Receiver
        receiver = Receiver(a.input, a.carrier, a.sideband)
    if a.legacy_dsp:
        if receiver is None: p.error("--legacy-dsp requires --input")
        import json
        from .legacy import LegacyPipeline
        config = {}
        if a.dsp_settings:
            with open(a.dsp_settings) as f: config = json.load(f)
        if a.legacy_dsp=="dpdfnet":
            from .dpdf import validate_schedule
            try: validate_schedule(config, a.mode=="contest", profile.block)
            except ValueError as exc: p.error(str(exc))
        receiver = LegacyPipeline(receiver, a.legacy_dsp, a.mode == "contest", config)
    elif a.dsp_settings: p.error("--dsp-settings requires --legacy-dsp")
    web.run_app(make_app(profile, a.device, a.serial, token, a.allow_tune, receiver),
                host=a.bind, port=a.port, ssl_context=tls, access_log=None)

if __name__ == "__main__":
    main()
