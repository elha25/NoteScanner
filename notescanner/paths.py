"""Hvor NoteScanner leser og skriver filer.

Alt brukeren lager (økt, «Lagret nylig», logger) ligger i en datamappe per bruker, aldri ved siden av programmet –
programmappa byttes ut ved hver oppdatering og er ikke skrivbar ved en installasjon for alle brukere.

  Windows:  %LOCALAPPDATA%\\NoteScanner        (samme mappe som tidligere versjoner brukte)
  ellers:   $XDG_DATA_HOME/NoteScanner eller ~/.local/share/NoteScanner
  test:     $NOTESCANNER_HOME (overstyrer alt over)
"""
from __future__ import annotations

import os
import re
import sys
from datetime import datetime
from pathlib import Path

APP = "NoteScanner"
LOG_MAX_BYTES = 1_000_000      # hver loggfil roteres ved 1 MB (to gamle beholdes)


def data_dir() -> Path:
    env = os.environ.get("NOTESCANNER_HOME")
    if env:
        d = Path(env)
    elif sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        d = Path(os.environ["LOCALAPPDATA"]) / APP
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        d = Path(base) / APP
    d.mkdir(parents=True, exist_ok=True)
    return d


def session_dir() -> Path:
    return data_dir() / "session"


def archive_dir() -> Path:
    return data_dir() / "lagret"


def raw_dir() -> Path:
    """Råskann slik de kom fra skanneren (til feilrapporter). Slettes etter 14 dager, se app._purge_raw."""
    d = data_dir() / "raaskann"
    d.mkdir(parents=True, exist_ok=True)
    return d


def log_dir() -> Path:
    d = data_dir() / "logg"
    d.mkdir(parents=True, exist_ok=True)
    return d


def ui_dir() -> Path:
    """Små bildefiler stilarket trenger (avkrysning, piler). Ikke i %TEMP% – den kan inneholde æøå."""
    d = data_dir() / "ui"
    d.mkdir(parents=True, exist_ok=True)
    return d


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource(*parts: str) -> Path:
    """Fil som følger med programmet (f.eks. notescanner/winocr.ps1), både fra kildekode og i exe-versjonen."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


def sanitize(text: str) -> str:
    """Fjern brukernavn og hjemmemappe fra tekst som kan havne i en offentlig feilrapport."""
    home = str(Path.home())
    out = text
    for h in {home, home.replace("\\", "/"), home.replace("/", "\\")}:
        if len(h) > 3:
            out = out.replace(h, "%USERPROFILE%")
    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    if len(user) > 2:
        out = out.replace(f"\\{user}\\", "\\%USERNAME%\\").replace(f"/{user}/", "/%USERNAME%/")
        out = re.sub(r"(?i)\\" + re.escape(user) + r"(?![\w.-])", r"\\%USERNAME%", out)   # «PC\\bruker» i WIA
    # nettverksskannere oppgir adresser – de hører ikke hjemme i en offentlig sak
    out = _MAC_RE.sub("xx:xx:xx:xx:xx:xx", out)
    out = _UUID_RE.sub(r"\1xxxxxxxxxxxx", out)          # WSD-adresser har ofte MAC-adressen bakerst
    out = _IPV4_RE.sub(_mask_ipv4, out)
    out = _IPV6_RE.sub(lambda m: "x:x::x" if ("::" in m.group(0) or m.group(0).count(":") >= 7) else m.group(0), out)
    host = os.environ.get("COMPUTERNAME") or ""
    if len(host) > 2:
        out = re.sub(re.escape(host), "%COMPUTERNAME%", out, flags=re.IGNORECASE)
    return out


def _mask_ipv4(m: re.Match) -> str:
    """Skjul IPv4-adresser, men ikke versjonsnumre som 6.8.0.2: private adresser alltid, andre bare når de står
    i en adresse (http://…, \\\\…, @…, «IP …») eller har port/sti etter seg."""
    ip, text, a, b = m.group(0), m.string, m.start(), m.end()
    o = [int(x) for x in ip.split(".")]
    private = o[0] in (10, 127) or (o[0] == 192 and o[1] == 168) or (o[0] == 172 and 16 <= o[1] <= 31) \
        or (o[0] == 169 and o[1] == 254)
    before, after = text[max(0, a - 12):a], text[b:b + 1]
    context = before.endswith(("//", "\\\\", "@", "[")) or after in (":", "/", "]") or \
        re.search(r"(?i)\b(ip|adresse|address|host)\W*$", before) is not None
    return "x.x.x.x" if private or context else ip


_UUID_RE = re.compile(r"(uuid:[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-)[0-9A-Fa-f]{12}")
_MAC_RE = re.compile(r"\b[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}\b")
_IPV4_RE = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
_IPV6_RE = re.compile(r"(?<![0-9A-Za-z:])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?:%\w+)?(?![0-9A-Za-z:])")


def append_log(name: str, text: str) -> Path:
    """Legg til tekst i en loggfil i loggmappa. Roterer ved LOG_MAX_BYTES (name.1, name.2)."""
    path = log_dir() / name
    try:
        if path.exists() and path.stat().st_size > LOG_MAX_BYTES:
            for k in (2, 1):
                src = path.with_name(f"{name}.{k - 1}") if k > 1 else path
                dst = path.with_name(f"{name}.{k}")
                if src.exists():
                    if dst.exists():
                        dst.unlink()
                    src.rename(dst)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(sanitize(text))
    except OSError:
        pass
    return path


def error_log(text: str, version: str = "") -> Path:
    stamp = f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S}" + (f" (v{version})" if version else "") + " ---\n"
    return append_log("feillogg.txt", stamp + text.rstrip() + "\n")


def tail(name: str, max_chars: int = 6000) -> str:
    path = log_dir() / name
    try:
        data = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return data[-max_chars:]


def documents_dir() -> Path:
    """Brukerens Dokumenter-mappe (også når den er flyttet til OneDrive)."""
    try:
        from PySide6.QtCore import QStandardPaths
        loc = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        if loc:
            return Path(loc)
    except Exception:  # noqa: BLE001
        pass
    return Path.home() / "Documents"
