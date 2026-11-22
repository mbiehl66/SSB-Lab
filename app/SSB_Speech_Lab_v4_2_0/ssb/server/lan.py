"""LAN access: the key link, address discovery and the self-signed certificate."""
from __future__ import annotations

import secrets
import socket
import ssl
import subprocess
import sys

from ssb import config

ACCESS_KEY = ''
LISTEN_PORT = 0
BONJOUR_NAME = ''


def access_key():
    """Stable random key for LAN requests; stored beside the app's settings."""
    global ACCESS_KEY
    if ACCESS_KEY:
        return ACCESS_KEY
    path = config.USER_DATA / 'access-key.txt'
    try:
        key = path.read_text().strip()
    except OSError:
        key = ''
    if not key:
        key = secrets.token_urlsafe(12)
        try:
            path.write_text(key + '\n')
            path.chmod(0o600)
        except OSError:
            pass
    ACCESS_KEY = key
    return key


def lan_addresses():
    """Best-effort list of this machine's LAN addresses for the printed links."""
    found = set()
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(('8.8.8.8', 80))
        found.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    return sorted(ip for ip in found if ip and not ip.startswith('127.'))


def local_hostname():
    """Stable Bonjour name for this Mac, so the LAN link survives DHCP changes."""
    global BONJOUR_NAME
    if BONJOUR_NAME:
        return BONJOUR_NAME
    name = ''
    if sys.platform == 'darwin':
        try:
            out = subprocess.run(['scutil', '--get', 'LocalHostName'], capture_output=True,
                                 text=True, timeout=2)
            name = out.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            name = ''
    if not name:
        name = socket.gethostname().split('.')[0]
    BONJOUR_NAME = name if name.endswith('.local') else name + '.local'
    return BONJOUR_NAME


def lan_hosts(addresses=None):
    """Numeric addresses first; Bonjour names can resolve to loopback on macOS."""
    return (lan_addresses() if addresses is None else addresses) + [local_hostname()]


def lan_urls(addresses=None):
    """Keyed URLs for the running LAN listener; empty when it is not up."""
    if not LISTEN_PORT:
        return []
    scheme = 'https' if config.TLS_ENABLED else 'http'
    key = access_key()
    return [f'{scheme}://{host}:{LISTEN_PORT}/?key={key}' for host in lan_hosts(addresses)]


def state():
    """Fields the interface uses to show or start LAN access."""
    addresses = lan_addresses()
    return {'lan': bool(LISTEN_PORT), 'tls': config.TLS_ENABLED,
            'lan_port': LISTEN_PORT or config.LAN_PORT,
            'lan_addresses': addresses, 'lan_urls': lan_urls(addresses)}


def tls_context():
    """Self-signed certificate for the LAN listener, generated once."""
    cert = config.USER_DATA / 'tls-cert.pem'
    key = config.USER_DATA / 'tls-key.pem'
    if not (cert.is_file() and key.is_file()):
        names = [socket.gethostname(), local_hostname()]
        san = ['DNS:localhost'] + [f'DNS:{host}' for host in dict.fromkeys(names) if host]
        san += [f'IP:{ip}' for ip in ['127.0.0.1'] + lan_addresses()]
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                        '-keyout', str(key), '-out', str(cert), '-days', '3650',
                        '-subj', '/CN=SSB Speech Lab',
                        '-addext', 'subjectAltName=' + ','.join(san)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(cert), str(key))
    return ctx
