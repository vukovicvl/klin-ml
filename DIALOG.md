# Klin ML 0.6 · Razgovor i učenje iz potvrđenih pitanja

## Prvi razgovor

Komande pokreni iz direktorijuma `klin-ml`. Potrebni su Linux x86-64, Klin u `../klin`, GNU Make, cc, libm i Python 3.10+ sa standardnim modulom SQLite. Već obučeni [model 0.6](models/language-v6.bin) radi lokalno.

```sh
make dialog-demo
make ask-v6
```

U istom razgovoru unesi sledeće redove.

```text
Prati vlakno 501 iz CA preko T1a
А влакно 49?
Koliko ima slobodnih vlakana na B1b?
A na E4b?
Koje putanje povezuju centrale CA i CB?
A koliko je slobodnih?
What is the optical budget for PON-1?
What about PON-2?
/reset
/exit
```

Na [probnoj mreži](examples/resilience) vlakno 501 ostaje na broju 501 posle spojnice J1. Vlakno 49 izlazi na T1b kao 145. B1b ima dva slobodna vlakna, a na E4b ih nema. Između CA i CB ima 900 evidentiranih putanja i 290 slobodnih celom dužinom.

[Interfejs](tools/dialog.py) pamti formulaciju i objekte poslednjeg uspešnog upita samo u tekućoj sesiji. „A vlakno 49?” zamenjuje broj, a zadržava čvor i deonicu. „A na E4b?” menja objekat. „A koliko je slobodnih?” zadržava par krajnjih čvorova i pokreće drugi proračun. Kratki nastavci koriste unapred definisane obrasce. Samostalno pitanje sa oznakama objekata pokreće novi upit. Posle neuspešnog pitanja ili komande `/reset` ponovo unesi ceo upit.

Za tekstualne nastavke koristi `make ask-v6` ili ulaz iz više redova. Svako zasebno pokretanje programa otvara novu sesiju. Uz `--json` svaki uspešan red ima zaseban JSON odgovor, a greške se šalju na stderr. Polje `continued` pokazuje da li je korišćen kontekst. Opcija `--lang` prima `latn`, `cyrl`, `en` ili `auto`.

```sh
python3 tools/dialog.py --source examples/resilience --json 'Koji kablovi ulaze u spojnicu J1?'
printf '%s\n' 'Prati vlakno 501 iz CA preko T1a' 'A vlakno 49?' | python3 tools/dialog.py --json
```

Podržanih sedam operacija i podaci za optički budžet opisani su u [uputstvu 0.5](LANGUAGE.md). Rezultate daju GIS algoritmi, a tekst odgovora šabloni. Nema rezervisanja vlakana ili promene izvornih GIS podataka. Model je mali klasifikator namere. Za sada ne generiše slobodan tekst.

## Potvrda operatera

Prvo proveri dobijeni proračun i oznake objekata. Ako je namera pogrešna ili je model odbio jasno pitanje, `/ispravi` ponavlja upit sa izabranom namerom. Provere objekata i dozvoljene vrste operacija ostaju aktivne. Ručno izabran odgovor ima `manual=true` i `score=null`. Za ispravku pogrešnog objekta unesi celo pitanje sa tačnom oznakom. Ispravka namere ne menja inventar ili pravila proračuna.

| Oznaka | Koristi se za |
| --- | --- |
| `outage` | Korisnike i usluge pogođene prekidom |
| `capacity` | Kapacitet i zauzeće vlakana |
| `backup` | Predlog rezervne trase |
| `trace` | Praćenje pojedinačnog vlakna |
| `corridors` | Trase i zajedničke čvorove |
| `closure` | Kablove, deonice i spojeve u spojnici |
| `budget` | Optičke gubitke, prijem i preostalu marginu |
| `other` | Nepodržan zahtev, bez GIS proračuna |

**Primer lokalne obuke.** Priloženi model 0.6 odbija prvi upit u primeru. Pokreni `make ask-v6`, unesi prva tri reda i proveri rezultat. Rezervna putanja za TRUNK-A u primeru prolazi kroz J6 i ima 9.600 m. Ako želiš da se ova oznaka koristi za sledeću obuku, nastavi sa `/potvrdi`.

```text
Gde ima rezerve za TRUNK-A?
/ispravi backup
/pregled
/potvrdi
/exit
```

Zatim pokreni odvojenu obuku i proveru.

```sh
make dialog-learn
make dialog-evaluate
make ask-v6-candidate
```

Ponovi pitanje „Gde ima rezerve za TRUNK-A?”. Komanda `make ask-v6` i dalje koristi osnovni model 0.6. Skripta za dodatnu obuku polazi od njega i koristi sve dosadašnje potvrde. Zamenjuje samo `models/language-v6-candidate.bin`. Poređenje uključuje kandidata kada taj fajl postoji. Nema automatskog prelaska na kandidata.

### Šta se čuva

- `/pregled` prikazuje tačnu formulaciju i oznaku za obuku. U ovom primeru to su `gde ima rezerve za` i `backup`. Možeš potvrditi i tačan automatski odgovor, bez ručne ispravke. Za negativan primer koristi `/ispravi other`, proveri formulaciju i potvrdi.
- Tek `/potvrdi` upisuje red u lokalnu bazu `local/intent-reviews.sqlite3`. Uklanjaju se brojevi i prepoznate oznake iz mreže. Ne čuvaju se GIS rezultati ni ceo razgovor. Neprepoznata imena i druge reči mogu ostati u tekstu, pa pre potvrde pregledaj red. Lokalna baza nema prijavu korisnika i namenjena je radu jednog operatera od poverenja.
- Potvrđuje se namera pitanja. Vrednosti kao što su dužine, zauzeće i gubici i dalje dolaze iz evidencije. `/reset` briše kontekst u memoriji, a postojeće potvrde ostaju u bazi.
- Duplikati se ne broje dvaput. Protivrečne oznake i formulacije već izdvojene za proveru se odbijaju. Baza i probni model su izuzeti iz Git praćenja. U obuku staje do 896 različitih potvrda.

## Obuka i provera

[Osnovnih 240 pitanja](examples/language/train.tsv) dopunjeno je sa 2.960 sintetičkih varijanti iz [obrazaca](examples/language/patterns.txt). Svaka od osam klasa ima 400 primera. Skup sadrži 960 pitanja na srpskoj latinici, 960 na ćirilici, 960 na engleskom i 320 mešovitih. Broj pitanja uključuje kombinacije istih obrazaca, pa ne predstavlja 3.200 nezavisnih izjava sa terena.

[Generator](tools/dialog_data.py) koristi ujednačeni tekst bez oznaka iz primera i izbacuje duplikate. Novi test služi samo za proveru preklapanja i merenje kvaliteta. [Trener u Klinu](train_dialog.kln) učitava težine i svih 768 tokena iz modela 0.5. Na svakom od 1.200 koraka bira tri pitanja iz prvobitnog skupa i pet novih primera. Kandidat uzima tri prvobitna, tri nova i dva potvrđena primera po koraku. Kandidat se obučava 160 koraka. Kada ima više od 160 potvrda, broj koraka jednak je broju potvrda. Potvrđeni primeri se obrađuju kružno, svaki najmanje dvaput.

| Komanda | Rezultat |
| --- | --- |
| `make dialog-data` | Izvozi tačan skup za obuku u `build/dialog-train.tsv`. |
| `make dialog-train` | Ponovo obučava osnovni model i zamenjuje samo `models/language-v6.bin`. |
| `make dialog-evaluate` | Poredi 0.5, 0.6 i eventualnog kandidata. Prikazuje i propuštena pitanja. |
| `make dialog-test` | Proverava kontekst, obuku, klasifikaciju, potvrde i odvojenost modela u privremenom direktorijumu. |
| `make dialog-benchmark` | Meri vreme i memoriju nativnih procesa uz GNU `/usr/bin/time`. |
| `make ask-v5` | Pokreće izvorni interfejs 0.5 sa zasebnim pitanjima. |
| `make test` | Proverava svih dvanaest faza. |

### Rezultati na novim formulacijama

[Novi test](examples/language/dialog-test.tsv) sadrži 64 sintetička pitanja, po osam za svaku klasu. Svaka jezička grupa ima 16 pitanja. [Poređenje](tools/evaluate_dialog.py) prvo meri samo klasifikator, a zatim za svako pitanje otvara zasebnu sesiju i proverava pokrenutu operaciju. Provere razgovora u više koraka i konkretnih vrednosti su u [zasebnim testovima](tests/dialog_test.py).

| Mera | 0.5 | 0.6 |
| --- | ---: | ---: |
| Tačna namera na novom testu | 46/64 | 52/64 |
| Srpska latinica | 11/16 | 13/16 |
| Srpska ćirilica | 11/16 | 15/16 |
| Engleski | 10/16 | 10/16 |
| Mešovito | 14/16 | 14/16 |
| Ispravna operacija na podržanim pitanjima | 42/56 | 45/56 |
| Odbijena podržana pitanja | 14 | 11 |
| Odbijeni nepodržani zahtevi | 7/8 | 8/8 |
| Pokrenuta pogrešna operacija | 1 | 0 |

Na ranijem testu od 32 pitanja rezultat klasifikatora je porastao sa 25 na 30 tačnih namera. Na novom testu engleska i mešovita pitanja ostala su na istom rezultatu. Sintetički test pokriva mali broj formulacija. Za proveru u radu potrebna su pitanja drugih operatera i podaci sa odvojenih mreža.

U izolovanoj probi sa jednom potvrdom probni model je prepoznao ispravljenu formulaciju za TRUNK-A. Ostao je na 52 od 64 tačne namere na novom testu. Jedan naučeni primer ne dokazuje poboljšanje na novim pitanjima.

Na lokalnom Intel Core i7-6820HQ obuka 0.6 trajala je 9,45 s uz vršnih 6.836 KiB rezidentne memorije. Model zauzima 72.795 bajtova. Medijana pet obrada po 256 pitanja bila je 139,41 ms po grupi, odnosno oko 1.836 klasifikacija u sekundi, uz vršnih 3.240 KiB. Svaka grupa sadrži četiri ponavljanja novog testa. Merenje obuhvata pokretanje programa, učitavanje modela, tokenizaciju pripremljenih reči i klasifikaciju. Priprema teksta u Pythonu i GIS proračuni izostavljeni su iz ovog merenja.
