"""Show a tour on a headset in the same Wi-Fi. VR needs a secure address, so this makes a temporary certificate.

Only the one tour file is served, only while the program runs. Anyone on the same network can open it meanwhile.
"""
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class ServeError(Exception):
    pass


def address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(('192.0.2.1', 9))                    # sends nothing, only finds this computer's own address
            return s.getsockname()[0]
        except OSError:
            return '127.0.0.1'


class Show:
    """One page at a secure address of this computer. The page can be replaced while it is shown."""

    def __init__(self, body, ports=(8443,)):
        if not shutil.which('openssl'):
            raise ServeError('openssl was not found, so the secure address could not be made')
        self.body, self.visits, self.ip = body, 0, address()
        if self.ip == '127.0.0.1':
            raise ServeError('This computer is not connected to a network. Connect it to the same Wi-Fi as the headset first')
        with tempfile.TemporaryDirectory() as d:
            key, crt = Path(d) / 'key.pem', Path(d) / 'crt.pem'
            try:
                subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '7', '-subj', '/CN=Floor plan tour', '-addext', f'subjectAltName=IP:{self.ip}', '-keyout', key, '-out', crt], check=True, capture_output=True)
            except (OSError, subprocess.CalledProcessError):
                raise ServeError('openssl could not make the certificate for the secure address')
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(crt, key)
        show = self

        class Page(BaseHTTPRequestHandler):
            timeout = 20

            def do_GET(self):
                here = self.path.split('?')[0] == '/'
                body = show.body if here else b'Not found'
                show.visits += here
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

            def finish_request(self, request, client):     # the handshake happens here, so a slow visitor blocks nobody
                request.settimeout(20)
                try:
                    with tls.wrap_socket(request, server_side=True) as secure:
                        super().finish_request(secure, client)
                except (ssl.SSLError, OSError):
                    pass                                   # a browser that has not accepted the certificate yet
        for port in ports:
            try:
                self.server = Server(('0.0.0.0', port), Page)
                break
            except OSError as e:
                wrong = e
        else:
            raise ServeError(f'Port {ports[0]} is not free: {wrong}')
        self.url = f'https://{self.ip}:{self.server.server_port}'

    def start(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def run(page, port=8443):
    try:
        show = Show(page.read_bytes(), (port,))
    except ServeError as e:
        sys.exit(str(e))
    print(f"""
On the headset, in the same Wi-Fi, open the browser and go to:

    {show.url}

It warns about the certificate because it was made on this computer: choose Advanced, then Proceed.
Press "View in VR". Press Ctrl+C here to stop.""", flush=True)
    try:
        show.server.serve_forever()
    except KeyboardInterrupt:
        print('Stopped')
    finally:
        show.server.server_close()
