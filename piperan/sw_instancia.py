"""SOLIDWORKS PRÓPRIO do PipeRFriM (para ler montagens de tubulação sem tocar no SOLIDWORKS do usuário).

Nunca se liga ao SOLIDWORKS em que o usuário trabalha (nada de GetActiveObject): abre um processo SLDWORKS.exe só
nosso, invisível, e manda as janelas dele para a área de trabalho virtual AREA (padrão 4; PIPERFRIM_SW_AREA muda) —
sem pyvda, minimizadas e sem foco. Registro em ~/.piperfrim/sw_proprio.json = {pid: início do processo}: só a
instância registrada aqui é reaproveitada e fechada (o Windows reaproveita PIDs)."""
from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path

AREA = int(os.environ.get("PIPERFRIM_SW_AREA", "4") or 4)
REGISTRO = Path.home() / ".piperfrim" / "sw_proprio.json"
_vigias: dict[int, threading.Event] = {}


def disponivel() -> bool:
    try:
        import winreg
        winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, r"SldWorks.Application\CLSID")
        return True
    except Exception:  # noqa: BLE001
        return False


def _inicio(pid: int):
    """início do processo (s) ou None se não existe; e o PID do pai"""
    import ctypes
    from ctypes import wintypes as wt
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    h = k32.OpenProcess(0x1000, False, int(pid))
    if not h:
        return None, 0
    try:
        t = [wt.FILETIME() for _ in range(4)]
        if not k32.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
            return None, 0
        ini = ((t[0].dwHighDateTime << 32) | t[0].dwLowDateTime) / 1e7
    finally:
        k32.CloseHandle(h)
    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                    ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]
    k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    pai, snap = 0, k32.CreateToolhelp32Snapshot(2, 0)
    if snap and snap != ctypes.c_void_p(-1).value:
        try:
            pe = PE()
            pe.dwSize = ctypes.sizeof(PE)
            ok = k32.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(pe))
            while ok:
                if pe.th32ProcessID == int(pid):
                    pai = int(pe.th32ParentProcessID)
                    break
                ok = k32.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(pe))
        finally:
            k32.CloseHandle(ctypes.c_void_p(snap))
    return ini, pai


def _ler_registro() -> dict[int, float]:
    try:
        return {int(k): float(v) for k, v in json.loads(REGISTRO.read_text(encoding="utf-8")).items()}
    except Exception:  # noqa: BLE001
        return {}


def _gravar_registro(reg: dict) -> None:
    REGISTRO.parent.mkdir(parents=True, exist_ok=True)
    REGISTRO.write_text(json.dumps({str(k): v for k, v in reg.items()}), encoding="utf-8")


def meus() -> set[int]:
    out = set()
    for pid, ini in _ler_registro().items():
        p = _inicio(pid)[0]
        if p is not None and abs(p - ini) < 1.0:
            out.add(pid)
    return out


def instancias() -> dict:
    """{pid: SldWorks} pela Running Object Table ('SolidWorks_PID_<pid>')"""
    import pythoncom
    import win32com.client
    out = {}
    try:
        rot, ctx = pythoncom.GetRunningObjectTable(), pythoncom.CreateBindCtx(0)
        for mk in rot.EnumRunning():
            n = mk.GetDisplayName(ctx, None)
            if n.startswith("SolidWorks_PID_"):
                try:
                    out[int(n.rsplit("_", 1)[1])] = win32com.client.Dispatch(
                        rot.GetObject(mk).QueryInterface(pythoncom.IID_IDispatch))
                except Exception:  # noqa: BLE001
                    continue
    except Exception:  # noqa: BLE001
        pass
    return out


def _para_area(pid: int) -> None:
    import win32con
    import win32gui
    import win32process
    hs = []
    win32gui.EnumWindows(lambda h, _: hs.append(h) or True, None)
    hs = [h for h in hs if win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] == pid]
    try:
        from pyvda import AppView, VirtualDesktop, get_virtual_desktops
        while len(get_virtual_desktops()) < AREA:
            VirtualDesktop.create()
        alvo = VirtualDesktop(AREA)
    except Exception:  # noqa: BLE001 — sem pyvda: minimiza sem ativar
        for h in hs:
            try:
                win32gui.ShowWindow(h, win32con.SW_SHOWMINNOACTIVE)
            except Exception:  # noqa: BLE001
                pass
        return
    for h in hs:
        try:
            v = AppView(h)
            if v.desktop.number != alvo.number:
                v.move(alvo)
        except Exception:  # noqa: BLE001
            pass


def _vigiar(pid: int) -> None:
    if pid in _vigias:
        return
    parar = threading.Event()
    _vigias[pid] = parar

    def laco():
        while not parar.is_set() and _inicio(pid)[0] is not None:
            try:
                _para_area(pid)
            except Exception:  # noqa: BLE001
                pass
            parar.wait(0.4)
        _vigias.pop(pid, None)
    threading.Thread(target=laco, daemon=True, name=f"sw-area-{pid}").start()


def _executavel() -> str:
    import winreg
    clsid = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, r"SldWorks.Application\CLSID")
    cmd = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, rf"CLSID\{clsid}\LocalServer32")
    return cmd.split('"')[1] if cmd.startswith('"') else cmd.split(" /")[0]


def _abrir(espera: float, log) -> int:
    antes = set(instancias())
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 7                                     # SW_SHOWMINNOACTIVE
    log("abrindo um SOLIDWORKS próprio (invisível) para ler a montagem…")
    lancado = subprocess.Popen([_executavel()], startupinfo=si).pid
    _vigiar(lancado)
    t0 = time.time()
    while time.time() - t0 < espera:
        for pid, sw in instancias().items():
            if pid in antes:
                continue
            ini, pai = _inicio(pid)
            if ini is None or not (pid == lancado or pai == lancado):
                continue
            try:
                sw.GetUserPreferenceStringValue(8)         # responde = terminou de carregar
            except Exception:  # noqa: BLE001
                continue
            _gravar_registro({**{k: v for k, v in _ler_registro().items() if k in meus()}, pid: ini})
            _vigiar(pid)
            try:
                sw.Visible = False
            except Exception:  # noqa: BLE001
                pass
            return pid
        time.sleep(2.0)
    raise RuntimeError(f"o SOLIDWORKS não respondeu em {espera:.0f} s")


def conectar(espera: float = 300.0, log=lambda t: None):
    """(sw, pid, criado): a instância própria viva ou uma nova — nunca o SOLIDWORKS do usuário"""
    rot = instancias()
    for pid in sorted(meus()):
        if pid in rot:
            _vigiar(pid)
            return rot[pid], pid, False
    pid = _abrir(espera, log)
    return instancias()[pid], pid, True


def fechar(pid: int) -> bool:
    """fecha a instância própria (só a registrada aqui)"""
    if pid not in meus():
        return False
    ini = _ler_registro().get(pid)
    sw = instancias().get(pid)
    if sw is not None:
        try:
            sw.CloseAllDocuments(True)
            sw.ExitApp()
        except Exception:  # noqa: BLE001
            pass
    del sw
    t0 = time.time()
    while True:
        p = _inicio(pid)[0]
        if p is None or abs(p - ini) > 1.0:
            break
        if time.time() - t0 > 30:
            try:
                os.kill(int(pid), 9)
            except OSError:
                pass
            break
        time.sleep(0.5)
    ev = _vigias.pop(pid, None)
    if ev:
        ev.set()
    _gravar_registro({k: v for k, v in _ler_registro().items() if k != pid})
    return True
