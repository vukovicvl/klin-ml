# Klin ML 0.4 · Analiza prekida

[Interaktivni primer](reports/resilience.html) prikazuje 99 unapred izračunatih scenarija za [sintetičku mrežu](examples/resilience). Mreža ima tri centrale, šest spojnica, jedan ODF i dva korisnička priključka. Svi korisnički identifikatori su izmišljeni. Za stvarne mreže koristi anonimizovane identifikatore.

## Prva simulacija

Iz direktorijuma `klin-ml` pokreni sledeće komande. Pregled koristi već obučene modele.

```sh
make ops-demo
xdg-open reports/resilience.html
```

Izaberi **Rov TR01**, zatim **Rov i rezervno vlakno**. Promena se vidi na usluzi TRUNK-B. U drugom scenariju samo TRUNK-A dobija predlog. Izaberi red pojedinačne usluge za brojeve vlakana i dužine. Interaktivna šema je namenjena priloženoj mreži. Za druge mreže koristi CLI sa CSV ili GeoJSON podacima.

| Simulirani prekid | Pogođene usluge | Predložena rezerva |
| --- | --- | --- |
| Kabl T1 | TRUNK-A i TRUNK-B | Obe preko B1, svaka na svom vlaknu |
| Rov TR01 | TRUNK-A, TRUNK-B, PON-1 i PON-2 | Dve transportne usluge |
| Vlakno 1 na F2 | PON-1 | Nema nezavisne putanje |
| Rov TR01 i B1b/11 | Četiri usluge | TRUNK-A na B1a/4 i B1b/9 |
| Rov TR01 i kabl B1 | Svih pet usluga | Samo SOUTH, preko E2 |

Za jedan kabl, fizički objekat ili više istovremenih prekida navedi oznake razdvojene razmakom. `outage` izdvaja jedinstvene korisničke oznake i pogođene usluge. `backup` računa samostalnu rezervu za jednu uslugu. `restore` raspoređuje predloge za sve pogođene usluge zajedno. Poslednja komanda samo simulira oporavak. Nijedna komanda ne menja opremu, evidenciju niti status usluge.

```sh
python3 tools/ops.py examples/resilience outage cable:T1
python3 tools/ops.py examples/resilience outage section:D1
python3 tools/ops.py examples/resilience outage duct:DU01
python3 tools/ops.py examples/resilience outage microduct:MD01
python3 tools/ops.py examples/resilience outage chamber:CH02
python3 tools/ops.py examples/resilience outage site:J1
python3 tools/ops.py examples/resilience restore trench:TR01 fiber:B1b:11 --json
python3 tools/ops.py examples/resilience backup TRUNK-A --geojson build/rezerva.geojson
python3 tools/ops.py examples/resilience capacity B1b
```

Opcija `--json` vraća strukturiran rezultat. Za `outage`, `backup` i `restore` možeš navesti `--geojson` sa izlaznom putanjom. [Sloj uticaja](reports/outage.geojson) prikazuje sve korake pogođenih usluga, a [sloj rezervi](reports/restore.geojson) prikazuje predložene korake. Podaci sadrže oznake usluga, deonica i vlakana. Izaberi novu putanju jer se postojeći izlazni fajl zamenjuje.

## Kako se bira rezerva

[Klin](gis/traversal.kln) prvo proverava da li svaki ugovoreni par krajeva ima tačno jednu upisanu putanju. Na grananju proverava baš traženi izlaz. Zato prekid zajedničkog dovoda F1 pogađa oba korisnika, dok prekid F2/1 pogađa samo U1.

[Adapter](tools/planning.py) prevodi evidenciju fizičkih objekata u skupove rizika. [Algoritam u Klinu](gis/resilience.kln) obilazi postojeće spojeve do istog odredišta, odbacuje nedozvoljene putanje i bira najkraću dozvoljenu po zbiru dužina. Pri izjednačenju uzima prvu pronađenu putanju. Kriterijumi su sledeći.

1. Dozvoljena su zajednička dva krajnja čvora. Zajednička deonica, oznaka kabla, međučvor, rov, cev, mikrocev ili okno diskvalifikuju rezervu. Ako je neki krajnji čvor u prekidu, rezerva preko njega takođe otpada.
2. Nepotpuna evidencija primarnog pravca zaustavlja izbor. Nepotpun kandidat se odbacuje. Prilikom simulacije prekida građevinskog objekta usluge sa nepotpunim podacima i bez dokazanog prekida navode se pod `unknown`.
3. Svako vlakno mora biti eksplicitno slobodno kroz sve deonice, sa poštovanjem svakog prespoja i promene rednog broja. U rezervu ne ulazi putanja kroz razdelnik. Nove fizičke veze se ne izmišljaju.
4. Zajednički plan obrađuje usluge po redosledu u `services.csv`. Privremeno obeleži izabrana vlakna kao rezervisana do završetka tog proračuna. Predlozi za dve usluge mogu deliti rezervni kabl ili rov, što ostaje zajednički rizik. Ovaj postupak ne garantuje globalno najveći broj spasivih usluga.

Za TRUNK-A postoje 900 upisanih putanja između CA i CB. Grupa E1 deli rov TR01, E2 deli okno CH02, a E3 ima nepoznato okno. Na E4 je nastavak rezervisan ili blokiran. Na B1 ostaju dve dozvoljene kombinacije. Prva ide sa vlakna 2 na vlakno 11 i duga je 9.600 m. Druga ide sa vlakna 4 na vlakno 9. Brojači razloga odbijanja se preklapaju. Dužina primarne veze je 6.900 m.

Ovo je provera nad evidencijom. Fizička nezavisnost zavisi od tačnog unosa zajedničkih objekata. Nema proračuna optičkog budžeta, provere opreme, dvosmernog para vlakana, automatskog prespajanja ili očitavanja stanja sa mreže.

## Ulazne tabele

Koristi osnovni [GIS format](GIS.md) za čvorove, deonice i spojeve. Uz `sites.csv`, `sections.csv` i `links.csv` ili uz GeoJSON mreže i `links.csv` dodaj sledeće tabele u isti direktorijum. Dinamički proračun učitava datoteke pri svakom pozivu.

| Tabela | Kolone i pravila |
| --- | --- |
| [services.csv](examples/resilience/services.csv) | `id,customer,source,section,fiber,destination,last_section,last_fiber`. Svaki red označava jednu aktivnu uslugu, njenog korisnika i oba terminalna kraja. Oznaka usluge mora biti jedinstvena. Prvi red ima najviši prioritet. |
| [assets.csv](examples/resilience/assets.csv) | `section,trench,duct,microduct,chamber`. Za deonicu sa više objekata dodaj više redova. Koristi jedinstvene oznake unutar svake vrste objekta. Ista cev mora imati isti nadređeni rov, a ista mikrocev istu cev. Ako se nadređeni objekat menja, podeli evidenciju na odgovarajuće segmente. |
| [capacity.csv](examples/resilience/capacity.csv) | `section,first,last,state`. Oba kraja su uključena u raspon. Statusi su `free`, `reserved`, `used` i `blocked`. Opsezi se ne smeju preklapati. Vlakna na aktivnoj putanji automatski dobijaju status `used`. Konflikt aktivne usluge sa drugim eksplicitnim statusom prekida proračun. |
| [observations.csv](examples/resilience/observations.csv) | `site,left,fiber,right,observed,status,partition`. Nezavisno proveren izlaz zapisuje se kao oznaka druge deonice i broj vlakna. Za utvrđen nepovezan kraj koristi `-,-`. Polja `status` i `partition` opisana su u nastavku. |

Znak `-` u tabeli fizičkih objekata znači potvrđeno odsustvo objekta. Znak `?`, prazno polje ili izostanak reda za deonicu označava nepotpunu evidenciju. Ako nema tabele kapaciteta ili pojedinačnog raspona, nepoznata vlakna nisu raspoloživa za rezervu. Izostanak objekta koji je pogrešno evidentiran kao nepostojeći ne može se automatski prepoznati. Za simulaciju koristi `services.csv`, a za proveru nalaza i učenje potrebna je samo osnovna mreža sa `observations.csv`.

## Kontrolisano učenje

```sh
python3 tools/ops.py examples/resilience field --json
make ops-evaluate
python3 tools/ops.py examples/resilience review J2
```

Komanda `field` poredi potvrđene nalaze sa GIS zapisima bez upotrebe modela. U primeru postoje 23 potvrđena i jedan nepotvrđen red. Otkrivena su četiri neslaganja na J1 i J2. Dve zamenjene veze predstavljaju jedan par. Radi se o sintetičkoj simulaciji potvrde na terenu.

1. Obeleži nalaze sa `pending` dok se ne provere. Po proveri možeš koristiti `confirmed`. Status je izjava u ulaznoj tabeli. Aplikacija ne potvrđuje identitet stručnjaka.
2. Dodeli ceo čvor ili spajalište jednom skupu, `train` ili `test`. Isti čvor u oba skupa i dvostruko prijavljeni krajevi se odbijaju. Pojedinačne terenske nalaze na razdelnicima ova verzija ne podržava.
3. Za obuku pokreni `python3 tools/ops.py PUTANJA learn`. Komanda `make ops-train` koristi isključivo priloženi primer. **Obe komande zamenjuju lokalni fajl kandidata `models/splices-v4.bin`.** Doterivanje uvek počinje od `models/splices-v3.bin`. Ne menja težine 0.3 ni ulazne tabele.
4. Za zasebnu mrežu pokreni `python3 tools/ops.py PUTANJA evaluate`. Komanda `make ops-evaluate` koristi izdvojene nalaze primera i dodatno poredi oba modela na sintetičkom skupu 0.3. Upit `tools/ops.py … review J2` koristi kandidata, dok `tools/gis.py … review J2` zadržava model 0.3.

[Obuka u Klinu](gis/feedback.kln) koristi potvrđene obične spojeve sa najmanje tri upotrebljiva suseda, posmatrane sa leve strane tabele spojeva. Oznaka 1 znači neslaganje sa upisanim izlazom, a 0 znači slaganje. Potrebna su oba tipa primera. U svakom od 32 Adam koraka koriste se četiri uzorkovana potvrđena primera i četiri sintetička primera, uz stopu učenja 0,0003. Na primerima za obuku i test mogu postojati isti lokalni obrasci.

| Provera pri pragu 0,90 | Tačno označene veze | Lažna upozorenja | Propuštene izmene |
| --- | ---: | ---: | ---: |
| 0.3 na J2, 12 potvrda | 2 | 2 | 0 |
| 0.4 na J2, 12 potvrda | 2 | 0 | 0 |
| 0.3 na 7.776 sintetičkih veza | 36 | 6 | 0 |
| 0.4 na 7.776 sintetičkih veza | 36 | 3 | 0 |

Obuka 0.4 koristi 11 potvrda sa J1. Na većem skupu preciznost upozorenja porasla je sa 85,7% na 92,3%. Rezultat je specifičan za sintetičke obrasce. Nema automatskog usvajanja kandidata niti automatskog ispravljanja GIS zapisa.

## Provera i ograničenja

`make ops-test` obuhvata višestruke prekide, nedostajuće podatke, dvostruke rezervacije, izolaciju kandidata i obuku u privremenom direktorijumu. Izmena test oznake ili nepotvrđenog nalaza nije izmenila proizvedene težine. `make test` prošao je sa oba kompajlera Klina.

`make ops-benchmark` meri dva odvojena sintetička pravca sa po 1.000 deonica i 576 vlakana. Na srednjoj deonici rezerve slobodno je samo vlakno 576. Provera tačnosti zahteva da ceo rezervni put ide tim vlaknom. U jednom lokalnom pokretanju na Intel Core i7-6820HQ, Linux x86-64, obrada prekida za 12 usluga trajala je 0,277 s uz vršni RSS 65.276 KiB. Pretraga za jednu rezervu trajala je 0,573 s uz 74.360 KiB. Vreme uključuje pokretanje procesa, prijem pripremljenog ulaza i izgradnju grafa. Nisu uključeni priprema CSV podataka, memorija Pythona i kompletan zajednički plan. CLI trenutno ponovo gradi indeks za svaku pretragu rezerve. Važe i [ograničenja jezgra](GIS.md) uz najviše 200.000 usluga ili nalaza po pozivu.
