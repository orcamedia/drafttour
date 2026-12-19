"""Show a tour on a headset in the same Wi-Fi. VR needs a secure address, so this makes a temporary certificate.

Only the one tour file is served, only while the program runs. Anyone on the same network can open it meanwhile.
"""
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(('192.0.2.1', 9))                    # sends nothing, only finds this computer's own address
            return s.getsockname()[0]
        except OSError:
            return '127.0.0.1'


def run(page, port=8443):
    if not shutil.which('openssl'):
        sys.exit('openssl was not found, so the secure address could not be made')
    ip = address()

    class Page(BaseHTTPRequestHandler):
        timeout = 20

        def do_GET(self):
            here = self.path.split('?')[0] == '/'
            body = page.read_bytes() if here else b'Not found'
            self.send_response(200 if here else 404)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def finish_request(self, request, client):         # the handshake happens here, so a slow visitor blocks nobody
            request.settimeout(20)
            try:
                super().finish_request(tls.wrap_socket(request, server_side=True), client)
            except (ssl.SSLError, OSError):
                pass                                       # a browser that has not accepted the certificate yet
    with tempfile.TemporaryDirectory() as d:
        key, crt = Path(d) / 'key.pem', Path(d) / 'crt.pem'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '7', '-subj', '/CN=Floor plan tour', '-addext', f'subjectAltName=IP:{ip}', '-keyout', key, '-out', crt], check=True, capture_output=True)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(crt, key)
    try:
        s = Server(('0.0.0.0', port), Page)
    except OSError as e:
        sys.exit(f'Port {port} is not free: {e}')
    print(f"""
On the headset, in the same Wi-Fi, open the browser and go to:

    https://{ip}:{port}

It warns about the certificate because it was made on this computer: choose Advanced, then Proceed.
Press "View in VR". Press Ctrl+C here to stop.""", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        print('Stopped')
    finally:
        s.server_close()
