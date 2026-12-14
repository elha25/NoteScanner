"""«Rapporter feil»: samle versjon, systeminfo, skannerinfo og de siste loggene (uten personlige stier) og åpne en
ferdig utfylt GitHub-sak. Bilder av noter havner aldri i GitHub-saken – sakene er offentlige, og notene er beskyttet.
Skann tas bare med i feilrapport-fila (zip) når brukeren velger det, og den sendes direkte til utvikleren."""
from __future__ import annotations

import platform
import sys
import urllib.parse
import zipfile
from datetime import datetime
from pathlib import Path

from . import paths

REPO_URL = "https://github.com/elha25/NoteScanner"
MAX_URL = 7000          # GitHub/nettlesere godtar ikke vilkårlig lange adresser


def system_info(version: str, extra: dict | None = None) -> str:
    lines = [
        f"NoteScanner {version} ({'installert' if paths.frozen() else 'fra kildekode'})",
        f"Windows/OS: {platform.platform()}",
        f"Python {platform.python_version()} ({platform.architecture()[0]})",
    ]
    try:
        import cv2
        lines.append(f"OpenCV {cv2.__version__}")
    except Exception:  # noqa: BLE001
        pass
    try:
        from PySide6 import __version__ as pyside
        lines.append(f"PySide6 {pyside}")
    except Exception:  # noqa: BLE001
        pass
    for k, v in (extra or {}).items():
        lines.append(f"{k}: {v}")
    return paths.sanitize("\n".join(lines))


def log_excerpt(max_chars: int = 2500) -> str:
    err = paths.tail("feillogg.txt", max_chars)
    scan = paths.tail("skannelogg.txt", 1200)
    parts = []
    if err.strip():
        parts.append("== feillogg ==\n" + err.strip())
    if scan.strip():
        parts.append("== skannelogg (siste) ==\n" + scan.strip())
    return paths.sanitize("\n\n".join(parts)) or "(ingen logg)"


def issue_url(version: str, info: str, logs: str) -> str:
    def build(log_text: str) -> str:
        q = urllib.parse.urlencode({"template": "feil.yml", "versjon": version, "system": info, "logg": log_text},
                                   quote_via=urllib.parse.quote)
        return f"{REPO_URL}/issues/new?{q}"
    url = build(logs)
    while len(url) > MAX_URL and len(logs) > 200:      # kort ned loggen (eldste først) til adressen passer
        logs = "…" + logs[len(logs) // 4:]
        url = build(logs)
    return url


MAX_SUMMARY = 1500     # skannerinfo i GitHub-saken (hele lista ligger i feilrapport-fila)
LOG_FILES = ("feillogg.txt", "feillogg.txt.1", "skannelogg.txt", "skannelogg.txt.1", "skannerinfo-feil.txt",
             "skannertest.txt", "oppdatering.txt")


def with_scanner(info: str, summary: str) -> str:
    """Systeminfo + kortversjonen av skannerinfo (anonymisert, avkortet)."""
    summary = paths.sanitize(summary or "").strip()
    if len(summary) > MAX_SUMMARY:
        summary = summary[:MAX_SUMMARY] + " …"
    return info + ("\n\n== skanner ==\n" + summary if summary else "")


def save_zip(version: str, info: str, folder: Path | None = None, scanner_text: str = "",
             entries=()) -> Path:
    """Feilrapport som fil. Uten entries: bare tekst (kan dras inn i GitHub-saken).

    entries = [(navn i zip-fila, bytes eller Path), ...] – skann og sider brukeren har valgt å ta med. Da
    inneholder fila bilder av notene og skal sendes direkte til utvikleren, ikke legges ved den offentlige saken."""
    folder = folder or paths.documents_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with_images = bool(entries)
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    out = folder / f"NoteScanner-feilrapport-{stamp}{'-med-skann' if with_images else ''}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("system.txt", info)
        if scanner_text:
            z.writestr("skannerinfo.txt", paths.sanitize(scanner_text))
        for name in LOG_FILES:
            p = paths.log_dir() / name
            if p.exists():
                z.writestr(name, paths.sanitize(p.read_text(encoding="utf-8", errors="replace")))
        for arc, data in entries:
            packed = str(arc).lower().endswith((".jpg", ".jpeg", ".png"))     # bilder er allerede komprimert
            ct = zipfile.ZIP_STORED if packed else zipfile.ZIP_DEFLATED
            if isinstance(data, Path):
                if data.exists():
                    z.write(data, arc, compress_type=ct)
            elif data is not None:
                z.writestr(arc, data, compress_type=ct)
        if with_images:
            z.writestr("LES_MEG.txt", "Denne fila inneholder skann av noter. Den skal bare sendes til utvikleren "
                                      "av NoteScanner, ikke legges ut offentlig (f.eks. i en GitHub-sak).\n\n"
                                      "side-NNN/ferdig.png      – siden slik den så ut i appen\n"
                                      "side-NNN/delbehandlet.jpg – rettet opp og delt, før beskjæring\n"
                                      "side-NNN/info.json        – innstillinger og tekstlesing for siden\n"
                                      "raaskann/                 – skannet slik det kom fra skanneren (+ .json)\n")
    return out


def python_info() -> str:
    return sys.version
