"""Same-layout thin receive console, with the server as sole state owner."""
import asyncio
import importlib.util
import time
from pathlib import Path
from aiohttp import web

APP = Path(__file__).resolve().parents[2]
CW_MODES = ('cw_deepcw','cw_deepcw_multi')

def register_console(app,capture,radio,receiver,decoder,device,allow_tune):
    control_lock=asyncio.Lock()
    ui_build=int((APP/'ssb/interface/interface.html').stat().st_mtime)
    selected=dict(mode='cw_deepcw_multi',wpm=15.,lo=None,hi=None)

    def json(data):return web.json_response(data)
    def error(message,status=400):return web.json_response({'error':str(message)},status=status)

    async def page(request):
        html=(APP/'ssb/interface/interface.html').read_text()
        html=html.replace('</head>','<script src="/thin_client.js"></script></head>',1)
        return web.Response(text=html.replace('__UI_BUILD__',str(ui_build)),content_type='text/html')

    assets={'/thin_client.js':Path(__file__).with_name('web')/'thin_client.js',
            '/digital_ui.js':APP/'ssb/digital/digital_ui.js',
            '/solar_comb.js':APP/'ssb/interference/solar_comb.js',
            '/furnace_comb.js':APP/'ssb/interference/furnace_comb.js'}
    async def asset(request):return web.FileResponse(assets[request.path])

    def snapshot():
        c=receiver.snapshot();p=c['params'];l=receiver.legacy
        d=capture.display.snapshot();o=l.output_meter or {};r=radio.state()
        def db(x):return f'{x:.1f} dBFS' if x is not None else '— dBFS'
        status='Server receiver active' if capture.running else 'Server receiver stopped'
        if capture.worker and capture.worker.error:status='DSP error: '+capture.worker.error
        text=''.join(str(e.get('text','')) for e in decoder.text_since(0))[-15000:] if decoder else ''
        if decoder and decoder.mode=='cw_deepcw_multi':
            text='\n'.join(f"{a['hz']} Hz: {a['text']}" for a in decoder.channels())[-15000:]
        notches=(l.tracker_status or {}).get('notches',[])
        if p['notch_manual']:notches=[dict(freq=p['notch_frequency'],width=p['notch_width'])]
        if p['adjacent_enable'] and p['enable_notch']:notches=notches+[dict(freq=p['adjacent_frequency'],width=p['adjacent_width'])]
        delay=l.delay_ms if c['signal_mode']=='ssb' else (0 if l.engine=='front' else l.delay_ms)
        return dict(ts=int(time.time()*1000),playing=capture.running,source='usb',engine=c['engine'],
                    params=p,appMode=c['signal_mode'],rigHz=r['hz'],status=status,
                    band=dict(low=p['band_low'],high=p['band_high'],order=p['band_order'],centre=(p['band_low']+p['band_high'])/2,bandpass=p['enable_bandpass']),
                    controls=dict(blanker=p['enable_blanker'],notch=p['enable_notch'],nr=p['enable_nr'],bandpass=p['enable_bandpass'],
                                  solar=c['solar'],furnace=c['furnace'],gate=p['enable_gate'],chain=p['chain_enabled'],
                                  mode='contest' if c['mode']=='contest' else 'casual',level=c['level']),
                    meter=dict(demod=db(d.get('input_db')),speaker=db(d.get('output_db')),snr='—'),
                    raw=d.get('raw',[]),proc=d.get('proc',[]),rawStep=d.get('rawStep',3500/159),procStep=d.get('procStep',3500/159),
                    notches=notches,notch=p['enable_notch'],
                    delay=dict(text=f'{delay:.0f} ms DSP',title='Nominal server DSP delay only; acquisition and client playback are additional.'),
                    digital=dict(mode=selected['mode'],text=text,status=decoder.status if decoder else 'Unavailable',
                                 tools='Server DeepCW single/multi · external modems not yet connected',tx=False),
                    voice=dict(ptt=False,vox=False,error='Transmit is disabled in the receive migration.'),
                    thin=dict(generation=c['generation'],capture_profile=capture.profile.mode,mode=c['mode'],
                              input=receiver.mode,sideband=capture.sideband.state() if capture.sideband else None,
                              wet=c['wet'],artifact=c['artifact'],input_guard=c['input_guard'],output=o,tracker=l.tracker_status,
                              model_buffer=l.config.get('dpdf_buffer_ms'),model_packet=l.config.get('dpdf_packet_ms')))

    async def state(request):return json(dict(host_connected=True,ui_build=ui_build,state=snapshot()))
    async def version(request):
        from ssb import config
        return json(dict(version=config.APP_VERSION,**config.release_info(),app_directory=str(APP),
                         ui_build=ui_build,thin=True,lan=False))
    async def status(request):return json(dict(recording=dict(active=False,peak=0,elapsed=0),busy=False))
    async def neural(request):
        from ssb.suppression.neural.neural_stream import DPDF_SSB_MODEL
        path=Path(receiver.base.get('dpdf_path',DPDF_SSB_MODEL)).expanduser()
        return json(dict(engines=dict(dpdfnet=dict(installed=path.is_file() and importlib.util.find_spec('dpdfnet') is not None))))
    async def devices(request):return json(dict(devices=[dict(id=device,name='Server-selected input')]))
    async def owner(request):return json(dict(owner='civ'))
    async def rig(request):return json(radio.state())
    async def tune(request):
        if not allow_tune:return error('CAT writes disabled',403)
        try:
            b=await request.json();hz=b['hz']
            if type(hz) is not int or not 30000<=hz<=74800000:raise ValueError('Invalid frequency')
            r=await radio.tune(hz)
            return json(r) if r['ok'] else error('CAT tune failed',502)
        except (ValueError,KeyError,TypeError,RuntimeError) as exc:return error(exc)
    async def scope(request):
        s=radio.scope()
        return json(dict(s or {},available=bool(s and s.get('ok') and s.get('points'))))
    async def meter(request):return json({})
    async def no_tx(request):return json(dict(available=False,ptt=False,vox=False,error='Transmit disabled in thin receive console'))
    async def unsupported(request):return error('This function is not migrated; use the 4.6.00 legacy application.',409)
    async def ok(request):return json(dict(ok=True))
    async def digital_status(request):
        from ssb.digital.digital import MODE_LABELS,decoder_for
        return json(dict(modes=[dict(id=m,label=MODE_LABELS[m],decoder=decoder_for(m)) for m in CW_MODES],
                         tools={},fldigi=dict(available=False),ptt=dict(available=False),tx=dict(active=False,error='Receive only'),
                         channels=decoder.channels() if decoder else [],session=dict(mode=selected['mode'],status=decoder.status if decoder else 'stopped')))
    async def digital_text(request):
        try:since=int(request.query.get('since',0))
        except ValueError:return error('Invalid text cursor')
        return json(dict(entries=decoder.text_since(since),seq=decoder.seq))
    async def start_decoder(cmd):
        mode=cmd.get('mode',selected['mode'])
        if mode not in CW_MODES:raise ValueError('Only server DeepCW single/multi is available')
        wpm=float(cmd.get('wpm',selected['wpm']))
        if not 5<=wpm<=60:raise ValueError('WPM out of range')
        lo,hi=cmd.get('lo'),cmd.get('hi')
        if lo is not None and hi is not None and not 40<=float(lo)<float(hi)<=3900:raise ValueError('Invalid decoder band')
        await asyncio.to_thread(decoder.stop)
        await asyncio.to_thread(decoder.start_stream,mode,700.,wpm,lo,hi,queue_blocks=128)
        selected.update(mode=mode,wpm=wpm,lo=lo,hi=hi)

    async def command(request):
        try:
            cmd=await request.json()
            if not isinstance(cmd,dict):raise ValueError('Expected command object')
            async with control_lock:
                typ=cmd.get('type')
                if typ=='sideband':
                    if capture.sideband is None:raise ValueError('Server input is AF')
                    capture.sideband.configure(cmd.get('value'))
                elif typ=='app_mode':
                    await asyncio.to_thread(receiver.command,cmd)
                    if cmd.get('value')=='digital':await start_decoder(cmd)
                    else:await asyncio.to_thread(decoder.stop)
                elif typ=='digital_start':
                    if receiver.snapshot()['signal_mode']!='digital':raise ValueError('Select Digital mode first')
                    await start_decoder(cmd)
                elif typ=='digital_stop':await asyncio.to_thread(decoder.stop)
                elif typ=='digital_reset':
                    if receiver.snapshot()['signal_mode']!='digital':raise ValueError('Select Digital mode first')
                    await start_decoder(selected)
                elif typ=='tune':
                    if not allow_tune:raise ValueError('CAT writes disabled')
                    hz=radio.state()['hz']
                    if hz is None:raise ValueError('Radio frequency unavailable')
                    dest=round((hz+float(cmd['delta']))/100)*100
                    if not 30000<=dest<=74800000:raise ValueError('Invalid frequency')
                    if not (await radio.tune(dest))['ok']:raise RuntimeError('CAT tune failed')
                elif typ in ('transport','source'):
                    if typ=='source' and cmd.get('value')!='usb':raise ValueError('File playback is not migrated')
                    # Browser playback ownership is local. No capture start/stop from client.
                else:await asyncio.to_thread(receiver.command,cmd)
            return json(dict(ok=True,generation=receiver.generation))
        except (ValueError,KeyError,TypeError,RuntimeError,OSError,ImportError) as exc:return error(exc)

    app.add_routes([web.get('/console',page),*[web.get(k,asset) for k in assets],
                    web.get('/api/version',version),web.get('/api/remote/state',state),web.post('/api/remote/command',command),
                    web.get('/api/status',status),web.get('/api/neural/status',neural),web.get('/api/audio/devices',devices),
                    web.get('/api/radio/owner',owner),web.get('/api/rig',rig),web.post('/api/rig/set',tune),
                    web.get('/api/scope',scope),web.get('/api/rig/meter',meter),
                    web.get('/api/digital/status',digital_status),web.get('/api/digital/text',digital_text),
                    web.get('/api/voice/status',no_tx),web.post('/api/voice/stop',ok),
                    web.post('/api/app/heartbeat',ok),web.post('/api/client-error',ok),
                    web.post('/api/rig/ensure',ok),web.post('/api/scope/window',unsupported),
                    web.post('/api/rig/mode',unsupported),web.post('/api/digital/tx',unsupported),
                    web.post('/api/digital/ptt',unsupported),web.post('/api/voice/ptt',unsupported),
                    web.post('/api/voice/remote/start',unsupported)])
