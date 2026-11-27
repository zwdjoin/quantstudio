"""Public AppKit activation for our known PID, no AX or system-setting changes."""
import ctypes,time
ctypes.CDLL('/System/Library/Frameworks/AppKit.framework/AppKit')
objc=ctypes.CDLL('/usr/lib/libobjc.A.dylib');objc.objc_getClass.argtypes=[ctypes.c_char_p];objc.objc_getClass.restype=ctypes.c_void_p;objc.sel_registerName.argtypes=[ctypes.c_char_p];objc.sel_registerName.restype=ctypes.c_void_p
cf=ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation');cf.CFRunLoopRunInMode.argtypes=[ctypes.c_void_p,ctypes.c_double,ctypes.c_bool];cf.CFRunLoopRunInMode.restype=ctypes.c_int;mode=ctypes.c_void_p.in_dll(cf,'kCFRunLoopDefaultMode').value
addr=ctypes.cast(objc.objc_msgSend,ctypes.c_void_p).value
id0=ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p)(addr);id_pid=ctypes.CFUNCTYPE(ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int)(addr);boolean0=ctypes.CFUNCTYPE(ctypes.c_bool,ctypes.c_void_p,ctypes.c_void_p)(addr);boolean_opt=ctypes.CFUNCTYPE(ctypes.c_bool,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_ulong)(addr)
def sel(s):return objc.sel_registerName(s.encode())
def activate(pid):
 pool=id0(id0(objc.objc_getClass(b'NSAutoreleasePool'),sel('alloc')),sel('init'))
 try:
  app=id_pid(objc.objc_getClass(b'NSRunningApplication'),sel('runningApplicationWithProcessIdentifier:'),pid)
  if not app:return {'requested_pid':pid,'activated':False,'reason':'process not found'}
  before={'active':bool(boolean0(app,sel('isActive'))),'hidden':bool(boolean0(app,sel('isHidden')))}
  accepted=bool(boolean_opt(app,sel('activateWithOptions:'),3));deadline=time.monotonic()+5
  while not boolean0(app,sel('isActive')) and time.monotonic()<deadline:cf.CFRunLoopRunInMode(mode,.1,False)
  return {'requested_pid':pid,'request_accepted':accepted,'before':before,'active':bool(boolean0(app,sel('isActive'))),'hidden':bool(boolean0(app,sel('isHidden'))),'method':'public NSRunningApplication activateWithOptions, exact PID; no Accessibility or policy changes'}
 finally:id0(pool,sel('drain'))
