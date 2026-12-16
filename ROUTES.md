# Klin ML 0.2 · Trase optičkih vlakana

[Brzi početak](README.md) sadrži primere i komande za sve verzije. Model 0.2 koristi zasebne težine `models/routes-v2.bin` i može da radi bez modela 0.1.

## Značenje ulaza

Ulaz sadrži broj vlakna od 1 do 8, pa dve do osam uzastopnih spojnica. Svaku predstavljamo sa osam znakova redom od prvog do osmog ulaza. Dozvoljeni su razmaci, tabulatori i prelomi reda između zapisa. Program čita jedan upit do kraja ulaza, najviše 4.096 bajtova.

```sh
make routes-demo
printf '1 31845672 53278146 87654321 28174635\n' | ./build/trace
```

| Spojnica | Zapis | Ulaz | Izlaz |
| --- | --- | ---: | ---: |
| S1 | `31845672` | 1 | 3 |
| S2 | `53278146` | 3 | 2 |
| S3 | `87654321` | 2 | 7 |
| S4 | `28174635` | 7 | 3 |

Izlaz iz jedne spojnice ima isti broj kao ulaz sledeće. Svaki upotrebljeni izlaz u istoj spojnici mora biti jedinstven. Znak `-` može se ponavljati i znači da prema evidenciji nema nastavka. Zapis ne razlikuje planirano završavanje, slobodno vlakno i fizički kvar. Ne podržava razdelnike, grananje, obrnuti smer, slobodan tekst i GIS koordinate.

[Program trace](trace.kln) prvo izračunava predikciju na osnovu težina, pa je poredi sa nezavisnim prolaskom kroz veze iz ulaza. Kod završetka programa određuje kako treba tumačiti rezultat.

| Kod | Tumačenje |
| ---: | --- |
| 0 | `verified=yes` potvrđuje svaki korak prema unetim vezama. `connected` navodi izlaz na kraju trase, a `open` redni broj spojnice bez nastavka. |
| 1 | Ulaz je neispravan ili težine nisu dostupne u očekivanom formatu. |
| 2 | `verified=no` označava neslaganje. Program ispisuje obe putanje za pregled. |

## Kako model uči putanju

[Transformer](transformer/model.kln) zadržava dva bloka, dve glave po bloku, širinu 16 i 4.880 parametara. Isti skup težina koristimo na svakoj spojnici. Model za trase obučili smo od nasumičnih početnih težina.

1. [Učenje](routes/learning.kln) koristi osam tokena za mapu spojnice i deveti za trenutno vlakno. Poslednja pozicija daje devet mogućih ishoda, osam izlaza i kraj veze.
2. Pri obuci druge spojnice ulazno vlakno predstavljamo ponderisanim zbirom vektora osam živih izlaza. Ponderi su verovatnoće dobijene na prvoj spojnici. Za ishod bez nastavka doprinos je nula.
3. Funkcija gubitka sabira unakrsne entropije za sve korake do stvarnog kraja veze. Ako nema nastavka već na prvoj spojnici, druga ne utiče na gradijente. U ostalim slučajevima greška sa druge spojnice prolazi i kroz verovatnoće prve.
4. Pri korišćenju modela i merenju tačnosti biramo najverovatniji pojedinačni ishod. Taj izbor prelazi na sledeću spojnicu ili zaustavlja prolaz. Svaka greška ostaje u predikciji.

[Obuka](train_routes.kln) ima 700 koraka optimizatora Adam, po 8 ulaznih upita i dve spojnice u svakom primeru. Stopa učenja je 0,003 prvih 600 koraka i 0,001 preostalih 100. Početna stanja generatora su 20261215 za težine i 923815 za primere. Nova obuka počinje od početka. Model se upisuje tek nakon najmanje 95% potpuno tačnih putanja na validaciji. Fajl sadrži samo težine, oznaku formata i kontrolnu sumu. Automatska obuka iz korisničkih upita nije uključena.

## Odvajanje podataka i tačnost

[Generator](routes/topology.kln) formira slučajan raspored osam vlakana. Kada su dozvoljene prazne pozicije, svaku vezu nezavisno izostavlja sa verovatnoćom 1/8. Podelu određuje vidljivi zapis spojnice. Cikličnim pomeranjem svih brojeva izlaza za istu vrednost dobija se član iste grupe. Jedna grupa uvek pripada samo jednom skupu, bez obzira na položaj spojnice na trasi.

Od svih 40.320 potpunih rasporeda, 31.928 pripada prostoru za obuku, 4.192 prostoru za validaciju i 4.200 prostoru za testiranje. To su raspoloživi rasporedi. Obuka uzorkuje 5.600 upita, uključujući one sa praznim pozicijama.

[Ocenjivanje](routes/metrics.kln) na validaciji koristi 64 trase sa dve spojnice. Pre obuke tačno je bilo 5 od 512 putanja, a posle obuke 512 od 512. Na testu za svaku dužinu ocenjeno je 128 trasa sa po osam ulaznih vlakana. Za polovinu su sve spojnice povezane, u drugoj polovini dopušteni su prekidi. Upiti za različita vlakna iste trase dele podatke.

| Broj spojnica | Povezane do kraja | Bez nastavka | Potpuno tačne putanje |
| ---: | ---: | ---: | ---: |
| 2 | 903 / 903 | 121 / 121 | 1.024 / 1.024 |
| 4 | 828 / 828 | 196 / 196 | 1.024 / 1.024 |
| 8 | 678 / 678 | 346 / 346 | 1.024 / 1.024 |

Traži se podudaranje svakog međukoraka i dužine putanje. Duže trase ispituju ponavljanje naučenog koraka na novim rasporedima. Za potpuno poznatu topologiju direktan prolazak kroz tabele već daje tačan odgovor. Eksperiment meri koliko dobro Transformer oponaša to pravilo. Iz uspeha na ovim podacima ne može se zaključiti koliko bi model bio pouzdan na nepoznatoj ili nepotpunoj mreži.

## Brzina i memorija

Tri uzastopna pokretanja `make routes-benchmark` izvedena su 14. decembra 2026. na procesoru Intel Core i7-6820HQ, Linux x86-64, jedna nit, Klin sa opcijom `-release`. Svako pokretanje koristi isti početni model, redosled uzorkovanja i test skup. Ponavljanja pokazuju varijacije u brzini izvršavanja.

| Pokretanje | Cela obuka (s) | Najveći RSS obuke (KiB) | 2 spojnice (upita/s) | 4 spojnice (upita/s) | 8 spojnica (upita/s) | Najveći RSS testa (KiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 14,06 | 2.708 | 1.040 | 538 | 313 | 2.532 |
| 2 | 13,60 | 2.664 | 965 | 551 | 297 | 2.636 |
| 3 | 13,26 | 2.708 | 1.012 | 563 | 311 | 2.652 |
| Medijana | 13,60 | 2.708 | 1.012 | 551 | 311 | 2.636 |

GNU time meri najveći rezidentni skup stranica procesa (RSS) i ukupno trajanje obuke zajedno sa inicijalizacijom, obe validacije i čuvanjem. Medijana trajanja same petlje obuke je 12,62 s, odnosno oko 444 upita za obuku u sekundi. Brzina testa obuhvata generisanje podataka, predikciju, referentni prolazak i poređenje u već pokrenutom procesu. Putanja koja završi ranije zahteva manje prolazaka kroz model.

## Ponovljiva provera

```sh
make test
make routes-evaluate
make routes-benchmark
sha256sum models/routes-v2.bin
```

Obučeni fajl ima 19.541 bajt. Njegov SHA-256 je `e6c0fc2e6cb945e9c8e71b79ff5b715505171bb603464ea0151c36359636e0c3`.

Numerička provera svih 4.880 parametara na jednoj trasi sa dve spojnice dala je najveće apsolutno odstupanje gradijenta od 0,000251 uz korak 0,002. Testovi proveravaju svih 40.320 potpunih rasporeda, odvajanje primera, prekide, neispravne upite i težine. Za prolaz svaka ispitana dužina zahteva najmanje 95% potpuno tačnih putanja, ukupno i zasebno za povezane putanje i one bez nastavka.

U dodatnoj proveri sa nuliranim težinama model je izabrao `1 → 1 → 1` na primeru čija je stvarna putanja `1 → 3 → 2`. Program je prikazao obe putanje, ispisao `verified=no` i vratio kod 2.

Obe verzije prošle su `make test` sa početnim kompajlerom i kompajlerom pisanim u Klinu. Ako već postoji `release-stage2`, provera sa njim se pokreće komandom `make BUILD=build/native KLINC=../klin/tests/tmp/bootstrap/release-stage2 test`.
