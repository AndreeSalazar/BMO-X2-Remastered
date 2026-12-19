"""Salida PCM S16, 48 kHz, dos canales para la prueba interactiva Windows."""
import ctypes as c
import sys

from tools.platform.platform_contract import require

U16, U32, UP, PTR = c.c_uint16, c.c_uint32, c.c_size_t, c.c_void_p


class Format(c.Structure):
    _pack_ = 1
    _fields_ = [("tag", U16), ("channels", U16), ("rate", U32), ("bytes_sec", U32),
                ("align", U16), ("bits", U16), ("extra", U16)]


class Header(c.Structure):
    _fields_ = [("data", PTR), ("length", U32), ("recorded", U32), ("user", UP),
                ("flags", U32), ("loops", U32), ("next", PTR), ("reserved", UP)]


class WaveOut:
    def __init__(self, buffer_bytes, max_buffers=4):
        require(sys.platform=="win32","--listen requiere Windows")
        self.max_buffers = max_buffers
        self.buffer_bytes = buffer_bytes
        self.pending = []
        self.completed = 0
        self.handle = PTR()
        dll = c.WinDLL("winmm")
        self.api = {}
        for name, args in (
            ("Open", [c.POINTER(PTR),U32,c.POINTER(Format),UP,UP,U32]),
            ("PrepareHeader", [PTR,c.POINTER(Header),U32]),
            ("UnprepareHeader", [PTR,c.POINTER(Header),U32]),
            ("Write", [PTR,c.POINTER(Header),U32]),
            ("Reset", [PTR]), ("Close", [PTR]),
        ):
            fn = getattr(dll, "waveOut"+name)
            fn.argtypes, fn.restype = args, U32
            self.api[name] = fn
        fmt = Format(1,2,48000,192000,4,16,0)
        self.call("Open",c.byref(self.handle),0xffffffff,c.byref(fmt),0,0,0)

    def call(self, name, *args):
        status = self.api[name](*args)
        require(status==0,f"waveOut{name}: codigo {status}")

    def available(self):
        while self.pending and self.pending[0][0].flags&1:
            header, _ = self.pending[0]
            self.call("UnprepareHeader",self.handle,c.byref(header),c.sizeof(header))
            self.pending.pop(0)
            self.completed += 1
        return self.max_buffers-len(self.pending)

    def push(self, pcm):
        require(len(pcm)==self.buffer_bytes and self.available()>0,"buffer PCM de Windows")
        memory = c.create_string_buffer(pcm)
        header = Header(c.addressof(memory),len(pcm))
        self.call("PrepareHeader",self.handle,c.byref(header),c.sizeof(header))
        self.pending.append((header,memory))
        self.call("Write",self.handle,c.byref(header),c.sizeof(header))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.call("Reset",self.handle)
        for header, _ in self.pending:
            self.call("UnprepareHeader",self.handle,c.byref(header),c.sizeof(header))
        self.pending.clear()
        self.call("Close",self.handle)
