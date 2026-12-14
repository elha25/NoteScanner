# Endringer

## 2.5.0

- **Test skanneren:** appen skanner korte striper på 150, 200, 300, 400 og 600 dpi (og farge 300) og måler
  tiden. Glasset kan være tomt. Etterpå viser oppløsningslista bare det som virker og lønner seg, med omtrentlig
  tid per A4-side – f.eks. «300 dpi – anbefalt · ca. 11 s per A4». En oppløsning som tar like lang tid som en
  høyere (400 dpi på Canon LiDE 300 tar like lang tid som 600), eller som skanneren ikke klarer eller bytter ut
  med en annen, tas bort. Testen tilbys første gang en ny skanner kobles til, og ligger under *Flere valg*.
  Resultatet lagres per skanner og følger med i feilrapporter.
- **400 dpi er tilbake** for skannere som ikke er testet – den kan virke fint på andre skannere enn LiDE 300.

## 2.4.2

- **400 dpi er tatt bort fra listen.** Canon LiDE 300 skanner like sakte på 400 dpi som på 600 dpi: rundt
  30 sekunder for en A4-side, mot rundt 11 på 300 dpi. I gråtone ser 300 dpi like bra ut som 400. Hadde du
  valgt 400, brukes 300.
- Brukernavnet i skannerinfoen («PC\\bruker») fjernes nå også fra feilrapporten.

## 2.4.1

- **«Oppdater nå» gjorde ingenting etter nedlastingen.** Når nedlastingsvinduet lukket seg, ble det tolket som
  at du hadde trykket *Avbryt*, så installasjonen ble aldri startet. Nå startes den, og den venter til appen
  faktisk har lukket seg før den installerer. Har du 2.4.0 eller eldre, må du installere 2.4.1 selv én gang
  (last ned `NoteScanner-Setup-2.4.1.exe` fra GitHub) – etter det virker *Oppdater nå*.
- Oppdateringene skrives til `oppdatering.txt` i loggmappa.

## 2.4.0

- **Gråtone er nå standard – og lettere å lese.** Gråtone gjør papiret hvitt og blekket svart, men beholder de
  myke kantene fra skannet og gjør ikke strekene tykkere. Noter, bjelker og fortegn klumper seg ikke sammen, og
  sidene ser ut som originalen – også blekt trykk og små lommebøker. Har du brukt svart-hvitt, byttes resultatet
  til gråtone én gang når du starter 2.4.0 (du kan bytte tilbake under *Skanning*). Sider som allerede ligger i
  lista endres ikke; bruk *Flere valg → Bruk resultat på alle sider* for å gjøre dem om.
- **Lavoppløste skann og bilder** (under 300 dpi, f.eks. 200 dpi) skaleres opp til 300 dpi før de rettes opp og
  forbedres. Det gir glattere streker.
- **Råskann tas vare på i 14 dager**, slik de kom fra skanneren, så de kan sendes med en feilrapport hvis
  beskjæring, oppdeling eller forbedring blir feil. Kan slås av under *Flere valg*.
- **Rapporter feil** tar nå med **skannerinfo**: modell, driver, hva skanneren støtter (oppløsninger, formater,
  glassplate/mater) og hvordan den var stilt inn hvis en skanning feilet. Nettverksadresser fjernes.
- **Feilrapport-fil med skann:** velg å ta med siden som vises, hele dokumentet eller alle sidene. Fila får
  råskann, ferdig side og innstillinger, og sendes direkte til utvikleren – ikke i den offentlige GitHub-saken.

## 2.3.4

- **Sidefeltet til høyre ble kuttet** med større skrift eller skalering i Windows (125–150 %), og det hjalp ikke å
  gjøre vinduet større. Nå blir sidefeltet så bredt som innholdet trenger, lange forklaringer brytes over flere
  linjer, og nedtrekkslistene krever ikke plass til den lengste teksten. Feltet kan også dras bredere.

## 2.3.3

- **Skarpere visning:** siden i midten viste tynne notelinjer hakkete og prikkete, fordi bildet ble krympet til
  vinduet ved å hoppe over piksler. Nå regnes gjennomsnittet – linjene ser ut som på papiret. (Bare visningen;
  bildene og PDF-ene var ikke berørt.)
- **Svart-hvitt i PDF-en:** litt utjevning før bildet gjøres om til svart/hvitt, så ujevne kanter fra trykket og
  papiret blir glattere. Strekene blir ikke tykkere.

## 2.3.2

- **Sangbøker med mange korte sanger per side** (lommebøker for korps o.l.) deles nå i én side per sang. Før
  ble de fleste slike sider ikke delt: overskriften «12. Tittel» var for liten, og når de fleste mellomrommene på
  siden var sangskifter, så de ut som vanlige mellomrom.
- **Sangnummeret beholdes** i navnet og bokmerket («12. Deilig er jorden»), og to sanger med samme tittel men
  ulikt nummer blir to bokmerker.
- **Del i ettertid:** *K* deler siden du står på, og *Flere valg → Del alle sider i sanger på nytt* går gjennom
  hele lista – for sider som allerede er skannet. Ctrl+Z gir hele siden tilbake.
- 600 dpi-skann deles like godt som 300 dpi.
- Rettelse til 2.3.1: bilder fra en overvåket mappe brukte allerede oppløsningen i fila.

## 2.3.1

- Bilder fra en overvåket mappe eller *Importer* bruker oppløsningen som står i bildefila (f.eks. 600 dpi fra
  Brother iPrint&Scan), ikke dpi-valget i appen. Før ble siden feil størrelse i PDF-en og beskjæringen dårligere
  når de to ikke stemte.

## 2.3.0

Første versjon på GitHub, med installasjonsfil.

- **Installasjonsfil for Windows** – ingen Python å installere. Installeres for din bruker, uten administrator.
- **Oppdatering i appen:** NoteScanner ser etter ny versjon ved oppstart (kan slås av under *Flere valg*), viser hva
  som er nytt og oppdaterer seg med ett klikk. Økta tas vare på.
- **Rapporter feil** under *Flere valg* åpner en ferdig utfylt sak på GitHub med versjon og logg (uten
  personlige mappenavn), eller lagrer en zip du kan sende.
- **Velg skanner** når flere er koblet til. Tydeligere feilmeldinger fra skanneren (opptatt, lokk åpent, frakoblet).
- **Koble skannerknappen** til NoteScanner fra *Flere valg*.
- Tittel-lesing: titler som «By the Rivers of Babylon», «Mr. Sandman», «Largo», «Air», «76 Trombones» og
  «Mass in B minor» leses riktig, og «Tekst og musikk:», «Melodi:» o.l. fjernes fra komponistnavnet.
- Sikrere økt: en ødelagt økt-fil slettes aldri (den flyttes til side), sidene beholder riktig «hele skann»
  etter omstart, og «Nei» til å hente fram økta flytter den til side i 14 dager i stedet for å slette den.
- Lagring: tydelig melding når PDF-en er åpen i PDF-leseren, ingen halvferdige filer, ugyldige filnavn
  (CON, for lange navn) rettes, og store dokumenter bruker mye mindre minne.
- Mange rettelser i dokumentlista: slett, flytt, lim sammen og skann på nytt holder dokumentene og titlene
  dine på plass; et lagret dokument står fortsatt som lagret når en ny side blir eget dokument.
- Loggene ligger nå i `%LOCALAPPDATA%\NoteScanner\logg`.

## 2.2.1

- To korte sanger ble delt feil midt på siden – oppdelingen krever nå at feltet mellom sangene ikke har
  notelinjer.

## 2.2.0

- Brother DCP-L2627DW: riktig oppløsning (600 dpi) og overvåket mappe for Scan-knappen.
- Ny `start.bat` som finner Python også når den ikke ligger på PATH.

## 2.1.9

- «Skann siden på nytt» (Shift+Mellomrom) bytter ut en side som ikke lot seg beskjære.

## 2.1.8

- Angre beskjæring og beskjær på nytt, flere titler leses riktig.

## 2.1.7

- Lagrede stykker flyttes til «Lagret nylig» i 14 dager. Stykker med flere ark kan foldes sammen.

## 2.1.6

- Raskere skanning, «som beskåret» som standard PDF-format, tilbakestill beskjæring, beskjær når museknappen slippes.

## 2.1.5

- Beskjæringen tar ikke lenger med noter fra neste sang, og tittelen leses bedre.
