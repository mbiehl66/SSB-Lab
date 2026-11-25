"""Real Chromium smoke test with simulated hardware/decoder; no RF or model IO."""
import unittest
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import TestServer
from playwright.async_api import async_playwright
from test_thin_client_46 import Engine,DigitalStub
from ssb.radio_server.controlled_pipeline import ControlledPipeline
from ssb.radio_server.capture import Capture
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.profiles import PROFILES
from ssb.radio_server.server import make_app

class BrowserTest(unittest.IsolatedAsyncioTestCase):
    async def test_same_layout_and_no_browser_receiver(self):
        receiver=ControlledPipeline(Receiver('af'),'normal',factory=Engine)
        decoder=DigitalStub()
        with patch.object(Capture,'start',lambda self,device:setattr(self,'running',True)):
            server=TestServer(make_app(PROFILES['normal'],0,None,receiver=receiver,digital_session=decoder,thin_ui=True))
            served=[]
            @web.middleware
            async def track_assets(request, handler):
                served.append(request.path)
                return await handler(request)
            server.app.middlewares.append(track_assets)
            await server.start_server()
            try:
                async with async_playwright() as pw:
                    browser=await pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
                    try:
                        page=await browser.new_page()
                        errors=[];requests=[]
                        page.on('pageerror',lambda e:errors.append(str(e)))
                        page.on('request',lambda r:requests.append(r.url))
                        await page.goto(str(server.make_url('/console')))
                        await page.wait_for_function("window.SSB_THIN_CLIENT.ready() && document.getElementById('version-status').textContent.includes('thin client')")
                        await page.wait_for_function("remoteLastState && remoteLastState.thin")
                        await page.evaluate("remoteCommand({type:'band',low:350,high:2600})")
                        await page.wait_for_function("Number(document.getElementById('band_low').value)===350 && Number(document.getElementById('band_high').value)===2600")
                        await page.evaluate("remoteCommand({type:'app_mode',value:'digital',mode:'cw_deepcw_multi'})")
                        await page.wait_for_function("appMode==='digital'")
                        await page.evaluate("remoteCommand({type:'app_mode',value:'ssb'})")
                        await page.wait_for_function("appMode==='ssb'")
                        await page.click('#live-play')
                        await page.wait_for_function("document.getElementById('remote-listen').textContent==='Listening'")
                        self.assertTrue(await page.evaluate("!live.ctx && !live.node && !live.ifNode"))
                        self.assertIn('/adaptive_player.js',served,served)
                        self.assertFalse(any(any('/'+f in x for f in ['live_worklet.js','front_end_worklet.js','output_worklet.js','neural_worklet.js','if_demod_worklet.js']) for x in served),served)
                        self.assertEqual(errors,[])
                    finally:await browser.close()
            finally:await server.close()

if __name__=='__main__':unittest.main()
