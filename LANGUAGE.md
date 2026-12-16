# Klin ML 0.5 · Srpski i engleski za optički GIS

## Prva proba

Potrebni su Linux x86-64, Klin sa standardnom bibliotekom u `../klin`, GNU Make, cc, libm i Python 3.10+ sa standardnom bibliotekom. Sve radi lokalno. Komande se pokreću iz direktorijuma `klin-ml`.

```sh
make lang-demo
make ask-v5
```

U razgovoru upiši jedno pitanje po redu. Svaki upit je zaseban i treba da sadrži sve potrebne oznake. Završi sa `/exit` ili Ctrl+D. Model je već obučen.

| Pitanje | Rezultat na probnoj mreži |
| --- | --- |
| Koliko korisnika gubi servis prekidom kabla T1? | Dva korisnika, Org-A i Org-B, na uslugama TRUNK-A i TRUNK-B. |
| Колико је слободних влакана на B1b? | Slobodna su vlakna 9 i 11. Vlakno 10 je rezervisano. |
| Pronađi slobodna vlakna između CA i CB | Postoji 290 putanja slobodnih celom dužinom. |
| Find an alternative fiber route between CA and CB | Zaseban predlog za svaku od tri evidentirane usluge. |
| Prati vlakno 501 iz CA preko T1a | Putanja ide kroz J1 do CB na T1b, vlakno 501, ukupno 6.900 m. |
| Koje putanje povezuju centrale CA i CB? | Šest različitih trasa sa ukupno 900 putanja, uključujući zauzete. |
| Koji kablovi ulaze u spojnicu J1? | Tri kabla F, G i T1 na četiri deonice F1, F2, T1a i T1b. |
| Покажи све спојеве у чвору Ј6 | Opseg B1a od 1 do 12 spojen je obrnutim redosledom sa B1b od 12 do 1. |
| Izračunaj optical budget za ovu GPON trasu PON-1 | Procenjeni gubitak 7,40 dB, prijem −4,40 dBm i margina 17,60 dB. |

Za pojedinačan upit možeš izabrati izvor mreže, jezik odgovora ili JSON. Podrazumevana mreža je [resilience](examples/resilience). Opcija `--lang` prima `auto`, `latn`, `cyrl` ili `en`. Automatski izbor jezika koristi pismo i reči iz pitanja. U mešovitom tekstu jezik možeš odabrati ručno.

```sh
python3 tools/ask.py 'What is the optical budget for PON-1?' --lang cyrl
python3 tools/ask.py 'Koji kablovi ulaze u spojnicu J1?' --source examples/resilience --json
python3 tools/ask.py 'Prati vlakno 501 iz CA preko T1a' --source examples/transport
```

JSON sadrži prepoznatu nameru, ocenu modela, prepoznate objekte, tekst i izvorni rezultat GIS upita. Kod greške u pojedinačnom upitu program ispisuje poruku na stderr i vraća status 2. U razgovoru čeka sledeće pitanje.

## Kako nastaje odgovor

1. [Adapter](tools/queries.py) pronalazi oznake iz učitane mreže. Istu oznaku mogu imati različite vrste objekata. Za D1 navedi „deonica D1” ili „kabl D1”. Uvek koristi izvorne oznake iz GIS-a kada su u pitanju slična slova.
2. [Priprema teksta](tools/language.py) za klasifikaciju ujednačava Unicode zapis, prevodi srpsku ćirilicu u latinicu, uklanja razliku velikih i malih slova i svodi oblike sa dijakriticima na zajednički zapis. Brojevi i oznake se obrađuju odvojeno. Pitanje može imati do 512 bajtova, a klasifikator prima do 11 preostalih reči i 256 bajtova.
3. [Klin BPE](language/bpe.kln) deli svaku reč na tokene. [Klasifikator](language/classifier.kln) računa srednju vrednost njihovih vektora za svaku reč. Transformer sa dva bloka, po dve glave pažnje i širinom 16 obrađuje reči i završni token. Osam izlaza odgovara sedam vrsta upita i klasi `other`.
4. [Interfejs](tools/ask.py) proverava da li je izabrana operacija podržana, da li ocena softmax dostiže 0,70 i da li se ključne reči i objekti uklapaju u upit. Ocena nije garancija tačnosti. Interfejs može odbiti i ispravno pitanje.
5. Rezultati dolaze iz proračuna nad učitanim podacima. Tekst odgovora koristi šablone. Ovo je klasifikator namere sa GIS upitima. Slobodno generisanje odgovora, pamćenje razgovora i samostalna obuka iz korisničkih pitanja nisu deo ove verzije.

## Mreža i proračuni

Praćenje, pregled spojnice i grupisanje trasa koriste format [ML 0.3](GIS.md). Za prekide, zauzeće, rezerve i proračun budžeta koristi se evidencija usluga [ML 0.4](OPERATIONS.md) sa tabelom `services.csv`. Nepoznato stanje vlakna ne računa se kao slobodno. Podaci o korisnicima obuhvataju samo evidentirane usluge.

Predlozi rezervnih trasa za par centrala obrađuju svaku uslugu zasebno. TRUNK-A i TRUNK-B tako mogu dobiti isto vlakno. Za zajedničko planiranje posledica prekida koristi `python3 tools/ops.py examples/resilience restore cable:T1`. Nijedan od ovih upita ne upisuje rezervaciju u mrežu.

Za optički budžet treba da postoji tačno jedan odgovarajući red za uslugu u [optics.csv](examples/resilience/optics.csv). Svi brojevi u primeru su sintetički. Za sopstvenu mrežu unesi odgovarajuće vrednosti za opremu i trasu.

- `tx_dbm` i `rx_min_dbm` su snaga predajnika i prag prijema u dBm.
- Gubitak vlakna je dužina putanje u kilometrima pomnožena sa `fiber_db_km`. Za svaki stvarno pređeni spoj dodaje se `splice_db`, `patch_db` ili `split_db`. Prolaz `express` ima nulti dodatni gubitak u ovom primeru.
- Ukupni gubitak uključuje i `other_db`. Prijem je snaga predajnika umanjena za ukupni gubitak. Preostala margina je prijem umanjen za prag prijema i `reserve_db`.
- Za PON-1 proračun koristi 6,85 km, jednu granu razdelnika i jedan priključak. Gubitak iznosi 6,85 × 0,35 + 3,60 + 0,40 + 1,00 = 7,3975 dB. Parametri su zajednički za jednu uslugu. Različite karakteristike pojedinačnih spojeva ili talasnih dužina zahtevaju precizniji model. JSON polje `estimated` označava da li je neka dužina procenjena.

## Tokenizer i obuka

Za samostalnu proveru tokenizacije unesi proizvoljan UTF-8 tekst do 4.096 bajtova. Tokenizer čuva izvorno pismo, velika slova, razmake i brojeve. Normalizacija se koristi u odvojenom koraku klasifikacije.

```sh
make lang
ids=$(python3 tools/language.py encode 'Влакно 501 · T1a')
printf '%s\n' "$ids"
python3 tools/language.py decode "$ids"
python3 tools/language.py predict 'Koji kablovi ulaze u spojnicu J1?'
```

BPE polazi od 256 vrednosti bajtova. Uči 512 spajanja parova iz originalnog i normalizovanog teksta obuke. Svako spajanje dobija novi broj, pa rečnik ima 768 tokena. ASCII cifre i razmaci ostaju zasebni. Za retke znakove uvek postoji zapis nizom bajtova.

Skup [train.tsv](examples/language/train.tsv) sadrži po 30 pitanja za svaku od osam klasa. Red čine naziv namere, grupa jezika i pitanje, razdvojeni tabulatorima. Od 240 primera, 72 su na srpskoj latinici, 72 na ćirilici, 72 na engleskom i 24 su mešovita. Odnos 60% srpski, 30% engleski i 10% mešoviti odnosi se na broj pitanja.

[Obuka u Klinu](train_language.kln) koristi 900 Adam koraka sa po osam pitanja. Tokom obuke se u delu pitanja sa četiri ili više reči nasumično izostavlja jedna reč. Stopa učenja je 0,003 za prvih 700 koraka i 0,001 za preostale. Datoteka `models/language-v5.bin` zauzima 72.795 bajtova. Sadrži zaglavlje, pravila BPE, 17.168 mesta za težine u formatu f32 i kontrolnu sumu. Nasleđeni Transformer koristi samo deo ulaza i izlaza u ovom zadatku.

| Komanda | Namena |
| --- | --- |
| `make lang` | Gradi programe za jezički model i GIS. |
| `make lang-evaluate` | Prikazuje rezultate i pojedinačne greške na razvojnom i test skupu. |
| `make lang-test` | Proverava BPE, gradijente, odbijanje oštećenog modela i stvarne rezultate upita nad primerom. Ponavlja obuku u privremenom direktorijumu i poredi datoteke. |
| `make lang-benchmark` | Meri vreme i vršnu rezidentnu memoriju pomoću GNU `/usr/bin/time`. Privremeno obučava svoj primerak. |
| `make lang-train` | Uči od početka i zamenjuje samo `models/language-v5.bin`. |
| `make test` | Proverava svih dvanaest faza. |

## Rezultati i granice

[Dev skup](examples/language/dev.tsv) korišćen je za poređenje dve obuke, sa 49 i 56 tačnih namera na 64 pitanja. [Završni test](examples/language/test.tsv) dodat je posle izbora modela. Provera odbija ponovljene normalizovane rečenice u tri skupa. Pitanja su sintetička, iz istog domena i sličnog stila. Test nema dovoljno primera za zaključak o kvalitetu na stvarnim upitima sa terena.

| Skup | Latinica | Ćirilica | Engleski | Mešovito | Ukupno tačnih namera |
| --- | ---: | ---: | ---: | ---: | ---: |
| Razvoj | 14/16 | 15/16 | 12/16 | 15/16 | 56/64 (87,5%) |
| Test | 6/8 | 6/8 | 6/8 | 7/8 | 25/32 (78,1%) |

Ova tabela meri samo klasifikator nad tekstom iz skupa. U drugom merenju interfejs najpre prepoznaje i izdvaja objekte iz konkretne mreže, uključujući slovne oznake poput SOUTH. Zatim proverava operaciju i njene argumente. Broj uspešnih upita označava da se završila odgovarajuća vrsta proračuna. Brojčani rezultati se zasebno proveravaju u [regresionim testovima](tests/lang.py).

| Skup | Odgovarajući proračun | Odbijena podržana pitanja | Pogrešna vrsta proračuna | Odbijeni nepodržani zahtevi |
| --- | ---: | ---: | ---: | ---: |
| Razvoj | 50/56 | 6 | 0 | 8/8 |
| Test | 25/28 | 3 | 0 | 4/4 |

Sam klasifikator je prepoznao samo jedan od četiri nepodržana zahteva na završnom testu. Ostale je zaustavila provera upita. Dva odbijena podržana pitanja tražila su rezervnu trasu, a jedno spisak deonica u spojnici. Ovo su prioriteti za prikupljanje novih formulacija. Za narednu procenu treba izdvojiti nova pitanja operatera i cele mreže koje nisu korišćene tokom razvoja.

Na procesoru Intel Core i7-6820HQ lokalna obuka trajala je 6,10 s uz vršnih 8.888 KiB rezidentne memorije. Medijana pet obrada po 256 pitanja bila je 142 ms po grupi, oko 1.803 pitanja u sekundi uz najviše 3.236 KiB. Svaka grupa ponavlja 32 test pitanja osam puta. Merenje uključuje pokretanje procesa, učitavanje modela, tokenizaciju normalizovanih reči i klasifikaciju. Izostavlja pripremu teksta u Pythonu, GIS proračun i prikaz odgovora. Rezultati zavise od opterećenja računara.
