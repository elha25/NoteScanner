"""2.5.0: skannertesten måler oppløsningene, og lista viser bare de som virker og lønner seg."""
import numpy as np

from tests.test_app import _pump, _window, home, qapp  # noqa: F401  (fixtures)

# Canon LiDE 300 målt hos Elias (ms per linje): 400 dpi er like tregt som 600
LIDE_MS = {(150, "gray"): 3.2, (200, "gray"): 5.5, (300, "gray"): 3.15, (400, "gray"): 6.9, (600, "gray"): 4.35,
           (300, "color"): 6.0}


def _fake_scan(ms, wrong=None, fail=()):
    from notescanner import scanner as S

    def scan(dpi, mode, dev, area):
        if dpi in fail:
            raise S.ScannerError("Skanneren svarte ikke på en innstilling.")
        real = (wrong or {}).get(dpi, dpi)                 # driveren bytter oppløsning uten å si fra
        lines = round(area[1] / 25.4 * real)
        width = round(216 / 25.4 * real)
        S.last_timing.clear()
        S.last_timing.update(transfer=1.2 + ms[(dpi, mode)] * lines / 1000, dpi_read=dpi,
                             ext_wanted=(round(216 / 25.4 * dpi), round(area[1] / 25.4 * dpi)))
        return np.zeros((lines, width), np.uint8)
    return scan


def _caps(res="50-600"):
    from notescanner import scanner as S
    return {"name": "CanoScan LiDE 300", "res": S._parse_valid(res), "optical": "2400", "glass_mm": (216, 297),
            "formats": "BMP"}


def test_speed_test_finds_slow_and_wrong_resolutions():
    from notescanner import scanner as S
    prof = S.speed_test(None, scan_fn=_fake_scan(LIDE_MS), caps=_caps())
    rows = {(r["dpi"], r["mode"]): r for r in prof["results"]}
    assert all(r["ok"] for r in rows.values())
    assert abs(rows[(300, "gray")]["a4_s"] - (1.2 + 3.15 * 3508 / 1000)) < 0.5
    assert sorted(S.recommended(prof)) == [150, 300, 600]          # 200 og 400 er like trege som en høyere
    text = S.profile_text(prof)
    assert "400 dpi gråtone" in text and "(vises)" in text

    # Brother-lignende: driveren gir 300 når du ber om 400, og 600 feiler
    bro = S.speed_test(None, scan_fn=_fake_scan(LIDE_MS, wrong={400: 300}, fail=(600,)), caps=_caps())
    r400 = next(r for r in bro["results"] if r["dpi"] == 400)
    r600 = next(r for r in bro["results"] if r["dpi"] == 600)
    assert not r400["ok"] and "300 dpi i stedet" in r400["status"]
    assert not r600["ok"] and r600["status"].startswith("feilet")
    assert 400 not in S.recommended(bro) and 600 not in S.recommended(bro)


def test_speed_test_respects_driver_list_and_cancel():
    import pytest
    from notescanner import scanner as S
    prof = S.speed_test(None, scan_fn=_fake_scan(LIDE_MS), caps=_caps("75,150,300,600"), color_dpi=None)
    assert next(r for r in prof["results"] if r["dpi"] == 400)["status"] == "støttes ikke av driveren"
    with pytest.raises(S.TestCancelled):
        S.speed_test(None, scan_fn=_fake_scan(LIDE_MS), caps=_caps(), cancelled=lambda: True)


def test_app_offers_test_and_filters_resolutions(qapp, home, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from notescanner import scanner as S
    w = _window(monkeypatch, QMessageBox.No)
    assert _pump(qapp, lambda: w._session_ready, 20)
    assert [w.dpi.itemData(i) for i in range(w.dpi.count())] == [150, 200, 300, 400, 600]   # før testen: alle
    monkeypatch.setattr(S, "available", lambda: True)
    real = S.speed_test
    monkeypatch.setattr(S, "speed_test", lambda dev, progress=None, cancelled=None: real(
        dev, scan_fn=_fake_scan(LIDE_MS), caps=_caps(), progress=progress, cancelled=cancelled))
    w.dpi.setCurrentIndex(w.dpi.findData(400))
    w._scanner_found([("dev1", "CanoScan LiDE 300")])
    assert w.test_bar.isVisibleTo(w)                               # ny skanner -> tilbud om test
    w.run_scanner_test()
    assert _pump(qapp, lambda: not w._testing, 30)
    assert not w.test_bar.isVisibleTo(w)
    assert [w.dpi.itemData(i) for i in range(w.dpi.count())] == [150, 300, 600]
    assert w.dpi.currentData() == 600                              # 400 var valgt -> nærmeste over
    assert "s per A4" in w.dpi.itemText(w.dpi.findData(300))
    assert w._profile("CanoScan LiDE 300")["results"]
    # ny start: profilen gjelder fortsatt, og testen tilbys ikke på nytt
    w._session_ready = False
    w.close()
    w2 = _window(monkeypatch, QMessageBox.No)
    w2._scanner_found([("dev1", "CanoScan LiDE 300")])
    assert [w2.dpi.itemData(i) for i in range(w2.dpi.count())] == [150, 300, 600]
    assert not w2.test_bar.isVisibleTo(w2)
    w2._session_ready = False
    w2.close()


def test_not_now_is_remembered(qapp, home, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from notescanner import scanner as S
    w = _window(monkeypatch, QMessageBox.No)
    monkeypatch.setattr(S, "available", lambda: True)
    w._scanner_found([("dev9", "HP Color LaserJet MFP M277dw")])
    assert w.test_bar.isVisibleTo(w)
    w._test_later()
    w._scanner_found([("dev9", "HP Color LaserJet MFP M277dw")])
    assert not w.test_bar.isVisibleTo(w)
    w._session_ready = False
    w.close()
