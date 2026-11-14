"""LAN access: the key link, address discovery and the self-signed certificate."""
from __future__ import annotations

import secrets
import socket
import ssl
import subprocess

from ssb import config

ACCESS_KEY = ''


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


def tls_context():
    """Self-signed certificate for the LAN listener, generated once."""
    cert = config.USER_DATA / 'tls-cert.pem'
    key = config.USER_DATA / 'tls-key.pem'
    if not (cert.is_file() and key.is_file()):
        host = socket.gethostname()
        san = ['DNS:localhost', f'DNS:{host}'] + ([] if host.endswith('.local') else [f'DNS:{host}.local'])
        san += [f'IP:{ip}' for ip in ['127.0.0.1'] + lan_addresses()]
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                        '-keyout', str(key), '-out', str(cert), '-days', '3650',
                        '-subj', '/CN=SSB Speech Lab',
                        '-addext', 'subjectAltName=' + ','.join(san)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(cert), str(key))
    return ctx
