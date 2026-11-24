"""Reuse the existing IC-7300 transport without starting the legacy app."""
import asyncio
import time

class Radio:
    def __init__(self):
        self.driver = None
        self.commands = asyncio.Lock()

    async def start(self, path):
        if not path:
            return
        from ssb.radio.ic7300.civ import CIV
        self.driver = CIV()
        try:
            ok = await asyncio.to_thread(self.driver.start, path)
            if not ok or self.driver.path != path:
                raise RuntimeError("Could not open requested CI-V port: " + path)
        except BaseException:
            await self.stop()
            raise

    async def stop(self):
        if self.driver:
            await asyncio.to_thread(self.driver.close)
            self.driver = None

    def state(self):
        d = self.driver
        return {"connected": bool(d and d.available), "hz": d.vfo if d else None,
                "mode": d.mode if d else None, "error": d.error if d else None}

    def scope(self):
        if not self.driver:
            return None
        data = dict(self.driver.scope)
        updated = data.get("updated", 0)
        data["age_ms"] = (time.monotonic() - updated) * 1000 if updated else None
        return data

    async def tune(self, hz):
        if not self.driver or not self.driver.available:
            raise RuntimeError("CI-V not connected")
        async with self.commands:
            started = time.monotonic()
            ok = await asyncio.to_thread(self.driver.set_vfo, hz)
            return {"ok": bool(ok), "cat_ms": (time.monotonic()-started)*1000, **self.state()}
