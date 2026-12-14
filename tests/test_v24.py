"""2.4.0: skånsom gråtone, råskann til feilrapporter, skannerinfo og anonymisering."""
import json
import os
import time
import zipfile

import cv2
import numpy as np

from tests.synth import make_page, scanned
from tests.test_app import _pump, _window, _write, home, qapp  # noqa: F401  (fixtures)


def _ink_px(img, thr=128):
    return int((img < thr).sum())


def test_gray_keeps_stroke_width_and_black_ink():
    """Gråtone skal ikke gjøre strekene fetere (det er det som gjør notene vanskelige å lese)."""
    from notescanner import processing as proc
    clean = make_page(300, systems=5)
    raw = scanned(clean, 300, faint=0.55, paper=225)          # blekt trykk på gulnet papir
    raw = cv2.GaussianBlur(raw, (0, 0), 0.6)                   # et ekte skann har myke kanter
    out = proc.enhance(raw, 300, "gray", 5)
    ratio = _ink_px(out) / max(1, _ink_px(clean))
    assert 0.8 <= ratio <= 1.3, ratio
    assert np.percentile(out, 50) == 255                       # papiret er hvitt
    assert np.percentile(out[clean < 60], 50) <= 40            # blekkets kjerne er svart
    assert np.percentile(out[clean < 60], 90) <= 90            # også tynne notelinjer er mørke
    # og myke kanter er beholdt (ikke bare 0 og 255)
    mid = ((out > 40) & (out < 215)).sum()
    assert mid > 0.05 * _ink_px(clean)


def test_gray_strength_darkens():
    from notescanner import processing as proc
    raw = scanned(make_page(300, systems=4), 300, faint=0.6)
    light, dark = proc.enhance(raw, 300, "gray", 1), proc.enhance(raw, 300, "gray", 9)
    assert dark.mean() < light.mean()


def test_upscale_lowres():
    from notescanner import app as A
    img = np.full((800, 600), 255, np.uint8)
    up, dpi = A.upscale_lowres(img, 200)
    assert dpi == 300 and up.shape == (1200, 900)
    same, dpi2 = A.upscale_lowres(img, 300)
    assert dpi2 == 300 and same is img
    tiny, d3 = A.upscale_lowres(np.zeros((10, 10), np.uint8), 100)
    assert d3 == 100 and tiny.shape == (10, 10)


def test_sanitize_hides_network_addresses():
    from notescanner import paths
    t = ("Port: http://192.168.1.50:80/WebServices/Device  [2001:db8::5]:80  MAC 3C:52:82:AB:CD:EF  "
         "fe80::1c2d:3e4f:5a6b:7c8d%12  uuid:16a65700-007c-1000-bb49-3c5282abcdef  Driver 10.0.19041.1  "
         "kl. 21:58:00  {6BDD1FC6-810F-11D0-BEC7-08002BE2092F}\\0003")
    out = paths.sanitize(t)
    for secret in ("192.168.1.50", "2001:db8::5", "3C:52:82:AB:CD:EF", "fe80::", "3c5282abcdef"):
        assert secret not in out, secret
    for keep in ("10.0.19041.1", "21:58:00", "{6BDD1FC6-810F-11D0-BEC7-08002BE2092F}"):
        assert keep in out, keep


def test_describe_props_and_diagnose_off_windows():
    from notescanner import scanner

    class P:
        def __init__(self, pid, name, val, st=0, lo=None, hi=None, step=None, vals=None, ro=False):
            self.PropertyID, self.Name, self.Value, self.SubType = pid, name, val, st
            self.SubTypeMin, self.SubTypeMax, self.SubTypeStep, self.SubTypeValues = lo, hi, step, vals or []
            self.IsReadOnly, self.IsVector = ro, False

    class Props:
        def __init__(self, items):
            self.items = items
            self.Count = len(items)

        def Item(self, i):
            return self.items[i - 1]

    lines = scanner._describe_props(Props([P(6147, "Horizontal Resolution", 300, 2, vals=[75, 150, 300, 600]),
                                           P(6151, "Horizontal Extent", 2550, 1, 1, 2550, 1, ro=False),
                                           P(3, "Manufacturer", "Hewlett-Packard", ro=True)]))
    text = "\n".join(lines)
    assert "75,150,300,600" in text and "1–2550" in text and "Hewlett-Packard (kun lesing)" in text
    if not scanner.available():
        d = scanner.diagnose()
        assert d["summary"] and d["text"]


def test_bugreport_zip_with_and_without_scans(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTESCANNER_HOME", str(tmp_path / "home"))
    from notescanner import bugreport, paths
    paths.append_log("skannelogg.txt", "test 192.168.0.9\n")
    plain = bugreport.save_zip("9.9.9", "sys", folder=tmp_path, scanner_text="Port http://10.0.0.7/x")
    with zipfile.ZipFile(plain) as z:
        names = z.namelist()
        assert "skannerinfo.txt" in names and not any(n.endswith((".png", ".jpg")) for n in names)
        assert "10.0.0.7" not in z.read("skannerinfo.txt").decode()
        assert "192.168.0.9" not in z.read("skannelogg.txt").decode()
    raw = tmp_path / "r1.jpg"
    raw.write_bytes(b"\xff\xd8jpeg")
    time.sleep(1.1)        # nytt filnavn (sekunder i navnet)
    withimg = bugreport.save_zip("9.9.9", "sys", folder=tmp_path,
                                 entries=[("side-001/ferdig.png", b"png"), ("raaskann/r1.jpg", raw)])
    assert "med-skann" in withimg.name
    with zipfile.ZipFile(withimg) as z:
        assert z.getinfo("raaskann/r1.jpg").compress_type == zipfile.ZIP_STORED
        assert "LES_MEG.txt" in z.namelist()
    full = bugreport.with_scanner("sys", "Tilkoblet: HP x " + "y" * 3000)
    assert len(full) < bugreport.MAX_SUMMARY + 100


def test_raw_scans_follow_pages(qapp, home, monkeypatch):
    """Råskannet lagres, følger sidene (også når en bokside deles i sanger), overlever økta og havner i
    feilrapport-fila – bare én gang selv om flere sider deler det."""
    from PySide6.QtWidgets import QMessageBox
    from notescanner import paths
    from tests.synth import make_songbook_page
    w = _window(monkeypatch, QMessageBox.No)
    assert _pump(qapp, lambda: w._session_ready, 20)
    assert w.keep_raw.isChecked()
    page = scanned(make_songbook_page(300), 300, canvas_mm=(216, 152), offset_mm=(3, 2))
    w.import_file(_write(str(home), "bok.png", page))
    assert _pump(qapp, lambda: len(w.pages) >= 2 and all(p.ocr_state != "pending" for p in w.pages))
    refs = {r for p in w.pages for r in p.raws}
    assert len(refs) == 1, refs
    ref = refs.pop()
    assert (paths.raw_dir() / ref).exists()
    meta = json.loads((paths.raw_dir() / ref).with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["kilde"] == "bok.png" and meta["dpi"] == 300
    entries = w._bug_entries(list(w.pages))
    assert sum(1 for a, _ in entries if a.startswith("raaskann/") and a.endswith(".jpg")) == 1
    assert any(a.endswith("info.json") for a, _ in entries)
    # gammelt og ubrukt råskann ryddes, det som er i bruk blir liggende
    old = paths.raw_dir() / "r1_0.jpg"
    old.write_bytes(b"x")
    os.utime(old, (time.time() - 20 * 86400,) * 2)
    os.utime(paths.raw_dir() / ref, (time.time() - 20 * 86400,) * 2)
    w._purge_raw()
    assert not old.exists() and (paths.raw_dir() / ref).exists()
    # økta husker råskannet
    w._flush_session()
    data = json.loads((paths.session_dir() / "session.json").read_text(encoding="utf-8"))
    assert all(it["raws"] == [ref] for it in data["pages"])
    w._session_ready = False
    w.close()
    w2 = _window(monkeypatch, QMessageBox.Yes)
    assert _pump(qapp, lambda: w2._session_ready, 20)
    assert all(p.raws == [ref] for p in w2.pages)
    w2._session_ready = False
    w2.close()


def test_keep_raw_off(qapp, home, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from notescanner import paths
    w = _window(monkeypatch, QMessageBox.No)
    assert _pump(qapp, lambda: w._session_ready, 20)
    w.keep_raw.setChecked(False)
    w.import_file(_write(str(home), "a.png", scanned(make_page(300, systems=3), 300)))
    assert _pump(qapp, lambda: len(w.pages) == 1 and w.pages[0].ocr_state != "pending")
    assert w.pages[0].raws == [] and not list(paths.raw_dir().glob("*.jpg"))
    w._session_ready = False
    w.close()


def test_lowres_import_is_upscaled(qapp, home, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    w = _window(monkeypatch, QMessageBox.No)
    assert _pump(qapp, lambda: w._session_ready, 20)
    img = scanned(make_page(200, systems=4), 200)
    p = os.path.join(str(home), "lav.png")
    from PIL import Image
    Image.fromarray(img).save(p, dpi=(200, 200))
    w.import_file(p)
    assert _pump(qapp, lambda: len(w.pages) == 1 and w.pages[0].ocr_state != "pending")
    assert w.pages[0].dpi == 300
    w._session_ready = False
    w.close()


def test_bw_setting_switches_to_gray_once(qapp, home, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from notescanner import app as A
    s = A._make_settings()
    s.setValue("result_mode", "bw")
    s.remove("gray_default_v24")
    s.sync()
    w = _window(monkeypatch, QMessageBox.No)
    assert w.mode == "gray" and w._mode_switched
    w.mode_seg.setValue("bw")
    w._save_settings()
    w._session_ready = False
    w.close()
    w2 = _window(monkeypatch, QMessageBox.No)
    assert w2.mode == "bw" and not w2._mode_switched       # valget ditt etterpå blir stående
    w2._session_ready = False
    w2.close()


def test_report_bug_zip_flow(qapp, home, monkeypatch):
    """Hele «Rapporter feil» → «Lagre feilrapport-fil» med siden som vises."""
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QDialog, QMessageBox, QPushButton
    from notescanner import paths
    w = _window(monkeypatch, QMessageBox.No)
    assert _pump(qapp, lambda: w._session_ready, 20)
    w.import_file(_write(str(home), "a.png", scanned(make_page(300, systems=3), 300)))
    assert _pump(qapp, lambda: len(w.pages) == 1 and w.pages[0].ocr_state != "pending")
    docs = home / "dok"
    monkeypatch.setattr(paths, "documents_dir", lambda: docs)
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda *a, **k: True))

    def fake_exec(dlg):
        next(b for b in dlg.findChildren(QPushButton) if b.text() == "Lagre feilrapport-fil").click()
        return 1
    monkeypatch.setattr(QDialog, "exec", fake_exec)
    w.report_bug()
    assert _pump(qapp, lambda: docs.exists() and list(docs.glob("*.zip")), 60)
    z = zipfile.ZipFile(next(docs.glob("*.zip")))
    names = z.namelist()
    assert "side-001/ferdig.png" in names and "side-001/info.json" in names
    assert any(n.startswith("raaskann/") and n.endswith(".jpg") for n in names)
    assert "skannerinfo.txt" in names and "system.txt" in names
    assert "== skanner ==" in z.read("system.txt").decode("utf-8")
    w._session_ready = False
    w.close()


def test_sanitize_keeps_version_numbers():
    from notescanner import paths
    assert paths.sanitize("PySide6 6.8.0.2, driver 1.0.0.12") == "PySide6 6.8.0.2, driver 1.0.0.12"
    assert "84.210.3.4" not in paths.sanitize("http://84.210.3.4:80/scan og IP: 84.210.3.4")


def test_update_starts_installer_after_download(qapp, home, monkeypatch):
    """«Oppdater nå»: når nedlastingen er ferdig, skal installasjonen startes og appen lukkes. (I 2.4.0 og eldre
    ble det tolket som «Avbryt» at nedlastingsvinduet lukket seg, så ingenting skjedde.)"""
    from pathlib import Path
    from PySide6.QtWidgets import QApplication, QMessageBox
    from notescanner import updater
    w = _window(monkeypatch, QMessageBox.No)
    assert _pump(qapp, lambda: w._session_ready, 20)
    called = {}
    monkeypatch.setattr(updater, "can_self_update", lambda: True)
    monkeypatch.setattr(updater, "download", lambda rel, cb: (cb(50, 100), cb(100, 100), Path("Setup.exe"))[2])
    monkeypatch.setattr(updater, "launch_installer", lambda path, pid=None: called.update(path=path))
    monkeypatch.setattr(QApplication, "quit", staticmethod(lambda: called.update(quit=True)))
    w._release = updater.Release("9.9.9", "", "https://example.invalid", "https://example.invalid/s.exe",
                                 "https://example.invalid/s.exe.sha256", 100)
    w.install_update()
    assert _pump(qapp, lambda: called.get("quit"), 20), called
    assert called["path"] == Path("Setup.exe")
    w._session_ready = False
    w.close()


def test_update_cancel_does_not_install(qapp, home, monkeypatch):
    import threading
    from pathlib import Path
    from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog
    from notescanner import updater
    w = _window(monkeypatch, QMessageBox.No)
    assert _pump(qapp, lambda: w._session_ready, 20)
    called, go = {}, threading.Event()
    monkeypatch.setattr(updater, "can_self_update", lambda: True)
    monkeypatch.setattr(updater, "download", lambda rel, cb: (go.wait(10), Path("Setup.exe"))[1])
    monkeypatch.setattr(updater, "launch_installer", lambda path, pid=None: called.update(path=path))
    monkeypatch.setattr(QApplication, "quit", staticmethod(lambda: called.update(quit=True)))
    w._release = updater.Release("9.9.9", "", "https://example.invalid", "https://example.invalid/s.exe",
                                 "https://example.invalid/s.exe.sha256", 100)
    w.install_update()
    qapp.processEvents()
    dlg = next(d for d in w.findChildren(QProgressDialog) if d.isVisible())
    from PySide6.QtWidgets import QPushButton
    next(b for b in dlg.findChildren(QPushButton) if b.text() == "Avbryt").click()   # Avbryt under nedlastingen
    go.set()
    _pump(qapp, lambda: False, 2)
    assert "path" not in called and "quit" not in called
    w._session_ready = False
    w.close()


def test_launch_installer_waits_for_app(monkeypatch, tmp_path):
    """Windows: installasjonen startes først når appens prosess er borte (PowerShell Wait-Process)."""
    import subprocess
    import sys
    from notescanner import updater
    seen = {}
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(subprocess, "Popen", lambda args, **k: seen.update(args=args))
    monkeypatch.setattr(updater.os.path, "exists", lambda p: True)
    exe = tmp_path / "Ny mappe" / "NoteScanner-Setup-9.9.9.exe"
    updater.launch_installer(exe, pid=4242)
    script = seen["args"][-1]
    assert "Wait-Process -Id 4242" in script and f"'{exe}'" in script and "'/SILENT'" in script


def test_saved_400_dpi_kept_without_scanner_test(qapp, home, monkeypatch):
    """2.5.0: 400 dpi er tilbake; det er skannertesten som tar bort oppløsninger som ikke lønner seg."""
    from PySide6.QtWidgets import QMessageBox
    from notescanner import app as A
    s = A._make_settings()
    s.setValue("dpi", 400)
    s.sync()
    w = _window(monkeypatch, QMessageBox.No)
    assert w.dpi.currentData() == 400
    w._session_ready = False
    w.close()


def test_sanitize_wia_user_name(monkeypatch):
    from notescanner import paths
    monkeypatch.setenv("USERNAME", "kari")
    monkeypatch.setenv("COMPUTERNAME", "DESKTOP-AB12")
    out = paths.sanitize(r"User Name: DESKTOP-AB12\kari  \karianne")
    assert "kari " not in out and "DESKTOP-AB12" not in out and r"\karianne" in out
