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
from .sideband import SidebandControl

def make_app(profile, device, serial, token="", allow_tune=False, receiver=None,
             digital_session=None, dsp_backlog_ms=None, auto_sideband=False, thin_ui=False):
    capture, radio = Capture(profile, receiver), Radio()
    digital_decoder = None
    sockets = set()
    lag_task = None
    mode_task = None
    mode_stop = asyncio.Event()

    if receiver is not None and not isinstance(receiver, Pipeline):
        receiver = Pipeline(receiver)
        capture.receiver = receiver
    if receiver is not None and receiver.mode=='if':
        capture.sideband=SidebandControl(receiver.receiver.side,auto_sideband)
    if receiver is not None:
        if digital_session is None:
            from ssb.digital.digital import DigitalSession
            digital_session = DigitalSession()
        digital_decoder = digital_session
        capture.digital_decoder = digital_decoder
    if getattr(receiver, "legacy", None):
        capture.worker = DSPWorker(capture, dsp_backlog_ms)
    app = web.Application(middlewares=[auth_middleware(token)], client_max_size=4096)
    register(app, token)
    if thin_ui:
        from .controlled_pipeline import ControlledPipeline
        from .display import DisplayMonitor
        from .console import register_console
        if not isinstance(receiver,ControlledPipeline):raise ValueError('Thin UI requires controlled receiver')
        capture.display=DisplayMonitor()
        register_console(app,capture,radio,receiver,digital_decoder,device,allow_tune)

    async def monitor_loop():
        loop = asyncio.get_running_loop()
        while True:
            due = loop.time() + .05
            await asyncio.sleep(.05)
            lag = max(0., (loop.time()-due)*1000)
            capture.loop_lag.observe(lag)
            capture.loop_lag_max_ms = max(capture.loop_lag_max_ms, lag)

    async def poll_sideband():
        try:
            reply=await radio.poll_mode()
            capture.sideband.observe(reply,None if reply else 'No fresh CI-V mode reply')
        except Exception as exc:
            capture.sideband.observe(None,str(exc))

    async def follow_sideband():
        while not mode_stop.is_set():
            try:await asyncio.wait_for(mode_stop.wait(),1.)
            except asyncio.TimeoutError:await poll_sideband()

    async def startup(app):
        nonlocal lag_task, mode_task
        try:
            await radio.start(serial)
            if capture.sideband and serial:
                await poll_sideband()
            if capture.worker: capture.worker.start()
            capture.start(device)
            lag_task = asyncio.create_task(monitor_loop())
            if capture.sideband and serial:mode_task=asyncio.create_task(follow_sideband())
        except BaseException:
            try:
                capture.stop()
            finally:
                if capture.worker: await capture.worker.stop()
                await radio.stop()
                if getattr(receiver, "legacy", None): receiver.close()
                if capture.display:capture.display.close()
                if digital_decoder is not None:
                    await asyncio.to_thread(digital_decoder.stop)
            raise

    async def shutdown(app):
        await asyncio.gather(*(ws.close() for ws in list(sockets)), return_exceptions=True)

    async def cleanup(app):
        try:
            capture.stop()
        finally:
            mode_stop.set()
            if mode_task is not None:await mode_task
            if lag_task is not None:
                lag_task.cancel()
                await asyncio.gather(lag_task, return_exceptions=True)
            if capture.worker: await capture.worker.stop()
            if digital_decoder is not None:
                await asyncio.to_thread(digital_decoder.stop)
            if getattr(receiver, "legacy", None): receiver.close()
            if capture.display:capture.display.close()
            await radio.stop()

    def digital_state():
        if digital_decoder is None:
            return None
        return dict(available=True, **digital_decoder.stream_state())

    async def state(request):
        return web.json_response({"audio": capture.state(), "radio": radio.state(),
                                  "filters": receiver.filters.settings if receiver else None,
                                  "legacy_dsp": dict(engine=receiver.legacy.engine, nominal_delay_ms=receiver.legacy.delay_ms, tracker=receiver.legacy.tracker_status, monitor=receiver.legacy.monitor, output=receiver.legacy.output_meter, vad=receiver.legacy.vad.state() if receiver.legacy.vad else None, qso=receiver.legacy.qso_bridge.worker.state() if getattr(receiver.legacy,'qso_bridge',None) else None, model=dict(profile=receiver.legacy.dpdf.profile,native_sr=receiver.legacy.dpdf.native_sr,startup_padding=receiver.legacy.dpdf.startup_padding,packet_ms=receiver.legacy.dpdf.packet_size//48,buffer_ms=receiver.legacy.config['dpdf_buffer_ms']) if receiver.legacy.dpdf else None, scheduler=receiver.legacy.schedule_state() if hasattr(receiver.legacy,'schedule_state') else None, active_notches=receiver.legacy.active_notches, signal_mode=receiver.legacy.signal_mode, applied_signal_mode=receiver.legacy.applied_signal_mode, analysis=receiver.legacy.analysis.state() if receiver.legacy.analysis else None) if getattr(receiver, "legacy", None) else None,
                                  "digital_decoder": digital_state(),
                                  "server_monotonic_ns": time.monotonic_ns()})

    async def configure_filters(request):
        if receiver is None:
            raise web.HTTPServiceUnavailable(text="AF receiver not configured")
        try:
            receiver.filters.configure(await request.json())
        except (ValueError, TypeError) as exc:
            raise web.HTTPBadRequest(text=str(exc))
        return web.json_response(receiver.filters.settings)

    async def configure_sideband(request):
        if capture.sideband is None:raise web.HTTPServiceUnavailable(text='IF receiver not configured')
        try:
            body=await request.json()
            capture.sideband.configure(body['mode'])
        except (ValueError,KeyError,TypeError):raise web.HTTPBadRequest(text='Expected auto, usb or lsb')
        return web.json_response(capture.sideband.state())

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

    async def digital_start(request):
        if digital_decoder is None:
            raise web.HTTPServiceUnavailable(text="AF receiver not configured")
        from ssb.digital.digital import DEEPCW_MODES
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError("Expected a JSON object")
            mode = body.get("mode", "cw_deepcw")
            if mode not in DEEPCW_MODES:
                raise ValueError("Only built-in DeepCW single/multi decode is available in this server")
            tone_hz = float(body.get("tone_hz", 700))
            wpm = float(body.get("wpm", 15))
            if not 100 <= tone_hz <= 3000 or not 5 <= wpm <= 60:
                raise ValueError("tone_hz must be 100–3000 and wpm 5–60")
        except (ValueError, TypeError, KeyError) as exc:
            raise web.HTTPBadRequest(text=str(exc) or "Invalid decoder settings")
        try:
            await asyncio.to_thread(digital_decoder.start_stream, mode, tone_hz,
                                    wpm, queue_blocks=128)
        except RuntimeError as exc:
            raise web.HTTPConflict(text=str(exc))
        except ValueError as exc:
            raise web.HTTPBadRequest(text=str(exc))
        return web.json_response(digital_state())

    async def digital_stop(request):
        if digital_decoder is None:
            raise web.HTTPServiceUnavailable(text="AF receiver not configured")
        await asyncio.to_thread(digital_decoder.stop)
        return web.json_response(digital_state())

    async def digital_text(request):
        if digital_decoder is None:
            raise web.HTTPServiceUnavailable(text="AF receiver not configured")
        try:
            since = int(request.query.get("since", "0"))
            if since < 0:
                raise ValueError
        except ValueError:
            raise web.HTTPBadRequest(text="since must be a nonnegative integer")
        return web.json_response({"entries": digital_decoder.text_since(since),
                                  "seq": digital_decoder.seq})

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
        kind = "processed" if processed else "raw"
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
                    capture.client_expired[kind] += 1
                    continue
                # Bound application-level stalls. TCP/OS buffers and the
                # receiving client still require separate measurement.
                sent_at = time.monotonic_ns()
                try:
                    await asyncio.wait_for(ws.send_bytes(packet), profile.max_queue_ms/1000)
                except asyncio.TimeoutError:
                    capture.send_timeouts[kind] += 1
                    break
                finally:
                    capture.send_time[kind].observe((time.monotonic_ns()-sent_at)/1e6)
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
    app.add_routes([web.get("/v1/state", state), web.post("/v1/tune", tune), web.post("/v1/filters", configure_filters), web.post("/v1/signal-mode", signal_mode), web.post("/v1/sideband", configure_sideband),
                    web.post("/v1/digital/start", digital_start), web.post("/v1/digital/stop", digital_stop), web.get("/v1/digital/text", digital_text),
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
    p.add_argument("--sideband", choices=("usb", "lsb"), default="usb", help="Manual sideband or fallback for auto")
    p.add_argument("--auto-sideband", action="store_true", help="Follow fresh USB/LSB CI-V mode replies; retain fallback when unknown")
    p.add_argument("--block", type=int, choices=(64, 128, 256, 512, 1024), help="Override capture block for tests")
    p.add_argument("--transport-age-ms", type=int, help="Bounded server delivery age, 5–200 ms; no fixed added buffer")
    p.add_argument("--dsp-backlog-ms", type=int, help="State-preserving DSP input age; >= transport age, <=250 ms")
    p.add_argument("--cert", help="Trusted HTTPS certificate chain (PEM)")
    p.add_argument("--key", help="HTTPS private key (PEM)")
    p.add_argument('--thin-ui', action='store_true', help='Serve existing-layout thin receive console at /console')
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
    if a.transport_age_ms is not None and not 5 <= a.transport_age_ms <= 200:
        p.error("--transport-age-ms must be 5–200")
    if a.block or a.transport_age_ms is not None:
        from dataclasses import replace
        block = a.block or profile.block
        age = a.transport_age_ms if a.transport_age_ms is not None else profile.max_queue_ms
        profile = replace(profile, block=block, max_queue_ms=age, queue_blocks=max(1, int(age*48/block)))
    if a.dsp_backlog_ms is not None and (not a.legacy_dsp or not profile.max_queue_ms <= a.dsp_backlog_ms <= 250):
        p.error("--dsp-backlog-ms requires legacy DSP and must cover transport age, at most 250 ms")
    if a.auto_sideband and (a.input!='if' or not a.serial):p.error('--auto-sideband requires IF and CI-V serial')
    receiver = None
    if a.input:
        from .dsp import Receiver
        receiver = Receiver(a.input, a.carrier, a.sideband)
    if a.thin_ui and not a.legacy_dsp:a.legacy_dsp='conventional'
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
        if a.thin_ui:
            from .controlled_pipeline import ControlledPipeline
            receiver=ControlledPipeline(receiver,a.mode,a.legacy_dsp,config)
        else:receiver = LegacyPipeline(receiver, a.legacy_dsp, a.mode == "contest", config)
    elif a.dsp_settings: p.error("--dsp-settings requires --legacy-dsp")
    web.run_app(make_app(profile, a.device, a.serial, token, a.allow_tune, receiver,
                         dsp_backlog_ms=a.dsp_backlog_ms, auto_sideband=a.auto_sideband,thin_ui=a.thin_ui),
                host=a.bind, port=a.port, ssl_context=tls, access_log=None)

if __name__ == "__main__":
    main()
