"""Atomic no-replace directory publication on supported local filesystems."""
import ctypes
import errno
import os
import sys


def publish_directory(source,destination):
    if sys.platform=='win32':
        os.rename(source,destination)  # Windows rename refuses existing destinations.
        return
    libc=ctypes.CDLL(None,use_errno=True)
    src=os.fsencode(source);dst=os.fsencode(destination)
    if sys.platform=='darwin':
        fn=getattr(libc,'renamex_np',None)
        if fn is None:raise OSError(errno.ENOTSUP,'ATOMIC_PUBLISH_UNSUPPORTED')
        fn.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint]
        result=fn(src,dst,4)  # RENAME_EXCL
    elif sys.platform.startswith('linux'):
        fn=getattr(libc,'renameat2',None)
        if fn is None:raise OSError(errno.ENOTSUP,'ATOMIC_PUBLISH_UNSUPPORTED')
        fn.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
        result=fn(-100,src,-100,dst,1)  # AT_FDCWD, RENAME_NOREPLACE
    else:raise OSError(errno.ENOTSUP,'ATOMIC_PUBLISH_UNSUPPORTED')
    if result:
        error=ctypes.get_errno()
        raise OSError(error,os.strerror(error))
