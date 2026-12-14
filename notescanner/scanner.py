"""Skanning via Windows WIA (fungerer med Canon CanoScan LiDE 300 og de fleste flatbed-skannere)."""
from __future__ import annotations

import sys
import time

import cv2
import numpy as np

WIA_FORMAT_PNG = "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}"
WIA_FORMAT_BMP = "{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}"   # ukomprimert: ingen PNG-koding i Windows etter skannet
WIA_DEVICE_SCANNER = 1

# WIA-egenskaper
P_INTENT = 6146        # 1 = farge, 2 = gråtone, 4 = tekst/svart-hvitt
P_HRES = 6147
P_VRES = 6148
P_XPOS = 6149
P_YPOS = 6150
P_XEXT = 6151          # bredde i piksler (på tvers av skannerhodet)
P_YEXT = 6152          # lengde i piksler (så langt hodet går) – det er denne som bestemmer tiden
P_DATATYPE = 4103     # 0 = svart-hvitt, 2 = gråtone, 3 = farge
P_DEPTH = 4104        # bit per piksel
P_BRIGHT = 6154
P_CONTRAST = 6155

INTENT = {"color": 1, "gray": 2, "bw": 4}
DATATYPE = {"color": (3, 24), "gray": (2, 8), "bw": (2, 8)}

# Tider for siste skanning (vises i skannelogg.txt): oppkobling, selve skannet, dekoding
last_timing: dict = {}
# Innstillingene skanneren hadde da siste skanning feilet (til feilrapporten)
last_failure: dict = {}

# WIA-egenskaper som tas med i kortversjonen av skannerinfo (feilrapport på GitHub)
P_VEND_DESC = 3        # produsent
P_DEV_DESC = 4         # beskrivelse
P_DEV_NAME = 7         # navn
P_WIA_VERSION = 14
P_DRIVER_VERSION = 15
P_FIRMWARE = 1026
P_DOC_CAPS = 3086      # 1 = mater, 2 = glassplate, 4 = tosidig
P_DOC_SELECT = 3088
P_ITEM_NAME = 4098

FORMAT_NAMES = {
    "{B96B3CAA-0728-11D3-9D7B-0000F81EF32E}": "MemoryBMP",
    "{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}": "BMP",
    "{B96B3CAC-0728-11D3-9D7B-0000F81EF32E}": "EMF",
    "{B96B3CAD-0728-11D3-9D7B-0000F81EF32E}": "WMF",
    "{B96B3CAE-0728-11D3-9D7B-0000F81EF32E}": "JPEG",
    "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}": "PNG",
    "{B96B3CB0-0728-11D3-9D7B-0000F81EF32E}": "GIF",
    "{B96B3CB1-0728-11D3-9D7B-0000F81EF32E}": "TIFF",
    "{B96B3CB2-0728-11D3-9D7B-0000F81EF32E}": "EXIF",
    "{6F120719-F1A8-4E07-9ADE-9B64C63A3DCC}": "RAW",
}


class ScannerError(RuntimeError):
    pass


def available() -> bool:
    return sys.platform == "win32"


def _prop(props, pid: int):
    for i in range(1, props.Count + 1):
        p = props.Item(i)
        if p.PropertyID == pid:
            return p
    return None


def _set(props, pid: int, value) -> bool:
    p = _prop(props, pid)
    if p is None:
        return False
    try:
        p.Value = value
        return True
    except Exception:  # noqa: BLE001
        return False


def _max(props, pid: int) -> int | None:
    p = _prop(props, pid)
    try:
        return int(p.SubTypeMax) if p is not None else None
    except Exception:  # noqa: BLE001
        return None


def _value(props, pid: int):
    p = _prop(props, pid)
    try:
        return int(p.Value) if p is not None else None
    except Exception:  # noqa: BLE001
        return None


def _valid(props, pid: int) -> str:
    """Lovlige verdier for en egenskap (til skanneloggen)."""
    p = _prop(props, pid)
    if p is None:
        return "-"
    try:
        if p.SubType == 2:                       # liste
            return ",".join(str(v) for v in p.SubTypeValues)
        if p.SubType == 1:                       # område
            return f"{p.SubTypeMin}-{p.SubTypeMax}"
    except Exception:  # noqa: BLE001
        pass
    return "?"


def configure(props, dpi: int, mode: str, area_mm: tuple[float, float] | None = None) -> tuple[int, int]:
    """Still inn modus, oppløsning og utsnitt. Returnerer (bredde, lengde) i piksler.

    area_mm = (bredde, lengde) målt fra hjørnemerket på glasset. None = hele glassplata.
    Rekkefølgen betyr noe: modus -> oppløsning -> posisjon -> størrelse. Oppløsningen leses tilbake etterpå:
    noen drivere (f.eks. Brother) godtar ikke alle verdier eller nullstiller den, og da må utsnittet regnes
    ut fra det skanneren faktisk bruker.
    """
    _set(props, P_INTENT, INTENT.get(mode, 2))
    # Si eksplisitt fra om 8-bit gråtone, så driveren ikke skanner i farge (eller 16 bit) og regner om –
    # LiDE 300 bruker 1,3 ms per linje i gråtone ved 600 dpi, men 3,8 ms i farge.
    dt, depth = DATATYPE.get(mode, (2, 8))
    _set(props, P_DATATYPE, dt)
    _set(props, P_DEPTH, depth)
    _set(props, P_HRES, dpi)
    _set(props, P_VRES, dpi)
    hres, vres = _value(props, P_HRES), _value(props, P_VRES)
    if hres != dpi or vres != dpi:              # prøv igjen i motsatt rekkefølge
        _set(props, P_VRES, dpi)
        _set(props, P_HRES, dpi)
        hres, vres = _value(props, P_HRES), _value(props, P_VRES)
    actual = hres or dpi
    _set(props, P_XPOS, 0)
    _set(props, P_YPOS, 0)
    mx, my = _max(props, P_XEXT), _max(props, P_YEXT)
    raw_max = (mx, my)
    # Største bredde oppgitt for lav oppløsning (ingen flatbed er smalere enn ~200 mm): skaler opp
    if mx and actual > 300 and mx / actual * 25.4 < 160:
        f = actual / 300
        mx, my = round(mx * f), (round(my * f) if my else my)
    w, h = mx, my
    if area_mm:
        if mx:
            w = min(mx, max(1, round(area_mm[0] / 25.4 * actual)))
        if my:
            h = min(my, max(1, round(area_mm[1] / 25.4 * actual)))
    if w:
        _set(props, P_XEXT, w)
    if h:
        _set(props, P_YEXT, h)
    last_timing.update(dpi_set=dpi, dpi_read=hres, vres_read=vres, res_valid=_valid(props, P_HRES),
                       max_raw=raw_max, ext=(_value(props, P_XEXT), _value(props, P_YEXT)), ext_wanted=(w, h))
    return w or 0, h or 0


# Vanlige WIA-feilkoder -> forklaring på norsk (HRESULT 0x8021xxxx)
WIA_ERRORS = {
    0x80210001: "Skanneren rapporterte en generell feil. Slå den av og på og prøv igjen.",
    0x80210002: "Papiret har satt seg fast.",
    0x80210003: "Det ligger ikke noe papir i materen.",
    0x80210004: "Skanneren har et problem med papiret.",
    0x80210005: "Skanneren er ikke tilgjengelig (frakoblet, slått av eller i dvale). Sjekk kabel/nett og prøv igjen.",
    0x80210006: "Skanneren er opptatt med noe annet (f.eks. et annet skanneprogram). Lukk det og prøv igjen.",
    0x80210007: "Skanneren varmer opp. Vent litt og prøv igjen.",
    0x80210008: "Skanneren trenger at noen gjør noe med den (se displayet på maskinen).",
    0x80210009: "Skanneren ble koblet fra under skanningen.",
    0x8021000A: "Skanneren svarte ikke på en innstilling.",
    0x8021000B: "Skanneren mistet forbindelsen. Koble til på nytt.",
    0x8021000C: "Lokket på skanneren er åpent.",
    0x8021000D: "Skannerlampen er av.",
    0x80210015: "Fant ingen skanner.",
}


def explain(e: Exception) -> str:
    """Lesbar feilmelding for en COM-feil fra skanneren."""
    code = None
    args = getattr(e, "args", ())
    if args and isinstance(args[0], int):
        code = args[0] & 0xFFFFFFFF
    exc = args[2] if len(args) > 2 and isinstance(args[2], tuple) else None
    if exc and len(exc) > 5 and isinstance(exc[5], int):      # feilkoden fra selve driveren ligger her
        inner = exc[5] & 0xFFFFFFFF
        if inner in WIA_ERRORS:
            code = inner
    if code in WIA_ERRORS:
        return WIA_ERRORS[code]
    detail = (exc[2] if exc and len(exc) > 2 and exc[2] else None) or (args[1] if len(args) > 1 else str(e))
    return f"Skanneren svarte med feil ({hex(code) if code else '?'}): {detail}"


def _connect(device_id: str | None):
    """Koble til valgt skanner, eller den første som svarer (en avslått skanner skal ikke stoppe en annen)."""
    import win32com.client
    dm = win32com.client.Dispatch("WIA.DeviceManager")
    candidates = []
    for i in range(1, dm.DeviceInfos.Count + 1):
        d = dm.DeviceInfos.Item(i)
        if d.Type != WIA_DEVICE_SCANNER:
            continue
        if device_id is None or d.DeviceID == device_id or device_id in d.DeviceID:
            candidates.append(d)
    if not candidates:
        if device_id:
            raise ScannerError("Fant ikke den valgte skanneren. Er den slått på og koblet til? "
                               "(Du kan velge skanner under Skanning.)")
        raise ScannerError("Fant ingen skanner. Er skanneren koblet til og slått på, og er driveren fra "
                           "produsenten installert?")
    last = None
    for d in candidates:
        try:
            return d.Connect()
        except Exception as e:  # noqa: BLE001
            last = e
    raise ScannerError(explain(last))


def _formats(item) -> set[str]:
    try:
        return {str(f).upper() for f in item.Formats}
    except Exception:  # noqa: BLE001
        return set()


def _with_com(fn):
    """Kjør fn med COM startet i denne tråden. fn skal returnere vanlige Python-data, så alle
    COM-objekter er sluppet før COM avsluttes."""
    import pythoncom
    pythoncom.CoInitialize()
    try:
        return fn()
    finally:
        pythoncom.CoUninitialize()


def list_scanners():
    """Returnerer [(device_id, navn), ...]."""
    if not available():
        return []

    def work():
        import win32com.client
        dm = win32com.client.Dispatch("WIA.DeviceManager")
        out = []
        for i in range(1, dm.DeviceInfos.Count + 1):
            info = dm.DeviceInfos.Item(i)
            if info.Type == WIA_DEVICE_SCANNER:
                out.append((str(info.DeviceID), str(info.Properties.Item("Name").Value)))
        return out
    return _with_com(work)


def glass_size_mm(device_id: str | None = None) -> tuple[float, float] | None:
    """Største område skanneren kan ta, i mm (bredde, lengde)."""
    if not available():
        return None

    def work():
        props = _connect(device_id).Items.Item(1).Properties
        _set(props, P_HRES, 300)
        _set(props, P_VRES, 300)
        mx, my = _max(props, P_XEXT), _max(props, P_YEXT)
        return (mx / 300 * 25.4, my / 300 * 25.4) if mx and my else None
    return _with_com(work)


def scan(dpi: int = 300, mode: str = "gray", device_id: str | None = None,
         area_mm: tuple[float, float] | None = None) -> np.ndarray:
    """Skann (hele glassplata eller et utsnitt fra hjørnemerket) og returner bildet (BGR eller gråtone)."""
    if not available():
        raise ScannerError("Skanning via WIA fungerer bare på Windows.")
    import pywintypes

    def work():
        last_timing.clear()
        t0 = time.perf_counter()
        item = _connect(device_id).Items.Item(1)
        w, h = configure(item.Properties, dpi, mode, area_mm)
        t1 = time.perf_counter()
        fmts = _formats(item)
        # BMP er raskest (ingen PNG-koding etter skannet), men bare hvis driveren sier den kan det –
        # et mislykket forsøk kan ellers bety at siden skannes to ganger
        fmt = "bmp" if (not fmts or WIA_FORMAT_BMP in fmts) else "png"
        try:
            image = item.Transfer(WIA_FORMAT_BMP if fmt == "bmp" else WIA_FORMAT_PNG)
        except Exception:
            # Ta vare på hva skanneren var stilt inn på – det er det første som trengs for å finne feilen
            try:
                last_failure.clear()
                last_failure.update(time=time.strftime("%Y-%m-%d %H:%M:%S"), dpi=dpi, mode=mode, area_mm=area_mm,
                                    fmt=fmt, formats=_format_names(fmts), timing=dict(last_timing),
                                    props="\n".join(_describe_props(item.Properties)))
            except Exception:  # noqa: BLE001
                pass
            raise
        t2 = time.perf_counter()
        data = bytes(image.FileData.BinaryData)
        t3 = time.perf_counter()
        bmp_dpi = None
        if data[:2] == b"BM" and len(data) > 46:      # oppløsningen skanneren selv skrev i bildet
            ppm = int.from_bytes(data[38:42], "little")
            bmp_dpi = round(ppm * 0.0254) if ppm else None
        last_timing.update(connect=t1 - t0, transfer=t2 - t1, copy=t3 - t2, fmt=fmt, w=w, h=h,
                           bytes=len(data), dpi_file=bmp_dpi)
        return data
    try:
        data = _with_com(work)
    except pywintypes.com_error as e:
        raise ScannerError(explain(e)) from e

    t = time.perf_counter()
    arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
    if arr is None:
        raise ScannerError("Klarte ikke å lese bildet fra skanneren.")
    if arr.ndim == 3 and arr.shape[2] == 4:
        arr = cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR)
    if mode != "color" and arr.ndim == 3:
        arr = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)   # BMP i gråtone kan komme som 24 bit
    last_timing["decode"] = time.perf_counter() - t
    last_timing["lines"] = arr.shape[0]
    return arr


# ================================================================ skannerinfo til feilrapporter

def _format_names(fmts) -> str:
    return ", ".join(sorted(FORMAT_NAMES.get(str(f).upper(), str(f)) for f in fmts)) or "-"


def _short(v, n: int = 160) -> str:
    t = str(v)
    return t if len(t) <= n else t[:n] + "…"


def _describe_props(props) -> list[str]:
    """Alle WIA-egenskaper som tekst: id, navn, verdi og lovlige verdier."""
    lines = []
    for i in range(1, props.Count + 1):
        try:
            p = props.Item(i)
            pid, name = int(p.PropertyID), str(p.Name)
            try:
                val = "<liste>" if p.IsVector else _short(p.Value)
            except Exception:  # noqa: BLE001
                val = "?"
            extra = ""
            try:
                st = int(p.SubType)
                if st == 1:
                    extra = f"  [{p.SubTypeMin}–{p.SubTypeMax}, steg {p.SubTypeStep}]"
                elif st in (2, 3):
                    extra = "  [" + _short(",".join(str(v) for v in p.SubTypeValues), 200) + "]"
            except Exception:  # noqa: BLE001
                pass
            ro = " (kun lesing)" if getattr(p, "IsReadOnly", False) else ""
            lines.append(f"  {pid:5d} {name}: {val}{ro}{extra}")
        except Exception as e:  # noqa: BLE001
            lines.append(f"  ? (kunne ikke lese: {e})")
    return lines


def _pv(props, pid: int) -> str:
    p = _prop(props, pid)
    try:
        return str(p.Value) if p is not None else ""
    except Exception:  # noqa: BLE001
        return ""


def diagnose(device_id: str | None = None) -> dict:
    """Alt WIA forteller om skannerne: {"text": full liste, "summary": noen få linjer}. Kobler til skanneren,
    men skanner ikke. Kan ta noen sekunder for nettverksskannere."""
    if not available():
        return {"text": "Skannerinfo finnes bare på Windows.", "summary": "Skanner: (ikke Windows)"}

    def work():
        import win32com.client
        dm = win32com.client.Dispatch("WIA.DeviceManager")
        out, summary = [], []
        names = []
        for i in range(1, dm.DeviceInfos.Count + 1):
            d = dm.DeviceInfos.Item(i)
            kind = {1: "skanner", 2: "kamera", 3: "video"}.get(int(d.Type), str(d.Type))
            out.append(f"== WIA-enhet {i} ({kind}) ==")
            out += _describe_props(d.Properties)
            if int(d.Type) == WIA_DEVICE_SCANNER:
                names.append(_pv(d.Properties, P_DEV_NAME) or str(d.DeviceID))
        summary.append("WIA-skannere: " + (", ".join(names) if names else "ingen"))
        try:
            dev = _connect(device_id)
        except Exception as e:  # noqa: BLE001
            msg = str(e) if isinstance(e, ScannerError) else explain(e)
            out.append(f"Klarte ikke å koble til skanneren: {msg}")
            summary.append(f"Tilkobling feilet: {msg}")
            return {"text": "\n".join(out), "summary": "\n".join(summary)}
        dp = dev.Properties
        out.append("== Tilkoblet skanner ==")
        out += _describe_props(dp)
        summary.append(f"Tilkoblet: {_pv(dp, P_DEV_NAME)} ({_pv(dp, P_VEND_DESC)}) – {_pv(dp, P_DEV_DESC)}; "
                       f"WIA {_pv(dp, P_WIA_VERSION) or '?'}, driver {_pv(dp, P_DRIVER_VERSION) or '?'}"
                       + (f", fastvare {_pv(dp, P_FIRMWARE)}" if _pv(dp, P_FIRMWARE) else ""))
        caps = _pv(dp, P_DOC_CAPS)
        if caps:
            summary.append(f"Arkmater: egenskaper={caps} (1 mater, 2 glass, 4 tosidig), valgt={_pv(dp, P_DOC_SELECT)}")
        try:
            out.append("Kommandoer: " + ", ".join(str(c.Name) for c in dev.Commands))
            out.append("Hendelser (knapper): " + ", ".join(str(e.Name) for e in dev.Events))
        except Exception:  # noqa: BLE001
            pass

        def item_info(it, label):
            ip = it.Properties
            name = _pv(ip, P_ITEM_NAME) or label
            fm = _format_names(_formats(it))
            out.append(f"== Del {label}: {name} ==")
            out.append(f"  formater: {fm}")
            out.extend(_describe_props(ip))
            summary.append(f"Del {label} «{name}»: formater {fm}; dpi {_valid(ip, P_HRES)}; "
                           f"datatyper {_valid(ip, P_DATATYPE)}; bitdybde {_valid(ip, P_DEPTH)}; "
                           f"maks {_max(ip, P_XEXT)}x{_max(ip, P_YEXT)} px")
            try:
                for j in range(1, it.Items.Count + 1):        # WIA 2.0: glassplate/mater som underdeler
                    item_info(it.Items.Item(j), f"{label}.{j}")
            except Exception:  # noqa: BLE001
                pass

        for k in range(1, dev.Items.Count + 1):
            item_info(dev.Items.Item(k), str(k))
        return {"text": "\n".join(out), "summary": "\n".join(summary)}

    try:
        return _with_com(work)
    except Exception as e:  # noqa: BLE001
        return {"text": f"Skannerinfo feilet: {e}", "summary": f"Skannerinfo feilet: {e}"}


# ================================================================ skannertest (måler hva skanneren faktisk klarer)

TEST_DPIS = (150, 200, 300, 400, 600)
TEST_STRIPS_MM = (25, 75)        # to korte striper: forskjellen gir tid per mm, resten er oppstart
A4_MM = 297
P_OPT_HRES = 3090


class TestCancelled(Exception):
    pass


def _parse_valid(text: str) -> dict:
    """«50-600» (område) eller «75,150,300» (liste) -> {"kind", "min", "max", "values"}."""
    t = (text or "").strip()
    if "," in t or t.isdigit():
        vals = sorted({int(v) for v in t.split(",") if v.strip().isdigit()})
        return {"kind": "liste", "values": vals, "min": vals[0] if vals else 0, "max": vals[-1] if vals else 0}
    if "-" in t:
        a, _, b = t.partition("-")
        try:
            return {"kind": "område", "min": int(a), "max": int(b), "values": []}
        except ValueError:
            pass
    return {"kind": "ukjent", "min": 0, "max": 0, "values": []}


def res_allowed(caps: dict, dpi: int) -> bool:
    r = caps.get("res") or {}
    if r.get("kind") == "liste":
        return dpi in r.get("values", [])
    if r.get("kind") == "område":
        return r["min"] <= dpi <= r["max"]
    return True                       # vet ikke – prøv


def capabilities(device_id: str | None = None) -> dict:
    """Det driveren oppgir: lovlige oppløsninger, optisk oppløsning, største område, datatyper."""
    if not available():
        return {"res": {"kind": "ukjent"}, "name": ""}

    def work():
        dev = _connect(device_id)
        item = dev.Items.Item(1)
        ip = item.Properties
        out = {"name": _pv(dev.Properties, P_DEV_NAME), "res": _parse_valid(_valid(ip, P_HRES)),
               "optical": _pv(dev.Properties, P_OPT_HRES), "datatypes": _valid(ip, P_DATATYPE),
               "formats": _format_names(_formats(item))}
        _set(ip, P_HRES, 300)
        _set(ip, P_VRES, 300)
        mx, my = _max(ip, P_XEXT), _max(ip, P_YEXT)
        out["glass_mm"] = (round(mx / 300 * 25.4), round(my / 300 * 25.4)) if mx and my else None
        return out
    try:
        return _with_com(work)
    except Exception as e:  # noqa: BLE001
        msg = str(e) if isinstance(e, ScannerError) else explain(e)
        raise ScannerError(msg) from e


def _estimate(points: list) -> tuple[float, float]:
    """(mm, sekunder) for to eller flere striper -> (sekunder per mm, oppstartstid)."""
    if len(points) < 2:
        mm, t = points[0]
        return t / mm, 0.0
    (m1, t1), (m2, t2) = points[0], points[-1]
    per_mm = max(0.0, (t2 - t1) / (m2 - m1))
    return per_mm, max(0.0, t1 - per_mm * m1)


def speed_test(device_id: str | None = None, dpis=TEST_DPIS, strips=TEST_STRIPS_MM, color_dpi: int | None = 300,
               progress=None, cancelled=None, scan_fn=None, caps: dict | None = None) -> dict:
    """Skann korte striper (glasset kan være tomt) på hver oppløsning og mål tiden. Finner oppløsninger driveren
    ikke tar (feil eller annen dpi tilbake) og regner ut omtrent hvor lang tid en A4-side tar.

    Returnerer {"scanner", "caps", "results": [{"dpi", "mode", "ok", "status", "a4_s", "per_mm_s", "start_s",
    "dpi_actual"}], "time"}. scan_fn/caps kan byttes ut i tester."""
    scan_fn = scan_fn or scan
    caps = caps if caps is not None else capabilities(device_id)
    jobs = [(d, "gray") for d in dpis] + ([(color_dpi, "color")] if color_dpi else [])
    total = sum(len(strips) for _ in jobs)
    done = 0
    results = []
    for dpi, mode in jobs:
        row = {"dpi": dpi, "mode": mode, "ok": False, "status": "", "a4_s": None, "per_mm_s": None,
               "start_s": None, "dpi_actual": None}
        results.append(row)
        if not res_allowed(caps, dpi):
            row["status"] = "støttes ikke av driveren"
            done += len(strips)
            continue
        points = []
        for mm in strips:
            if cancelled and cancelled():
                raise TestCancelled()
            if progress:
                progress(done, total, f"{dpi} dpi {'farge' if mode == 'color' else 'gråtone'}, {mm} mm")
            try:
                img = scan_fn(dpi, mode, device_id, (999.0, float(mm)))
            except ScannerError as e:
                row["status"] = f"feilet: {e}"
                break
            t = dict(last_timing)
            done += 1
            secs = float(t.get("transfer") or 0.0)
            # hvilken oppløsning kom egentlig tilbake? (Brother m.fl. kan bytte den uten å si fra)
            actual = t.get("dpi_file") if isinstance(t.get("dpi_file"), int) and 50 <= t["dpi_file"] <= 4800 \
                else (t.get("dpi_read") or dpi)
            exp_w = (t.get("ext_wanted") or (None, None))[0]
            if img is not None and exp_w and abs(img.shape[1] - exp_w) / exp_w > 0.08:
                actual = round(dpi * img.shape[1] / exp_w)      # bredden passer ikke med oppløsningen
            row["dpi_actual"] = int(actual) if actual else None
            if img is not None and img.shape[0] > 1.5 * mm / 25.4 * (actual or dpi):
                row["note"] = "skanneren tar hele glasset uansett utsnitt"
            points.append((float(mm), secs))
        if progress:
            progress(done, total, "")
        if len(points) < len(strips):
            done += len(strips) - len(points)
            if not row["status"]:
                row["status"] = "feilet"
            continue
        per_mm, start = _estimate(points)
        row.update(per_mm_s=round(per_mm, 4), start_s=round(start, 2), a4_s=round(start + per_mm * A4_MM, 1))
        if row["dpi_actual"] and abs(row["dpi_actual"] - dpi) / dpi > 0.03:
            row["status"] = f"skanneren bruker {row['dpi_actual']} dpi i stedet"
        else:
            row["ok"] = True
            row["status"] = "ok"
    return {"scanner": caps.get("name", ""), "caps": caps, "results": results,
            "time": time.strftime("%Y-%m-%d %H:%M")}


def recommended(profile: dict | None) -> dict[int, dict]:
    """Oppløsninger (gråtone) som er verdt å vise etter en skannertest: de som virker, og som ikke er like trege
    som en høyere oppløsning (da får du bedre bilde for samme tid). {dpi: rad}"""
    if not profile:
        return {}
    rows = [r for r in profile.get("results", []) if r.get("mode") == "gray" and r.get("ok") and r.get("a4_s")]
    keep = {}
    for r in rows:
        dominated = any(o["dpi"] > r["dpi"] and o["a4_s"] <= r["a4_s"] * 1.05 for o in rows)
        if not dominated:
            keep[r["dpi"]] = r
    return keep


def profile_text(profile: dict) -> str:
    """Testresultatet som lesbar tekst (skannertest.txt og feilrapporten)."""
    lines = [f"Skannertest {profile.get('time', '')}: {profile.get('scanner', '')}"]
    caps = profile.get("caps") or {}
    r = caps.get("res") or {}
    lines.append(f"  driveren oppgir: oppløsning {r.get('kind')} {r.get('min')}-{r.get('max')} "
                 f"{r.get('values') or ''}, optisk {caps.get('optical') or '?'}, glass {caps.get('glass_mm')}, "
                 f"formater {caps.get('formats', '?')}")
    keep = recommended(profile)
    for row in profile.get("results", []):
        a4 = f"{row['a4_s']:.0f} s per A4" if row.get("a4_s") is not None else "-"
        tag = " (vises)" if row.get("mode") == "gray" and row["dpi"] in keep else ""
        note = f" – {row['note']}" if row.get("note") else ""
        lines.append(f"  {row['dpi']:>4} dpi {'farge ' if row['mode'] == 'color' else 'gråtone'}: {a4:>14}  "
                     f"{row.get('status', '')}{note}{tag}")
    return "\n".join(lines)
