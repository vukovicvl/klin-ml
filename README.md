# Klin ML 1.2 · Global fiber recovery

**Technical preview** · [Built with Klin Lang](https://github.com/vukovicvl/klin-lang) · [Model card](MODEL_CARD.md) · [Contribute](CONTRIBUTING.md)

[Recovery guide and measurements](RECOVERY.md) · [Interactive comparison](reports/allocation.html) · [GIS layer](reports/allocation.geojson) · [Example network](examples/allocation)

A single trench failure can leave several services competing for one free fiber. Klin compares a shortest-first plan with a joint assignment across all affected services. The local Transformer recognizes requests in English and Serbian. Native Klin code traces the splices and selects paths. The simulation leaves the inventory unchanged.

[Klin Lang](https://github.com/vukovicvl/klin-lang) powers model training and inference, GIS traversal and the assignment solver. Python handles the command line, GIS imports and reports. The trained weights are included.

## Join the project

We welcome fiber planners, GIS engineers and language contributors. Start with **one synthetic question**, a difficult splice case or a regression test. [Train a candidate locally](CONTRIBUTING.md#train-a-candidate-without-editing-code) with `make community-train`. Open a pull request with the examples and results. Keep personal checkpoints and private network records local.

## Build and run

On Linux x86-64, install Git, GNU Make, a C11 compiler with libc and libm, and Python 3.10+ with SQLite. Benchmarks also use GNU time. Start in an empty parent directory. Clone the compiler into the sibling folder named `klin`.

```sh
git clone https://github.com/vukovicvl/klin-lang.git klin
git clone https://github.com/vukovicvl/klin-ml.git
cd klin-ml
git -C ../klin checkout --detach "$(cat klin-compiler.rev)"
sha256sum -c models/SHA256SUMS
```

Make builds the compiler if needed. If you already have the matching compiler and standard library elsewhere, use `make KLIN_ROOT=/path/to/klin recovery-demo`. From the `klin-ml` directory run the demo or start an interactive session.

```sh
make recovery-demo
make ask SOURCE=examples/allocation
```

Try these requests. The example has three services on two transport cables with 864 and 576 fibers.

```text
Optimize recovery for trench TR01.
/optimize TR01 --separate-trenches --require-margin
/optimize TR01 + fiber:X1a:7
/exit
```

On this synthetic network, the first service can use four paths and the second can use just one. The greedy plan proposes two backups. The global plan finds three, including the reverse splice from X1b#138 to X1a#7. Open the comparison HTML locally to see how the assignments and optical margins change when separate trenches are required.

**Srpski.** Pokreni `make ask SOURCE=examples/allocation`, pa unesi `Optimizuj oporavak za TR01`. Komanda `/optimizuj TR01 --separate-trenches` zahteva odvojene rovove za rezervne trase. Dodaj `--require-margin` da isključiš trase bez poznate optičke margine.

## Klin ML 1.1 · Optical network planning

[Planning guide and measurements](PLANS.md) · [Interactive four-center report](reports/trunk-plans.html) · [GIS layer](reports/compare-t1-tr01.geojson) · [Test questions](examples/language/plan-test.tsv)

Compare outages, combine simultaneous failures and ask why a particular fiber was selected. Klin computes routes on the local inventory. The [new synthetic example](examples/trunk-plans) has four central offices and two main cables with 864 and 576 fibers. Five backup proposals can all depend on one trench. Open the HTML report locally to inspect the exact primary and backup fibers for each service.

```sh
make plans-demo
make ask
```

Try these requests on the default example.

```text
Compare outages on cable T1 and trench TR01.
What happens if T1 and B1 fail together?
Compare recovery for T1 with and without separate trenches.
Why was section E1a rejected as a backup for TRUNK-A?
/run How many free fibers are on B1b? | What is the optical budget for TRUNK-A?
/exit
```

**Srpski.** Za mrežu sa četiri centrale pokreni `make ask SOURCE=examples/trunk-plans`. Uporedi prekide komandom `/uporedi K1 vs TR20 vs K1+R1`. Zatim probaj `/politika TR20` i `/zasto AD-1 R3a 48`. Simulacija ne menja mrežu i ne rezerviše vlakna.

## Klin ML 1.0 · Fiber network assistant

[Workflow guide and evaluation](WORKFLOWS.md) · [Example GIS layer](reports/workflow-t1.geojson) · [Test questions](examples/language/workflow-test.tsv)

Ask about a cable failure, plan backup paths and check the splices along those paths in one request. The Klin Transformer selects the operation, the GIS engine computes connectivity and the graph neural network flags suspicious records. All calculations run locally and leave the inventory unchanged.

```sh
make workflow-demo
make ask
```

Try these questions on the synthetic inventory. The first two requests illustrate how the result changes when backups must use separate trenches.

```text
If cable T1 breaks, which services are affected and which independent backup paths are available?
Can we reroute all affected services without sharing a trench if cable T1 fails?
Check J1 for suspicious splices.
/restore TR01
/exit
```

**Srpski.** Probaj „Ako pukne kabl T1, koji korisnici ostaju bez veze i koje su rezervne trase?” ili komandu `/oporavak T1`. Za proveru spojeva koristi `/spojevi J1`.

## Klin ML 0.9 · Splice review

[Splice review guide and measurements](GRAPH.md) · [Four-center example](examples/trunks) · [English and Serbian questions](CONTEXT.md)

The 0.9 graph neural network reviews fiber splices, flags unusual records and proposes peers for individual ends. The 0.8 Transformer still handles language. Both models run locally. The graph model reads the recorded topology and leaves it unchanged.

```sh
make graph-demo
make ask SOURCE=examples/trunks
```

Try these lines in the session. J20 has six sections on four cables. The example contains an intentional swap and a missing connection.

```text
Which cables enter closure J20?
/splices J20
/splices J20 K1b 500
Trace fiber 500 from CA through K1a
```

The model proposes K2c#77. The trace still stops at J20 because the record is missing. Run `make graph-evaluate` for the synthetic comparison, `make graph-test` for the 0.9 tests and `make graph-benchmark` for CPU and memory measurements.

**Srpski.** U razgovoru koristi `/spojevi J20` za pregled spojnice ili `/spojevi J20 K1b 500` za predlog konkretnog spoja. Predloge proveri prema terenskoj evidenciji.

## Klin ML 0.8 · Longer questions

**[English guide and evaluation](CONTEXT.md)** · [Sample network](examples/resilience) · [Test questions](examples/language/context-test.tsv)

Ask about fiber capacity, outage impact, backup routes, individual strands, corridors, splice closures and optical budgets. The model runs locally. English is the primary language, with Serbian Latin and Cyrillic support.

Use the default synthetic network to explore capacity and service impact.

```sh
make context-demo
make ask
```

Enter one question per line. Use `/help` for commands and `/exit` to finish.

```text
I need to know how many fibers are still free on section B1b according to our current records.
What about E4b?
Trace fiber 501 from CA through T1a
And fibre 49?
/graph J1
```

For a single query with structured output, run the following from the same directory.

```sh
python3 tools/assistant.py --json 'Which cables enter closure J1?'
make context-evaluate
make ndff-test
make context-test
```

The 0.8 Transformer accepts up to 23 normalized words. It classified **77 of 80** short questions and **35 of 40** longer questions correctly. Both sets are synthetic. A [separate topology test](examples/ndff) checks three published route lengths on the UK National Dark Fibre Facility. Use `make ask-v7` for the [0.7 assistant](ENGLISH.md).

**Srpski.** Pokreni `make ask` i upiši pitanje latinicom ili ćirilicom. Za stalni odgovor na srpskom koristi `python3 tools/assistant.py --lang latn` ili `--lang cyrl`. Komande `/pregled`, `/ispravi` i `/potvrdi` su i dalje dostupne.

## Klin ML 0.6 · Razgovor o optičkoj mreži i potvrde operatera

**[Uputstvo za razgovor, obuku i merenja](DIALOG.md)** · [Novi test](examples/language/dialog-test.tsv) · [Primer mreže](examples/resilience)

Pokreni iz direktorijuma `klin-ml`. Model 0.6 je obučen i radi lokalno.

```sh
make dialog-demo
make ask-v6
```

Unosi pitanja jedno po jedno. Probaj da promeniš samo broj vlakna ili deonicu.

```text
Prati vlakno 501 iz CA preko T1a
А влакно 49?
Koliko ima slobodnih vlakana na B1b?
A na E4b?
/reset
/exit
```

Klin pamti poslednji uspešan upit u tekućoj sesiji. Komanda `/pregled` pokazuje šta bi ušlo u obuku. Posle provere, `/potvrdi` čuva formulaciju i oznaku namere u lokalnoj bazi. Komanda `make dialog-learn` obučava zaseban model iz potvrda. Za njegovo pokretanje koristi `make ask-v6-candidate`.

Skup za obuku ima 3.200 sintetičkih pitanja. Na 64 nove formulacije Transformer 0.6 je pogodio 52 namere, a 0.5 je pogodio 46. Pokreni `make dialog-evaluate` za poređenje i `make dialog-test` za proveru razgovora i ponovljive obuke.

## Klin ML 0.5 · Pitanja o optičkoj mreži

**[Uputstvo, test i merenja](LANGUAGE.md)** · [Primeri pitanja](examples/language/test.tsv) · [Podaci probne mreže](examples/resilience)

Mali Transformer u Klinu prepoznaje sedam vrsta pitanja na srpskom i engleskom. Program povezuje oznake sa objektima u lokalnom GIS-u i računa odgovor iz evidencije. Podržava latinicu, ćirilicu i mešovite upite. Model je već obučen.

Iz direktorijuma `klin-ml` pokreni demonstraciju ili upiši svoje pitanje. Za izlaz iz razgovora koristi `/exit`.

```sh
make lang-demo
make ask-v5
```

Probaj „Koji kablovi ulaze u spojnicu J1?” ili „Колико је слободних влакана на B1b?”. Za pojedinačan upit i proveru modela možeš pokrenuti i sledeće komande.

```sh
python3 tools/ask.py 'Prati vlakno 501 iz CA preko T1a' --json
make lang-evaluate
make lang-test
```

Na 32 nova sintetička pitanja klasifikator je pogodio 25 namera. Program je pokrenuo odgovarajući proračun za 25 od 28 podržanih pitanja. Podaci i parametri optičkog budžeta su probni. Pitanja ne menjaju mrežu i ne pokreću novu obuku.

## Klin ML 0.4 · Simulacija prekida i rezervne putanje

**[Otvori interaktivni pregled 99 scenarija](reports/resilience.html)** · [Uputstvo i ograničenja](OPERATIONS.md) · [Primer tabele usluga](examples/resilience/services.csv)

Na probnoj mreži prekid kabla T1 pogađa dve usluge. Prekid rova TR01 pogađa četiri, jer kroz isti rov prolazi i kabl za dve grane razdelnika. Klin predlaže dve slobodne putanje preko J6. Za preostale dve usluge nema odgovarajuće rezerve u evidenciji.

Za HTML pregled je dovoljan pregledač. Za komande iz direktorijuma `klin-ml` potrebni su Linux x86-64, GNU Make, cc, standardna biblioteka Pythona 3.10+ i Klin u `../klin`.

```sh
make ops-demo
python3 tools/ops.py examples/resilience restore trench:TR01 fiber:B1b:11
python3 tools/ops.py examples/resilience backup TRUNK-A --json
make ops-evaluate
```

| Komanda | Rezultat |
| --- | --- |
| `make ops-demo` | Proverava prekid rova, rezervu, zauzeće vlakana i potvrđene nalaze. Upisuje dva GeoJSON sloja u `build/`. |
| `make ops-map` | Ponovo gradi interaktivnu šemu probne mreže. |
| `make ops-train` | Od modela 0.3 pravi kandidata 0.4 i zamenjuje samo `models/splices-v4.bin`. |
| `make ops-evaluate` | Poredi modele na izdvojenim potvrdama i starijem sintetičkom testu. |
| `make ops-benchmark` | Meri jezgro na 1.152.000 parova deonica–vlakno uz GNU `/usr/bin/time`. |
| `make ops-test` | Proverava simulaciju, kapacitete i izdvojenu obuku u režimima debug i release. |

Model 0.4 je kandidat za pregled spojeva. Predlozi ne menjaju mrežu. Raspoloživost i nezavisnost putanje odnose se samo na evidentirana vlakna i zajedničke fizičke objekte. Za stariju mrežu i alate vidi sledeće odeljke.

## 0.3 · Transportna optička mreža

Klin prati vlakna između centrala, kroz spojnice sa više kablova, razdelnike i ODF. Proračun koristi evidentirane spojeve. Zaseban Transformer izdvaja sumnjive parove vlakana za pregled. Ove komande i dalje koriste model 0.3.

**[Otvori lokalnu interaktivnu šemu](reports/transport.html)** · [Podaci i algoritmi](GIS.md) · [Primer za GIS](reports/branches.geojson)

## Pokretanje

Potrebni su Linux x86-64, GNU Make, cc, libc, libm i Klin sa standardnom bibliotekom. Podrazumevana putanja je `../klin`. Za drugu lokaciju možeš koristiti `make KLIN_ROOT=/putanja/do/klin gis-demo`. Ako izvršni fajl `klinc` nedostaje, Make ga gradi iz izvornog koda Klina.

Komande se pokreću iz direktorijuma `klin-ml`. Za GIS adapter i testove koristi se Python 3.10+ sa standardnom bibliotekom. Svi modeli su obučeni. Za prikaz gotove HTML šeme dovoljan je pregledač.

```sh
make gis-demo
python3 tools/gis.py examples/transport corridors CA CB
python3 tools/gis.py examples/transport trace CC T2a 49
make gis-review
```

Na probnoj mreži svih 672 putanje između CA i CB prolaze kroz spojnicu J1. Grupisanje po deonicama otkriva pet različitih trasa. Za prikaz grananja otvori `reports/transport.html` i izaberi **Razdelnik 1 ∶ 2**. Šema koristi lokalne rezultate Klina za sintetičku mrežu.

| Komanda | Rezultat |
| --- | --- |
| `make gis` | Gradi jezgro i dva programa za ML 0.3. |
| `make gis-demo` | Prikazuje pregled mreže, spojnicu J1, grupe putanja i primere. Upisuje `build/branches.geojson`. |
| `make gis-map` | Ponovo gradi šemu primera u `reports/transport.html`. |
| `make gis-review` | Prikazuje ML upozorenja na običnim spojevima u J1. |
| `make gis-train` | Obučava novi model i zamenjuje samo `models/splices-v3.bin`. |
| `make gis-evaluate` | Meri propuštene zamene i lažna upozorenja na sintetičkim primerima. |
| `make gis-test` | Proverava mrežu, formate, oba režima rada i obuku u privremenom direktorijumu. |
| `make gis-benchmark` | Meri rad jezgra u Klinu na dva dugačka lanca. Potreban je GNU `/usr/bin/time`. |
| `make test` | Proverava svih dvanaest verzija i čuva postojeće modele. |

## 0.2 · Trasa kroz dve do osam spojnica

```sh
make routes-demo
printf '1 31845672 53278146\n' | ./build/trace
```

Prvi broj je ulazno vlakno. Svaka naredna grupa od osam znakova opisuje jednu spojnicu. Pozicija znaka označava ulaz, a znak označava izlaz.

| Korak | Zapis | Čitanje | Rezultat |
| --- | --- | --- | --- |
| Prva spojnica | `31845672` | Na poziciji 1 je broj 3 | 1 → 3 |
| Druga spojnica | `53278146` | Na poziciji 3 je broj 2 | 3 → 2 |

```text
model=1 -> 3 -> 2
verified=yes status=connected output=2
```

Za vlakno bez nastavka unesi `-` na odgovarajuću poziciju. Sledeći upit završava se na drugoj spojnici.

```sh
printf '1 31845672 53-78146\n' | ./build/trace
```

```text
model=1 -> 3 -> -
verified=yes status=open splice=2
```

Program nezavisno prati i unete veze. Oznaka `verified=yes` potvrđuje samo slaganje sa unosom. Tačnost podataka na terenu mora se proveriti zasebno.

| Komanda | Šta radi |
| --- | --- |
| `make routes-demo` | Pokreće tri primera sa modelom iz `models/routes-v2.bin`. |
| `make routes-evaluate` | Ocenjuje celu putanju na 3.072 izdvojena upita. |
| `make routes-train` | Obučava od početka i zamenjuje samo težine 0.2 ako validacija dostigne 95%. |
| `make routes-test` | Proverava gradijente, topologiju, CLI i obuku 0.2 u privremenom direktorijumu. |
| `make routes-benchmark` | Meri trajanje obuke, broj putanja u sekundi i najveći RSS koristeći GNU `/usr/bin/time`. |
| `make test` | Proverava svih dvanaest verzija bez izmene sačuvanih modela. |

[Način obuke, ograničenja i merenja za 0.2](ROUTES.md)

## 0.1 · Pronalaženje porta jednog vlakna

Obučene težine su u `models/ports-v1.bin` i ostaju odvojene od težina modela za trase.

```sh
make demo
printf 'A 3 B 1 C 4 D 2 izlaz C\n' | ./build/predict
make evaluate
```

Prvi upit traži port vlakna B i očekuje `port=1`. Drugi traži port vlakna C i očekuje `port=4`. Vrednost `softmax` je verovatnoća koju model dodeljuje izabranom tokenu. Nije kalibrisana za terenske odluke.

Unesi četiri para redom A, B, C, D. Svakom vlaknu dodeli različit broj od 1 do 8. Na kraju dodaj reč `port` ili `izlaz` i slovo traženog vlakna. Program čita jedan upit sa standardnog ulaza do kraja toka. Ne unosi odgovor.

| Komanda | Šta radi |
| --- | --- |
| `make` | Kompajlira programe za obuku, predikciju i testiranje modela. |
| `make ports-test` | Proverava matematičke operacije u režimima debug i release, zatim obučava i testira model u izdvojenom direktorijumu. |
| `make train` | Pokreće novu obuku i po uspešnom čuvanju zamenjuje `models/ports-v1.bin`. |
| `make evaluate` | Učitava sačuvane težine i ocenjuje odgovore na test skupu. |
| `make benchmark` | Meri obuku i ocenjivanje privremene kopije modela. Zahteva GNU `/usr/bin/time`. |
| `make clean` | Uklanja `build/` i čuva model. |

### Kako učimo model 0.1

- [ml](ml/) sadrži operacije sa matricama, RMSNorm, tanh, stabilni softmax, unakrsnu entropiju, kauzalnu pažnju i Adam sa ograničenjem norme gradijenta.
- [transformer/model.kln](transformer/model.kln) definiše dva bloka sa po dve glave pažnje, širinu 16, unutrašnji sloj širine 32 i kontekst od 12 tokena. Model ima 4.880 parametara tipa `f32`. I reprezentacije tokena i pozicija se uče.
- [ports/data.kln](ports/data.kln) deli sintetičke podatke, gradi primere i proverava upit. Rečnik sadrži 8 brojeva, 4 oznake vlakana, 2 reči za pitanje i 2 granična tokena.
- [ports/task.kln](ports/task.kln) računa gubitak za sledeći token na svih 12 pozicija. Tačan odgovor ima težinu 1, preostalih 11 pozicija zajedno 0,25. Pri ocenjivanju model dobija samo 11 ulaznih tokena zaključno sa pitanjem. Odgovor bira među svih 16 tokena.
- [train.kln](train.kln) izvršava 600 Adam koraka sa po 8 primera uzorkovanih sa vraćanjem. Stopa učenja je 0,003 prvih 500 koraka i 0,001 preostalih 100. Početna stanja generatora su 20261214 za parametre i 91671 za primere.
- [ports/checkpoint.kln](ports/checkpoint.kln) čuva 19.520 bajtova težina u formatu little-endian sa zaglavljem verzije i kontrolnom sumom FNV-1a. Fajl je namenjen predikciji. Stanje optimizatora se ne čuva.

### Podela podataka

Postoji 70 skupova od po četiri različita porta. Svaki daje 24 rasporeda na vlakna. Svih 24 rasporeda jednog skupa pripadaju istoj podeli. Za svaki raspored postoje četiri pitanja i dva načina da se postave.

| Skup | Grupe portova | Rasporedi | Mogući upiti |
| --- | ---: | ---: | ---: |
| Obuka | 54 | 1.296 | 10.368 |
| Validacija | 8 | 192 | 1.536 |
| Test | 8 | 192 | 1.536 |

Obuka koristi 4.800 nasumično izabranih primera. Validacija i test prolaze kroz sve svoje upite. Za svaki port broj tačnih odgovora je jednak. Nasumično biranje jednog od osam brojeva u proseku daje 12,5% tačnosti, a izbor jednog od četiri navedena broja 25%. Direktno čitanje vrednosti uz zadato slovo rešava ovaj strogo definisani zadatak sa 100% tačnosti.

### Šta pokazuje ovaj eksperiment

[Rezultati i metod merenja](RESULTS.md) pokazuju da implementacija uči da pronađe traženu vrednost u novim kombinacijama. Redosled vlakana i format pitanja ostaju isti. Model još ne obrađuje slobodan tekst, GIS geometrije ili stvarne topologije mreže. Predikcije ne pokreću automatsku obuku.

Za vrednovanje na stvarnim podacima treba koristiti anonimizovanu GIS topologiju. Za rad sa stvarnim podacima treba odvojiti cele trase ili lokacije za test. Ispravke koje potvrdi stručnjak mogu da uđu u narednu verziju skupa za obuku. Svaku novu verziju modela treba uporediti sa prethodnom na istim izdvojenim primerima.

## License

See [licensing and attribution](LICENSING.md) for code, models, examples and documentation.
