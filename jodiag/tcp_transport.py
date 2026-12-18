"""Explicit local IPv4 TCP ELM transport, no scanning or discovery."""
import ipaddress
import select
import socket

LOCAL = tuple(ipaddress.ip_network(n) for n in
              ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16","169.254.0.0/16","127.0.0.0/8"))

def validate_endpoint(host, port):
    ip=ipaddress.IPv4Address(host)
    if not any(ip in n for n in LOCAL) or ip.is_unspecified:
        raise ValueError("Explicit local IPv4 adapter address required")
    if type(port) is not int or not 1<=port<=65535:
        raise ValueError("Invalid TCP port")
    return str(ip),port

class TcpTransport:
    def __init__(self,host,port):
        endpoint=validate_endpoint(host,port)
        self.sock=socket.create_connection(endpoint,timeout=3)
        self.sock.settimeout(.1)

    def __enter__(self):return self
    def __exit__(self,*exc):self.sock.close()

    def reset_input_buffer(self):
        # Do not silently discard unsolicited frames or a disconnected peer.
        if select.select([self.sock],[],[],0)[0]:
            raise OSError("Unsolicited TCP data or disconnected adapter")

    def write(self,data):
        self.sock.settimeout(1)
        try:self.sock.sendall(data)
        finally:self.sock.settimeout(.1)
        return len(data)

    def read(self,n):
        try: data=self.sock.recv(n)
        except socket.timeout:return b""
        if not data:raise OSError("TCP adapter disconnected")
        return data
