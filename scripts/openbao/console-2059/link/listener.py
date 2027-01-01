"""Single loopback listener inside the isolated connector namespace. No logging."""
import http.server
import time
from channel import HOST, PATH, WIRE, check


class Endpoint(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_error(self, *args, **kwargs):
        self.close_connection = True
        self.server.channel.closed = True
        self.send_response_only(403)
        self.end_headers()

    def do_POST(self):
        self.close_connection = True
        try:
            check(self.path == PATH and self.headers.get_all("Host")==[HOST])
            check(self.headers.get_all("Content-Type")==["application/octet-stream"])
            check(not any(k in self.headers for k in ("Transfer-Encoding","Content-Encoding","Expect",
                                                      "Authorization","Cookie","Upgrade")))
            length, = self.headers.get_all("Content-Length")
            check(length.isascii() and length.isdecimal() and 0<int(length)<=WIRE)
            size = int(length)
            frame = self.rfile.read(size)
            check(len(frame)==size)
            response = self.server.channel.serve(frame,self.server.dispatch)
            self.send_response_only(200)
            self.send_header("Content-Type","application/octet-stream")
            self.send_header("Content-Length",str(len(response)))
            self.send_header("Cache-Control","no-store")
            self.send_header("Connection","close")
            self.end_headers()
            self.wfile.write(response)
        except Exception:
            self.server.channel.closed = True
            self.send_error(403)


class Listener(http.server.HTTPServer):
    allow_reuse_address = False
    request_queue_size = 1

    def __init__(self, channel, dispatch, *, port=18259):
        self.channel, self.dispatch = channel, dispatch
        super().__init__(("127.0.0.1",port),Endpoint)
        self.timeout = 1

    def get_request(self):
        client,addr = super().get_request()
        client.settimeout(max(.01,min(8,self.channel.until-time.monotonic())))
        return client,addr

    def handle_error(self,*args):
        self.channel.closed = True

    def serve(self):
        try:
            with self:
                while True:
                    self.channel.live()
                    self.handle_request()
        finally:
            self.channel.closed = True
