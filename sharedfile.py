"""
Leitura de arquivo que NÃO prende o arquivo.

O `open()` do Python no Windows abre sem FILE_SHARE_DELETE: enquanto o AutoTrigger tem o arquivo
aberto, o programa que o grava (o player V10) não consegue apagar, renomear ou trocar o arquivo
-- a gravação dele falha com "arquivo em uso". Aqui o arquivo é aberto com compartilhamento TOTAL
(leitura, gravação e exclusão) e fechado na hora, depois de ler tudo de uma vez.
"""
from __future__ import annotations

import os
import sys

_MAX = 4 * 1024 * 1024
_k32 = None


def _api():
    global _k32
    if _k32 is None:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                  wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k.CreateFileW.restype = ctypes.c_void_p
        k.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                               ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
        k.ReadFile.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        _k32 = k
    return _k32


def signature(path: str):
    """(tamanho, data) do arquivo pela LISTAGEM da pasta -- não abre o arquivo. None se ele não
    está lá (ou a pasta não pôde ser lida). No NTFS a listagem só atualiza quando quem grava fecha
    o arquivo, o que ajuda a não abrir um arquivo no meio da gravação."""
    folder, name = os.path.split(os.path.abspath(path))
    try:
        with os.scandir(folder) as entries:
            for e in entries:
                if e.name.lower() == name.lower():
                    st = e.stat()             # no Windows vem da própria listagem
                    return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None
    return None


def read_bytes(path: str, limit: int = _MAX) -> bytes:
    """Conteúdo do arquivo, sem impedir ninguém de apagar/renomear/gravar enquanto lê.
    Levanta OSError (FileNotFoundError, PermissionError por uso exclusivo...) como o open()."""
    path = os.fspath(path)
    if sys.platform != "win32":
        with open(path, "rb") as f:
            return f.read(limit)
    import ctypes
    from ctypes import wintypes
    k = _api()
    # GENERIC_READ; FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE; OPEN_EXISTING; NORMAL
    h = k.CreateFileW(path, 0x80000000, 0x7, None, 3, 0x80, None)
    if h in (None, ctypes.c_void_p(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        chunks, total = [], 0
        buf = ctypes.create_string_buffer(65536)
        n = wintypes.DWORD(0)
        while total < limit:
            if not k.ReadFile(h, buf, len(buf), ctypes.byref(n), None):
                raise ctypes.WinError(ctypes.get_last_error())
            if n.value == 0:
                break
            chunks.append(buf.raw[:n.value])
            total += n.value
        return b"".join(chunks)
    finally:
        k.CloseHandle(h)
