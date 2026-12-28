"""Bounded WinHTTP requests, redirects and cookies disabled."""
import ctypes as C

from common import VERSION


def transfer(url, method, headers, payload, write, limit):
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise ValueError("HTTPS required")
    api = C.WinDLL("winhttp", use_last_error=True)
    H, W, D, V = C.c_void_p, C.c_wchar_p, C.c_uint32, C.c_void_p
    def bind(name, ret, *arg):
        f = getattr(api,"WinHttp"+name)
        f.argtypes = arg
        f.restype = ret
        def checked(*args):
            r = f(*args)
            if not r:
                raise RuntimeError("HTTPS request failed (Windows %d)" % C.get_last_error())
            return r
        return checked
    opened = []
    def track(h):
        opened.append(h)
        return h
    close = bind("CloseHandle", C.c_int, H)
    try:
        session = track(bind("Open",H,W,D,W,W,D)(f"MediaClean/{VERSION}",0,None,None,0))
        bind("SetTimeouts",C.c_int,H,C.c_int,C.c_int,C.c_int,C.c_int)(session,7000,10000,15000,60000)
        server = track(bind("Connect",H,H,W,C.c_ushort,D)(session,url.hostname.encode("idna").decode(),url.port or 443,0))
        req = track(bind("OpenRequest",H,H,W,W,W,W,V,D)(server,method,url.path,None,None,None,0x00800000))
        # No automatic redirection or cookies, including for authorization headers.
        disabled = D(0x2 | 0x1)
        bind("SetOption",C.c_int,H,D,V,D)(req,63,C.byref(disabled),4)
        bind("SendRequest",C.c_int,H,W,D,V,D,D,C.c_size_t)(req,headers,len(headers),payload,len(payload or b''),len(payload or b''),0)
        bind("ReceiveResponse",C.c_int,H,V)(req,None)
        code = D()
        size = D(4)
        bind("QueryHeaders",C.c_int,H,D,W,V,V,V)(req,0x20000013,None,C.byref(code),C.byref(size),None)
        if not 200 <= code.value < 300 or (method == 'GET' and code.value != 200):
            raise RuntimeError("HTTPS status %d" % code.value)
        read = bind("ReadData",C.c_int,H,V,D,V)
        block, count, total = C.create_string_buffer(65536), D(), 0
        while True:
            read(req,block,len(block),C.byref(count))
            if not count.value:
                return total
            total += count.value
            if total > limit:
                raise ValueError("HTTPS response exceeds size limit")
            write(block.raw[:count.value])
    finally:
        for h in reversed(opened):
            try:
                close(h)
            except RuntimeError:
                pass

