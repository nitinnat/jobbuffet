import http.client
import ipaddress
import socket
import ssl
from dataclasses import dataclass, field
from time import monotonic
from urllib.parse import urljoin, urlsplit

config = dict(redirects=5, seconds=12, limit=2 << 20, agent='jobbuffet-vet/1.0')


class Blocked(Exception):
    """A URL the server must not fetch: another scheme, a private, loopback, link-local or metadata address, or too
    many redirects."""


class TooLarge(Exception):
    pass


@dataclass
class Response:
    status: int
    url: str
    headers: dict
    body: bytes
    tls: dict = field(default_factory=dict)

    def text(self):
        return self.body.decode('utf-8', 'replace')


def public(address):
    ip = ipaddress.ip_address(address)
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def resolve(host, port):
    return [info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def target(url):
    """The scheme, host, port and one public address to connect to. Every address the name resolves to must be public,
    so a name that answers with a public and a private address is refused too."""
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        raise Blocked(f'only http(s) URLs: {url[:80]}')
    port = parts.port or (443 if parts.scheme == 'https' else 80)
    try:
        addresses = resolve(parts.hostname, port)
    except (socket.gaierror, UnicodeError) as error:
        raise ConnectionError(f'could not resolve {parts.hostname}') from error
    if not addresses or not all(public(address) for address in addresses):
        raise Blocked(f'{parts.hostname} resolves to a non-public address')
    return parts, port, addresses[0]


def connect(parts, port, address, seconds):
    """A connection to the checked address, so a second DNS answer cannot swap in another; TLS still verifies the name."""
    connection = http.client.HTTPConnection(address, port, timeout=seconds)
    if parts.scheme == 'https':
        context = ssl.create_default_context()
        raw = socket.create_connection((address, port), timeout=seconds)
        connection.sock = context.wrap_socket(raw, server_hostname=parts.hostname)
    return connection


def get(url, headers=None, limit=None, seconds=None):
    limit, deadline = limit or config['limit'], monotonic() + (seconds or config['seconds'])
    for _ in range(config['redirects'] + 1):
        parts, port, address = target(url)
        left = deadline - monotonic()
        if left <= 0:
            raise TimeoutError(url[:80])
        connection = connect(parts, port, address, left)
        try:
            tls = {}
            if parts.scheme == 'https':
                cert = connection.sock.getpeercert()
                tls = dict(version=connection.sock.version(), expires=cert.get('notAfter'),
                           issuer=dict(pair[0] for pair in cert.get('issuer', ())).get('organizationName'))
            path = (parts.path or '/') + (f'?{parts.query}' if parts.query else '')
            connection.request('GET', path, headers={'Host': parts.netloc.rsplit('@', 1)[-1], 'User-Agent': config['agent'],
                                                     'Accept-Encoding': 'identity', **(headers or {})})
            response = connection.getresponse()
            if response.status in (301, 302, 303, 307, 308) and response.getheader('Location'):
                url = urljoin(url, response.getheader('Location'))
                continue
            if int(response.getheader('Content-Length') or 0) > limit:
                raise TooLarge(url[:80])
            body = bytearray()
            while True:
                if (left := deadline - monotonic()) <= 0:
                    raise TimeoutError(url[:80])
                if connection.sock:
                    connection.sock.settimeout(left)
                if not (chunk := response.read(min(65536, limit + 1 - len(body)))):
                    break
                body += chunk
                if len(body) > limit:
                    raise TooLarge(url[:80])
            return Response(response.status, url, {name.lower(): value for name, value in response.getheaders()}, bytes(body), tls)
        finally:
            connection.close()
    raise Blocked('too many redirects')
