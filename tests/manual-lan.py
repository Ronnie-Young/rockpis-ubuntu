"""End-to-end port sharing with a disposable account and a non-forwarding SOCKS fixture."""
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import socketserver
import subprocess
import sys
import threading

MARK = secrets.token_hex(16).encode()
DEST = "198.51.100.77"


class Fixture(socketserver.StreamRequestHandler):
    """Answer just one documentation IP and path. Never connect to any destination."""
    timeout = 8

    def handle(self):
        recv = self.rfile.read
        if recv(1) != b'\x05' or b'\0' not in recv(int.from_bytes(recv(1), 'big')):
            return
        self.wfile.write(b'\x05\x00')
        if recv(3) != b'\x05\x01\x00':
            return
        kind = recv(1)
        if kind == b'\x01':
            address = socket.inet_ntoa(recv(4))
        elif kind == b'\x03':
            address = recv(int.from_bytes(recv(1), 'big')).decode('ascii')
        else:
            return
        if address != DEST or recv(2) != b'\x00\x50':
            return
        self.wfile.write(b'\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x50')
        if not self.rfile.readline(2048).startswith(b'GET /probe HTTP/'):
            return
        for _ in range(64):
            if self.rfile.readline(2048) == b'\r\n':
                self.wfile.write(b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: '
                                 + str(len(MARK)).encode() + b'\r\n\r\n' + MARK)
                return


def api(verb, endpoint, payload=None, token=None):
    client = http.client.HTTPConnection('127.0.0.1', 2017, timeout=30)
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    try:
        data = json.dumps(payload) if payload is not None else None
        client.request(verb, '/api/' + endpoint, data, headers)
        response = client.getresponse()
        result = json.load(response)
        if response.status != 200 or result.get('code') != 'SUCCESS':
            raise RuntimeError(f"{verb} {endpoint}: HTTP {response.status}, {result.get('errorCode')}")
        return result.get('data')
    finally:
        client.close()


def exercise(port, peer):
    auth = api('POST', 'account', {'username': 'ciuser', 'password': secrets.token_urlsafe(24)})
    token = auth['token']
    api('PUT', 'setting', {'portSharing': True, 'transparent': 'close',
                           'dnsMode': 'off', 'inboundSniffing': 'disable', 'ipforward': False}, token)
    if not api('GET', 'setting', token=token)['setting']['portSharing']:
        raise RuntimeError('Port sharing setting was not saved')
    api('POST', 'import', {'kind': 'server', 'url': f'socks5://127.0.0.1:{port}#fixture'}, token)
    api('POST', 'connection', {'_type': 'server', 'id': 1, 'sub': 0, 'outbound': 'proxy'}, token)
    # v2.5.18 Connect starts the core. No direct route to DEST exists.
    for scheme, inbound in [('http', 20171), ('socks5', 20170)]:
        body = subprocess.check_output([
            'nsenter', '-t', peer, '-n', 'curl', '-q', '-fsS', '--noproxy', '',
            '--retry', '5', '--retry-connrefused', '--retry-delay', '1',
            '--max-time', '7', '--proxy', f'{scheme}://192.0.2.1:{inbound}',
            f'http://{DEST}/probe'], timeout=50)
        if body != MARK:
            raise RuntimeError(f'{scheme} proxy did not return the fixture nonce')
        print(f'PASS isolated LAN client via {scheme} port {inbound} and stock core', flush=True)


if __name__ == '__main__':
    if (len(sys.argv) != 2 or not sys.argv[1].isdigit() or os.getppid() != 1
            or Path('/proc/1/comm').read_text().strip() != 'bash'
            or os.stat('/proc/self/ns/net').st_ino == os.stat(f'/proc/{sys.argv[1]}/ns/net').st_ino):
        sys.exit('Use tests/manual-lan.sh inside the disposable CI namespace')
    with socketserver.ThreadingTCPServer(('127.0.0.1', 0), Fixture) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            exercise(server.server_address[1], sys.argv[1])
        finally:
            server.shutdown()
