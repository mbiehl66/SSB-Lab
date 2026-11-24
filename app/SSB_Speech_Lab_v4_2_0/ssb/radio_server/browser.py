"""Thin-client assets and same-origin, cookie-based browser authentication."""
import hashlib
import hmac
from pathlib import Path
from aiohttp import web

ASSETS = Path(__file__).with_name('web')
COOKIE = 'ssb_radio_session'
PUBLIC = {'/', '/client.js', '/player.js', '/adaptive_player.js', '/v1/login'}

def auth_middleware(token):
    key = hashlib.sha256(token.encode()).hexdigest() if token else ''
    @web.middleware
    async def auth(request, handler):
        origin = request.headers.get('Origin')
        if origin and origin != f'{request.scheme}://{request.host}':
            raise web.HTTPForbidden(text='Cross-origin request rejected')
        if request.path not in PUBLIC and token:
            header = request.headers.get('Authorization', '').encode()
            cookie = request.cookies.get(COOKIE, '').encode()
            if not (hmac.compare_digest(header, ('Bearer '+token).encode()) or
                    hmac.compare_digest(cookie, key.encode())):
                raise web.HTTPUnauthorized()
        response = await handler(request)
        if not response.prepared:
            response.headers['Cache-Control'] = 'no-store'
        return response
    return auth

def register(app, token):
    async def asset(request):
        name = {'/': 'index.html', '/client.js': 'client.js', '/player.js': 'player.js', '/adaptive_player.js': 'adaptive_player.js'}[request.path]
        return web.FileResponse(ASSETS/name, headers={'Cache-Control': 'no-store'})

    async def login(request):
        if token:
            if not request.secure and request.host.split(':')[0] not in ('localhost', '127.0.0.1'):
                raise web.HTTPForbidden(text='Browser login requires HTTPS')
            if not hmac.compare_digest(request.headers.get('Authorization', '').encode(), ('Bearer '+token).encode()):
                raise web.HTTPUnauthorized()
        response = web.json_response({'ok': True})
        if token:
            response.set_cookie(COOKIE, hashlib.sha256(token.encode()).hexdigest(),
                                httponly=True, secure=request.secure, samesite='Strict', path='/')
        return response
    app.add_routes([web.get('/', asset), web.get('/client.js', asset),
                    web.get('/player.js', asset), web.get('/adaptive_player.js', asset), web.post('/v1/login', login)])
