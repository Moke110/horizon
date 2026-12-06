"""Fetch bounded public HTTPS documents with a pinned address."""
import http.client
import ipaddress
import socket
import ssl
from urllib.parse import parse_qsl,urlsplit,urlunsplit


def public_address(url):
    parts = urlsplit(url)
    if (len(url.encode('utf-8')) > 4096 or parts.scheme != 'https' or not parts.hostname or parts.username
            or parts.password or parts.port not in (None, 443) or parts.fragment):
        raise ValueError('invalid_public_https_url')
    confidential = {"key","api_key","apikey","token","access_token","signature","password","authorization","sig"}
    if any(name.casefold() in confidential or name.casefold().startswith(("x-amz-", "x-goog-"))
           for name, _ in parse_qsl(parts.query, keep_blank_values=True)):
        raise ValueError("credential_bearing_url")
    return parts


def fetch_public(url, headers, *, byte_limit=2*1024*1024, timeout=12, headers_only=False):
    parts = public_address(url)
    addresses = socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError('nonpublic_address')
    family, kind, protocol, _, destination = addresses[0]
    with socket.socket(family, kind, protocol) as stream:
        stream.settimeout(timeout)
        stream.connect(destination)
        with ssl.create_default_context().wrap_socket(stream, server_hostname=parts.hostname) as secure:
            connection = http.client.HTTPSConnection(parts.hostname, timeout=timeout)
            connection.sock = secure
            try:
                connection.request('GET', urlunsplit(('', '', parts.path or '/', parts.query,'')),
                                   headers={'User-Agent':'Horizon/1.0 feed discovery', **headers})
                response = connection.getresponse()
                body = b'' if headers_only else response.read(byte_limit+1)
                if len(body) > byte_limit:
                    raise ValueError('response_too_large')
                return response.status, dict(response.getheaders()), body
            finally:
                connection.close()
