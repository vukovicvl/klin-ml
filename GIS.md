# Klin ML 0.3 · Rad sa transportnom mrežom

## Od kabla do pojedinačnog vlakna

Kabl ima trajnu oznaku, a svaka deonica između dva mesta posebnu oznaku. Identitet kraja vlakna čine **deonica, kraj deonice i broj vlakna**. Na primer, u J1 je T1a/501 povezan sa T1b/501. Obe deonice pripadaju kablu T1. U istoj spojnici T1a/1 ide na T2b/97 i menja kabl. Broj 1 ima posebno značenje na svakoj deonici.

Za prolaz kabla kroz spojnicu podeli liniju na dve deonice sa istim `cable`. Upisom `express` navedi koje grupe neprekinuto prolaze. Tako možeš pratiti prolaz pojedinih vlakana i istovremeno izdvojiti druga vlakna iz istog kabla. Smer crtanja linije na karti proizvoljan je ako odgovara poljima `start` i `end`. Dozvoljeno je povezati dva kraja označena sa `end`. Poklapanje koordinata ili ukrštanje linija samo po sebi ne stvara spoj.

### Proba na lokalnoj mreži

```sh
make gis
python3 tools/gis.py examples/transport audit
python3 tools/gis.py examples/transport closure J1
python3 tools/gis.py examples/transport corridors CA CB
python3 tools/gis.py examples/transport between CA CC --json
python3 tools/gis.py examples/transport trace CA T1a 501
python3 tools/gis.py examples/transport trace U1 F2 1
python3 tools/gis.py examples/transport review J1
python3 tools/gis.py examples/transport/network.geojson trace CC T2a 49 --geojson build/trasa.geojson
```

| Upit | Kako čitati rezultat |
| --- | --- |
| `audit` | Broj čvorova, centrala, deonica, parova deonica–vlakno i povezanih krajeva. `unjoined_at_closures` broji krajeve bez upisanog nastavka u spojnicama. Rezervna vlakna mogu biti namerno nepovezana. |
| `closure J1` | Pregled svake deonice, broja povezanih krajeva i opsega spojeva. Zauzetost kraja ovde znači postojanje veze u evidenciji. |
| `trace CA T1a 501` | Polazak iz CA deonicom T1a na vlaknu 501. Prati se svaki nastavak do kraja, uključujući sve grane razdelnika u smeru deljenja. |
| `between CA CB` | Sve evidentirane putanje između nezauzetih krajeva u dva terminalna čvora. To su krajevi bez lokalnog nastavka na drugu deonicu. Može se tražiti i putanja do korisnika. |
| `corridors CA CB` | Grupisanje putanja po nizu deonica. `shared_sites` su zajednički međučvorovi, a `shared_sections` deonice prisutne na svim putanjama. |
| `review J1` | Kandidati za pregled spojeva po obrascu susednih vlakana. Rezultat ne menja podatke ni putanje. |

Status `terminal` označava završetak u centrali, ODF-u ili kod korisnika. Status `open` označava kraj u spojnici bez evidentiranog nastavka. Takav zapis ne dokazuje fizički kvar. Status `cycle` označava petlju. U izlazu provere `cycle_edges` broji otkrivene povratne grane u usmerenom grafu. Ista fizička petlja može biti vidljiva u oba smera. Kod završetka 1 označava neispravan upit ili podatke, a 2 petlju otkrivenu pri proveri ili praćenju.

### Zašto je važna spojnica J1

Na [primeru sa tri centrale](examples/transport) u J1 se susreću T1a, T1b, T2a, T2b, P1 i X1. Između CA i CB postoje sledeće grupe.

| Niz deonica | Broj putanja | Dužina jedne putanje |
| --- | ---: | ---: |
| T1a → T1b → T1c | 432 | 10.000 m |
| T1a → X1 | 48 | 10.300 m |
| T1a → T2b → T2c | 48 | 10.500 m |
| P1 → X1 | 96 | 10.500 m |
| P1 → T2b → T2c | 48 | 10.700 m |

Svih pet nizova prolazi kroz J1. U evidenciji nema zajedničke deonice za svih 672 putanje. Za procenu fizičke nezavisnosti rezervnih pravaca treba uneti i zajedničke cevi, rovove, okna i druge rizike. Ova verzija poznaje samo prijavljene deonice i čvorove. Broj upisanih veza ne govori koliko je aktivnih usluga ili slobodnog kapaciteta.

Vlakno 49 iz CC preko T2a, T1b i D1 stiže do razdelnika SP1 u J3. Jedna grana preko ODF-B ide do U1 i ima 12.200 m. Druga ide do U2 i ima 12.400 m. Obrnuto praćenje iz U1 vodi u CC bez prelaska na korisnika U2.

## Uvoz i izvoz

U novom direktorijumu pripremi tri CSV datoteke u UTF-8 formatu sa zarezom kao razdvajačem. Prvi red je zaglavlje. Redosled kolona je proizvoljan. Identifikatori mogu sadržati slova, cifre, donju crtu, tačku i crticu i imaju do 96 znakova.

- [sites.csv](examples/transport/sites.csv) ima kolone `id,kind,lon,lat`. Tip je `center`, `closure`, `odf` ili `user`. Koristi decimalne stepene, prvo geografsku dužinu, pa širinu.
- [sections.csv](examples/transport/sections.csv) ima kolone `id,cable,start,end,fibers,length_m`. Oba kraja moraju postojati i biti različita. Broj vlakana je pozitivan ceo broj. Ista mreža može sadržati deonice sa 12, 24, 48, 96, 144, 288, 576 ili drugim kapacitetom.
- [links.csv](examples/transport/links.csv) ima kolone `site,kind,left,first,last,right,to_first,to_last,splitter`. Polja `left` i `right` su oznake deonica koje se sastaju u čvoru `site`. Vlakna se broje od 1. Oba kraja opsega ulaze u vezu. Prvi opseg raste, a drugi može opadati. Broj vlakana u oba opsega mora biti isti.

```csv
site,kind,left,first,last,right,to_first,to_last,splitter
J1,express,T1a,145,576,T1b,145,576,
J1,splice,T1a,49,96,X1,96,49,
J3,split,D1,1,1,F1,1,1,SP1
J3,split,D1,1,1,F1,2,2,SP1
ODF-B,patch,F1,1,1,F2,1,1,
```

| Tip veze | Pravilo |
| --- | --- |
| `splice` | Običan spoj. Može promeniti kabl, broj vlakna ili redosled opsega. |
| `express` | Prolaz kroz isti kabl uz isti kapacitet i iste brojeve vlakana. |
| `patch` | Prespoj između krajeva dve deonice, na primer na ODF-u. |
| `split` | Jedan ulaz i najmanje dva različita izlaza. Svaki red navodi jedan izlaz. Oznaka razdelnika jedinstvena je u mreži i ponavlja se za njegove grane. |

Višestruko zauzeće kraja izvan eksplicitnog razdelnika, nepoznate deonice, pogrešna spojnica i vlakna izvan kapaciteta prekidaju uvoz. U dijagnostici `links #N` znači N-ti zapis podataka bez zaglavlja.

Umesto prvih dveju tabela možeš proslediti [network.geojson](examples/transport/network.geojson). To je `FeatureCollection` sa geometrijama `Point` i `LineString`, u WGS84, sa istim atributima kao odgovarajuće tabele osim koordinata. Prvi i poslednji vrh linije moraju odgovarati čvorovima u deklarisanom smeru. Adapter proverava odstupanje zaokruženo na metre uz toleranciju 2 m. Tabela `links.csv` u istom direktorijumu ostaje izvor spojeva.

Za dužinu se koristi `length_m` u celim metrima. Prazno polje u CSV ili izostavljena vrednost u GeoJSON-u daje procenu po geometriji na sferi. CSV bez međutačaka daje dužinu direktno između čvorova. Takve procene imaju `estimated=true`. Nema automatskog dodatka za rezervu kabla ili vertikalnu razliku.

Komanda `audit --geojson build/mreza.geojson` izvozi čvorove i deonice. Za ponovni uvoz potrebna je ista tabela spojeva pored izvoza. Opcija `--geojson` uz `trace` ili `between` daje sloj linija po koraku sa atributima putanje, smera, vlakna i dužine. [Gotov primer](reports/branches.geojson) prikazuje dve grane. Pregled u [HTML šemi](reports/transport.html) namenjen je samo isporučenom primeru i koristi unapred izračunate putanje. Za sopstvene mreže koristi izvoz u GIS.

## Gde se nalaze algoritmi

- [Mreža u Klinu](gis/network.kln) čuva zasebne indekse za oba kraja svakog vlakna. Opsezi spojeva se pri učitavanju razvijaju u direktne veze. Za razdelnike se čuvaju liste izlaza. Broj kablova na spojnici ne zavisi od broja ulaza u model.
- [Obilazak](gis/traversal.kln) koristi eksplicitni stek i pamti usmereni kraj vlakna, tako da ponovni dolazak u istu spojnicu drugim vlaknom ne označi pogrešno kao petlju. Provera cele mreže obilazi i komponente bez centrale. Posle izgradnje indeksa praćenje jedne putanje zavisi od broja posećenih vlakana i grana. Svako pokretanje CLI-ja iznova učitava mrežu.
- [Python adapter](tools/gis.py) čita podatke preko [geo.py](tools/geo.py), prevodi oznake u indekse, poziva izvršni program `transport` i grupiše dobijene putanje. Koristi samo standardnu biblioteku. Za proveru i obilazak mreže nisu potrebne težine modela.

Granice trenutnog jezgra su 200.000 čvorova, 200.000 deonica, dva miliona parova deonica–vlakno, dva miliona redova spojeva i 64 MiB normalizovanog ulaza. Jedan upit ima ograničenje od 16 miliona poseta i milion ispisanih koraka. Kod velikih rezultata suzi upit na konkretno vlakno. Ove granice štite resurse, ne predstavljaju potvrđeno merenje svih mogućih mreža.

### Merenje velikog kabla

`make gis-benchmark` pokreće Klin u režimu release na sintetičkom lancu sa prolazom svih vlakana. Prikazano je po jedno lokalno merenje na Intel Core i7-6820HQ. Vreme uključuje pokretanje, prenos već pripremljenog ulaza, izgradnju grafa i obradu. GNU time meri najveći RSS samog procesa u Klinu. Parsiranje GIS datoteka, memorija Python procesa i ML nisu uključeni.

| Deonice × vlakna | Parovi deonica–vlakno | Provera svih veza | Praćenje jednog vlakna | Najveći RSS od dva poziva |
| --- | ---: | ---: | ---: | ---: |
| 128 × 576 | 73.728 | 0,034 s | 0,018 s | 5.784 KiB |
| 2.000 × 576 | 1.152.000 | 0,531 s | 0,251 s | 60.812 KiB |

Ovo merenje nije procena vremena za mrežu sa velikim brojem grananja. Grananje povećava broj rezultata i količinu podataka za prikaz.

## ML pregled sumnjivih spojeva

[Model za pregled](gis/patterns.kln) koristi isti dvoslojni Transformer sa 4.880 parametara i sopstvene težine u `models/splices-v3.bin`. Za svaki običan spoj izabrane spojnice posmatra do tri susedna vlakna sa svake strane na deonici `left`. Uči odnose između izlaznih deonica i redosleda vlakana. Direktan i obrnut raspored su dozvoljeni. Ako postoje manje od tri upotrebljiva suseda, slučaj se preskače. Rezultat može zavisiti od izbora leve strane u tabeli.

[Obuka](train_splices.kln) koristi 400 koraka optimizatora Adam, po osam sintetičkih primera, sa početnim stanjima 20261216 i 41383. [Generator](gis/synthetic.kln) koristi kapacitete 24, 48 i 96 sa grupama 6, 12 i 24. Ubrizgava zamenu dva susedna izlaza i češće uzorkuje izmenjene primere tokom obuke. Za proveru su izabrani kapaciteti 288 i 576 sa grupama 8, 16 i 32. Brojevi kablova i vlakana nisu ulazni identifikatori modela. Lokalni obrasci mogu se ponoviti u oba skupa.

Pri pragu 0,90 na 18 sintetičkih rasporeda i 7.776 pregledanih veza dobijeni su sledeći rezultati.

| Metrika | Rezultat |
| --- | ---: |
| Otkrivene izmenjene veze | 36 / 36 |
| Lažna upozorenja | 6 |
| Ispravno neoznačene veze | 7.734 |
| Preciznost upozorenja | 85,7% |

Dve izmenjene veze čine jedan događaj zamene. Na zasebnom primeru J1 od 528 pregledanih spojeva označeni su namerno zamenjeni T2a/145 i T2a/146, kao i dva ispravna spoja T2a/193 i P1/49. Granice grupa su vidljiv izvor lažnih upozorenja. Rezultat `score` je izlaz softmax funkcije bez kalibracije na podacima iz prakse. Čovek proverava zapis. Alat nikada ne prepisuje spojeve niti koristi predlog za obračun trase.

`make test` je prošao sa početnim kompajlerom i sa kompajlerom pisanim u Klinu. [Regresione provere](tests/transport.py) obuhvataju obrnute opsege, višestruko zauzeće vlakna, pogrešan čvor, povratak kroz razdelnik, petlju bez centrale, ponovni dolazak u spojnicu drugim vlaknom, velike kablove, učitavanje geometrije i obuku u izdvojenom direktorijumu.
