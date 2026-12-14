# NoteScanner – kontekst for Claude Code og andre utviklere

Windows-skrivebordsapp (Python + PySide6) for å skanne musikknoter til PDF. Brukeren bulk-skanner mange ark
(knapp på skanneren eller mellomrom) → hver side rettes opp, beskjæres og forbedres → en OCR-tråd leser
tittelfeltet og deler sidene i dokumenter (tittelside = nytt dokument, ellers fortsettelse) → brukeren sjekker
lista til venstre og lagrer ett eller alle dokumenter som separate PDF-er. UI-tekster og kommentarer er på norsk.

## Struktur
- `NoteScanner.pyw` – oppstart (pythonw, uten konsollvindu). I den installerte versjonen er dette `NoteScanner.exe`.
- `notescanner/__init__.py` – `__version__` (eneste sted versjonen står; release-workflowen sjekker at taggen stemmer).
- `notescanner/paths.py` – alle mapper: data (`%LOCALAPPDATA%\NoteScanner`, eller `NOTESCANNER_HOME` i tester),
  økt, «Lagret nylig», råskann (`raw_dir()` = `raaskann/`), logg (`logg/feillogg.txt`, `skannelogg.txt`,
  `skannerinfo-feil.txt`, `krasj.txt`), ressurser i exe-en (`resource()` bruker `sys._MEIPASS`), og `sanitize()`
  som fjerner brukernavn, maskinnavn, MAC/UUID og IP-adresser (private alltid, andre bare i adressesammenheng –
  versjonsnumre som 6.8.0.2 beholdes) fra tekst i feilrapporter.
- `notescanner/app.py` – GUI (mørkt tema), én instans via QLocalServer + QLockFile, mappeovervåking.
  Tråder: ScanWorker (WIA) → ProcessThread (deskew/crop/enhance/komprimering, i rekkefølge) → OcrThread;
  SaveThread lager PDF-ene i bakgrunnen. Hovedtråden gjør bare lette ting.
  - Minne: `Page.png` er komprimert PNG; `Page.img` pakker ut via en LRU-cache på 4 sider. Angrehistorikk
    `(png, bw, last_op, join, orig)`, `HISTORY_STEPS = 8`; råskannet ligger som JPEG q95.
  - Dokumentmodell: `self.pages` er én flat liste; en side med `page.meta` (DocMeta) starter et dokument.
    `DocMeta.rev/saved_rev` = lagret-status. `page.manual` = brukeren har delt/slått sammen/flyttet –
    `_regroup()` endrer ikke grupperingen da. `page.hidden_meta` tar vare på et dokument mens «Én bok» er valgt.
    Sletting/flytting gir dokumentets meta videre til neste side, så dokumenter aldri slås sammen ved et uhell.
  - Oppdeling `auto` (tittelside = nytt dokument) eller `book` (alt i én PDF, titler → bokmerker via `_sections`).
    `Page.section` = sangnavn brukeren har skrevet (None = fra OCR, "" = ikke bokmerke).
  - Økta autolagres atomisk (p{id}.png + t{id}.png + o{id}.jpg + session.json) i `paths.session_dir()`.
    VIKTIG: `_session_ready` er False til `_offer_restore` er ferdig – `_flush_session` gjør ingenting før det.
    En økt som ikke kan leses flyttes til `session-uleselig-<tid>`; «Nei» flytter den til `forkastet/<tid>`.
    Begge slettes etter 14 dager. Side-id-er fortsetter fra høyeste id på disk (`_advance_ids`).
  - «Lagret nylig»: `remove_saved` flytter lagrede dokumenter til `paths.archive_dir()/<ms>_<id>/`;
    `_purge_archive` sletter etter `ARCHIVE_DAYS` (14). `restore_archived` legger sidene tilbake.
  - «Skann siden på nytt» (Shift+Mellomrom): `scan_page(replace_id=…)`, køen `_scan_queue`.
  - Råskann: `ProcessThread.work` lagrer bildet urørt med `store_raw` (JPEG 95 + .json med dpi, skanner, tider fra
    `scanner.last_timing`, innstillinger) FØR `upscale_lowres` (under 290 dpi -> 300 dpi, Lanczos) og
    `process_scan`. `Page.raws` = filnavn i `paths.raw_dir()`; delte sanger arver dem, Ctrl+J slår dem sammen,
    økt og «Lagret nylig» husker dem. `_purge_raw` sletter filer eldre enn ARCHIVE_DAYS som ingen side bruker.
    Valget `keep_raw` («Ta vare på råskann») ligger i `_opts()`.
  - «Rapporter feil» (`report_bug`): GitHub-sak (aldri bilder) eller zip (`_bug_entries`: ferdig.png,
    delbehandlet.jpg, info.json per side, råskann én gang). Skannerinfo hentes i bakgrunnen (`_scanner_diag`,
    gir opp etter 25 s, aldri mens den skanner). `_scan_failed` skriver `skannerinfo-feil.txt`.
  - 2.4.0 bytter «result_mode» bw -> gray én gang (`gray_default_v24`).
  - Ctrl+J `join_with_previous_image` limer to sider til ett bilde. CropView beskjærer når museknappen slippes.
  - *Flere valg*: skannervalg, «Koble skannerknappen», «Se etter ny versjon», automatisk oppdatering,
    «Rapporter feil». `--selftest` (brukes av release-workflowen på exe-en), `--registrer-knapp`, `--fjern-knapp`.
- `notescanner/updater.py` – GitHub releases/latest → `Release`; laster ned `NoteScanner-Setup-x.y.z.exe`,
  sjekker SHA-256 mot `.exe.sha256` og starter Inno Setup stille når appens prosess er borte (PowerShell
  `Wait-Process -Id <pid>`, ellers cmd + ping). OBS: `QProgressDialog.close()` sender `canceled` – derfor
  `state["finished"]` i `install_update` (feilen gjorde at 2.4.0 og eldre aldri startet installasjonen).
- `notescanner/bugreport.py` – systeminfo + skannerinfo (`with_scanner`, maks 1500 tegn) + loggutdrag
  (anonymisert) → forhåndsutfylt GitHub-sak (`feil.yml`), URL under 7000 tegn, eller zip i Dokumenter
  (`save_zip(entries=…)` med skann: «-med-skann» i navnet, LES_MEG.txt, bilder lagres ukomprimert i zip-en).
  Utviklerens e-post skal ikke stå i appen eller repoet.
- `notescanner/button.py` – registrering av skannerknappen (WIA-hendelser, krever administrator).
- `notescanner/theme.py` / `icons.py` – farger, QSS og SVG-strekikoner (QtSvg).
- `notescanner/scanner.py` – WIA-skanning med pywin32. BMP-overføring hvis driveren støtter det (ellers PNG),
  datatype/bitdybde settes eksplisitt, oppløsningen leses tilbake (noen drivere avviser/nullstiller den) og appen
  bruker faktisk dpi. `explain()` gjør WIA-feilkoder om til norsk tekst. Tider i `last_timing` → `skannelogg.txt`.
  COM-arbeid skjer i indre funksjoner via `_with_com`. `diagnose()` lister alle WIA-egenskaper for enheter og
  deler (glassplate/mater, også WIA 2.0-underdeler) med lovlige verdier – `text` til zip-fila, `summary` til
  GitHub-saken. Feiler `Transfer`, lagres innstillingene i `last_failure`.
  Skannertest: `capabilities()` (lovlige oppløsninger, optisk, glass), `speed_test()` skanner striper på 25 og
  75 mm per oppløsning (+ farge 300) og regner ut start + tid per mm -> sekunder per A4; feil dpi tilbake (bredden
  eller fila) og feil merkes. `recommended()` beholder oppløsninger som virker og ikke er like trege som en høyere.
  `profile_text()` til `skannertest.txt`. Appen lagrer profilen per skannernavn (`skannerprofil/<navn>`),
  `_fill_dpi` bygger oppløsningslista fra den, `test_bar` tilbyr testen for nye skannere (`skannertest_spurt/`). `SCAN_IDLE` får bakgrunnstrådene til å vente mens
  skanneren går, så hodet ikke stopper opp.
- `notescanner/processing.py` – bildebehandling:
  - `content_bbox`: blekkmaske med bakgrunnsutjevning, kantfiltre (papirkant/lokkant `_drop_side_lines`, tynne
    streker ≤ 6 mm langs kanten, skygge fra ryggen `_edge_shadow`, brett/gutter), og `_main_page` som fjerner en
    stripe av nabosiden (blokk bak en brett som er mørkere enn papiret på begge sider, eller en liten avskåret
    blokk ute i kanten). Bleke sider prøves på nytt med `FAINT_FLOOR`.
  - `song_splits`/`find_staves` (alltid i 300 dpi): ny sang midt på siden når feltet mellom to systemer er
    A) ≥ 18 mm og ≥ 1,8 × vanlig mellomrom, med høy tekst og ingen notelinjer (`_has_staff`), eller
    B) ≥ 15 mm med en midtstilt overskrift (`_centered_heading`) som ser ut som «12. Tittel» (`_numbered`) –
    sangbøker med mange korte sanger per side. B uten nummer godtas bare når siden har minst to slike.
    Blekk utenfor notebredden ignoreres. `app.resplit` + `MainWindow._resplit` deler sider i ettertid (K).
  - `detect_skew` (Hough på notelinjer; under tre linjer = ingen rotasjon), `enhance`, `despeckle`.
  - `enhance` gray (standard): `_flatten` + lineær kurve, svartpunkt = blekkets kjerne + 0,6·styrke mot papiret,
    hvitpunkt 236−16·styrke. INGEN `_thin_line_depth` i gråtone – den gjorde strekene fete og ga glorier på
    lavoppløste skann. bw: `_thin_line_depth` + bratt kurve. color: `_color_levels`. `MIN_SIDE`: bittesmå bilder går uendret gjennom.
- `notescanner/ocr.py` – finner tittelfeltet over første notesystem, kjører OCR, tolker tittel/stemme/komponist.
  - Motorer i rekkefølge: winrt-pakker (valgfritt) → `winocr.ps1` via Windows PowerShell 5.1 (standard) →
    Tesseract. Tomt/ugyldig svar fra PowerShell er en feil (ikke «ingen tekst»), og logges.
  - `parse()`: `_prepare` deler linjer ved stort mellomrom/høydehopp og slår sammen biter; tittel = størst skrift,
    gjerne midtstilt. En linje som starter med komponist-/gradsord («By the Rivers…», «Mr. Sandman») er tittel
    bare når den er klart størst og midtstilt. Tempo-/sjangerord («Largo», «Air») godtas når de er klart
    størst (`Suggestion.title_ok`). `nice_title` lager «Sjanger - Navn» i tittel-stil.
  - `Suggestion.is_title_page`: tittel med skrift ≥ 4,5 mm ELLER ≥ 2,5 × notelinjeavstand, og felt ≥ 10 mm –
    eller nummerert sang («12. Tittel», ≥ 2,5 mm, felt ≥ 6 mm). Sangnummeret beholdes i tittelen;
    `same_title` regner ulike nummer som ulike sanger.
- `notescanner/pdfout.py` – img2pdf rett til en midlertidig fil, bokmerker med pikepdf, så `os.replace`.
  A4 faktisk størrelse / fyll / som beskåret. Svart-hvitt som én-stripe CCITT G4.

## Bygg og publisering
- `packaging/NoteScanner.spec` (PyInstaller onedir, img2pdf som .py-fil pga. LGPL), `packaging/installer.iss`
  (Inno Setup, per bruker, `AppMutex=NoteScannerAppMutex`), `make_icon.py`, `make_version_info.py`,
  `release_notes.py` (leser avsnittet for versjonen i `CHANGELOG.md`).
- `.github/workflows/ci.yml` – tester på Windows og Linux. `release.yml` – på tag `v*` eller «Run workflow»: tester, bygger exe,
  kjører `--selftest` på den, lager installasjonsfil + portable zip + sjekksummer og publiserer en GitHub-versjon.
- Ny versjon: oppdater `notescanner/__init__.py` og `CHANGELOG.md`, push til main, og kjør «Ny versjon» under
  Actions (`gh workflow run release.yml`) – eller push en tag `vX.Y.Z`. Jobben lager taggen selv.

## Kommandoer
- Installer avhengigheter: `python -m pip install -r requirements.txt -r requirements-dev.txt`
- Tester: `python -m pytest` (syntetiske noter i `tests/synth.py` – aldri ekte, opphavsrettsbeskyttede noter i repoet)
- Røyktest av alt unntatt skanning: `python selvtest.py`
- Start: `python NoteScanner.pyw` (eller `start.bat`)
