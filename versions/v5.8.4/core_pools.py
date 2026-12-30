from contextlib import contextmanager
from functools import lru_cache
import ctypes as c
import os
import struct


@lru_cache(maxsize=1)
def pools():
    """Network and decoder masks. Keep SMT siblings on the same side."""
    if os.name != 'nt' or c.sizeof(c.c_void_p)!=8 or (os.cpu_count() or 1)>64:
        return None
    k=c.windll.kernel32
    allowed,system=c.c_size_t(),c.c_size_t()
    if not k.GetProcessAffinityMask(c.c_void_p(-1),c.byref(allowed),c.byref(system)):
        return None
    size=c.c_uint()
    query=k.GetLogicalProcessorInformationEx
    query(0,None,c.byref(size))
    if not size.value:return None
    buf=c.create_string_buffer(size.value)
    if not query(0,buf,c.byref(size)):return None
    raw=buf.raw
    cores=[]
    pos=0
    while pos<size.value:
        if size.value-pos<48:return None
        length=struct.unpack_from('<I',raw,pos+4)[0]
        groups,mask,group=struct.unpack_from('<HQH',raw,pos+30)
        if length<48 or groups!=1 or group:return None
        if mask & allowed.value:cores.append((raw[pos+9],mask & allowed.value))
        pos+=length
    if len(cores)<2:return None
    cores.sort(reverse=True)
    decoder=cores[0][1]
    if len(cores)>=6 and cores[1][0]==cores[0][0]:decoder|=cores[1][1]
    return allowed.value & ~decoder,decoder


@contextmanager
def assigned(role):
    masks=pools() if role is not None else None
    previous=0
    if masks:
        apply=c.windll.kernel32.SetThreadAffinityMask
        apply.restype=c.c_size_t
        apply.argtypes=[c.c_void_p,c.c_size_t]
        previous=apply(-2,masks[role])
    try:
        yield
    finally:
        if previous:apply(-2,previous)
