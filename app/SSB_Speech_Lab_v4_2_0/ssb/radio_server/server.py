"""Headless experimental server: python -m ssb.radio_server.server."""
import argparse
import asyncio
import hmac
import os
import time
from aiohttp import web
from .capture import Capture
from .profiles import PROFILES
from .radio import Radio

def make_app(profile, device, serial, token="", allow_tune=False):
    capture, radio = Capture(profile), Radio()
    sockets = set()

    @web.middleware
    async def auth(request, handler):
        # Header-based auth; no query-string secrets. This prototype is HTTP
        # only and must never be exposed beyond a trusted private network.
        if token and not hmac.compare_digest(request.headers.get("Authorization", "").encode(),
                                               ("Bearer " + token).encode()):
            raise web.HTTPUnauthorized()
        return await handler(request)

    app = web.Application(middlewares=[auth], client_max_size=4096)

    async def startup(app):
        try:
            await radio.start(serial)
            capture.start(device)
        except BaseException:
            try:
                capture.stop()
            finally:
                await radio.stop()
            raise

    async def shutdown(app):
        await asyncio.gather(*(ws.close() for ws in list(sockets)), return_exceptions=True)

    async def cleanup(app):
        try:
            capture.stop()
        finally:
            await radio.stop()

    async def state(request):
        return web.json_response({"audio": capture.state(), "radio": radio.state(),
                                  "server_monotonic_ns": time.monotonic_ns()})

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

    async def audio(request):
        ws = web.WebSocketResponse(compress=False)
        await ws.prepare(request)
        sockets.add(ws)
        q = capture.subscribe()
        try:
            while not ws.closed and request.transport and not request.transport.is_closing():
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
            await ws.close()
        return ws

    async def scope(request):
        ws = web.WebSocketResponse(compress=False)
        await ws.prepare(request)
        sockets.add(ws)
        last = None
        try:
            while not ws.closed and request.transport and not request.transport.is_closing():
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
            await ws.close()
        return ws

    app.on_startup.append(startup)
    app.on_shutdown.append(shutdown)
    app.on_cleanup.append(cleanup)
    app.add_routes([web.get("/v1/state", state), web.post("/v1/tune", tune),
                    web.get("/v1/audio", audio), web.get("/v1/scope", scope)])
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
    web.run_app(make_app(PROFILES[a.mode], a.device, a.serial, token, a.allow_tune),
                host=a.bind, port=a.port, access_log=None)

if __name__ == "__main__":
    main()
