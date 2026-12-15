import os, sys, fcntl, subprocess, ctypes

_ZERO_UUID = "00000000-0000-0000-0000-000000000000"
_LINUX_MACHINE_ID_PATHS = ("/etc/machine-id", "/var/lib/dbus/machine-id")


def _macos_platform_uuid():
    try:
        out = subprocess.check_output(["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], text=True)
        for line in out.splitlines():
            if "IOPlatformUUID" in line:
                return line.split("=")[1].strip().strip("\"")
    except Exception:
        pass
    return None


def _linux_machine_id():
    for path in _LINUX_MACHINE_ID_PATHS:
        try:
            with open(path, encoding="utf-8") as handle:
                value = handle.read().strip()
            if value:
                return value
        except OSError:
            continue
    return None


def get_hardware_uuid():
    if sys.platform == "darwin":
        value = _macos_platform_uuid()
    elif sys.platform.startswith("linux"):
        value = _linux_machine_id()
    else:
        value = None
    return value or _ZERO_UUID


class _DummyObj:
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return _DummyObj()
    def __getattr__(self, name): return _DummyObj()
    def __int__(self): return 0
    def __bool__(self): return False
    def __iter__(self): return iter([])

class WinError(OSError):
    pass

class _Win32API:
    def GetSystemDirectory(self): return "/System/Library/CoreServices"
    def GetWindowsDirectory(self): return "/System"
    def GetFileVersionInfo(self, *a, **k): return {}
    def __getattr__(self, name): return _DummyObj()

class _Win32Con:
    GW_OWNER = 4
    SW_HIDE = 0
    SW_SHOW = 5
    SW_MAXIMIZE = 3
    SW_RESTORE = 9
    WM_SYSCOMMAND = 0x0112
    SC_MINIMIZE = 0xF020
    SC_RESTORE = 0xF120
    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    FILE_SHARE_READ = 1
    OPEN_EXISTING = 3
    OPEN_ALWAYS = 4
    CREATE_NEW = 1
    FILE_ATTRIBUTE_NORMAL = 0x80
    def __getattr__(self, name): return 0

class _Win32GUI:
    def IsWindow(self, hwnd): return bool(hwnd)
    def IsWindowVisible(self, hwnd): return bool(hwnd)
    def GetForegroundWindow(self): return 0
    def GetWindow(self, hwnd, cmd): return 0
    def GetWindowText(self, hwnd): return ""
    def GetWindowRect(self, hwnd): return (0, 0, 1280, 720)
    def GetWindowPlacement(self, hwnd): return (0, 1, (0, 0), (0, 0), (0, 0, 1280, 720))
    def SetWindowPlacement(self, *a, **k): pass
    def ShowWindow(self, *a, **k): pass
    def PostMessage(self, *a, **k): pass
    def EnumWindows(self, cb, extra): pass
    def __getattr__(self, name): return _DummyObj()

class _Win32File:
    error = WinError
    def CreateFile(self, path, access, share, sec, disp, flags, tmpl):
        mode = "r+b" if os.path.exists(path) else "w+b"
        f = open(path, mode)
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            f.close()
            raise WinError(32, "File is locked") from e
        return f
    def CloseHandle(self, handle):
        if hasattr(handle, "close"):
            handle.close()
    def ReadFile(self, handle, size):
        return (0, handle.read(size) if hasattr(handle, "read") else b"")
    def WriteFile(self, handle, data):
        if hasattr(handle, "write"):
            handle.write(data)
        return (0, len(data))
    def GetFinalPathNameByHandle(self, handle, flags):
        return getattr(handle, "name", "")
    def CreateDirectory(self, path, attr):
        os.makedirs(path, exist_ok=True)
    def __getattr__(self, name): return _DummyObj()

class _Win32Process:
    def GetWindowThreadProcessId(self, hwnd): return (0, 0)
    def __getattr__(self, name): return _DummyObj()

class _Win32Security:
    CONTAINER_INHERIT_ACE = 2
    OBJECT_INHERIT_ACE = 1
    ACL_REVISION_DS = 4
    SE_DACL_PROTECTED = 0x1000
    def ACL(self): return _DummyObj()
    def SECURITY_DESCRIPTOR(self): return _DummyObj()
    def ConvertStringSidToSid(self, sid): return _DummyObj()
    def __getattr__(self, name): return _DummyObj()

class _Win32ComClient:
    def Dispatch(self, progid):
        class _WMI:
            def ConnectServer(self, *a): return self
            def ExecQuery(self, q):
                class _Item:
                    UUID = get_hardware_uuid()
                    SerialNumber = get_hardware_uuid()
                return [_Item()]
        return _WMI()

class _Win32Com:
    client = _Win32ComClient()

win32api = _Win32API()
win32con = _Win32Con()
win32gui = _Win32GUI()
win32file = _Win32File()
win32process = _Win32Process()
win32security = _Win32Security()
win32com = _Win32Com()
pywintypes = type("pywintypes", (), {"error": WinError, "SECURITY_ATTRIBUTES": _DummyObj})()

if not hasattr(ctypes, "windll"):
    ctypes.windll = _DummyObj()
if not hasattr(ctypes, "WinDLL"):
    ctypes.WinDLL = _DummyObj

msvcrt = _DummyObj()

ntsecuritycon = _DummyObj()

pythoncom = _DummyObj()

win32event = _DummyObj()

win32net = _DummyObj()

win32service = _DummyObj()

win32ts = _DummyObj()

winerror = _DummyObj()

winreg = _DummyObj()
