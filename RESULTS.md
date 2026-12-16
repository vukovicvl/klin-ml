# Klin ML 0.1 · Merenje prototipa sa 4.880 parametara

Merenja su izvedena 14. decembra 2026. na procesoru Intel Core i7-6820HQ pod Linuxom x86-64. Klin je kompajlirao programe sa opcijom `-release`. Svako pokretanje koristi jednu nit, iste početne parametre i isti redosled primera.

## Tačnost

| Faza | Tačni odgovori | Tačnost | Srednja unakrsna entropija za odgovor |
| --- | ---: | ---: | ---: |
| Validacija pre obuke | 220 / 1.536 | 14,32% | 2,744565 |
| Validacija posle obuke | 1.536 / 1.536 | 100% | 0,004086 |
| Test posle ponovnog učitavanja | 1.536 / 1.536 | 100% | 0,004116 |

Rezultati su jednaki u sva tri pokretanja. Ponavljanja mere varijaciju vremena izvršavanja za jedno početno stanje. Primeri testa imaju 192 različita rasporeda i po osam međusobno povezanih upita za svaki raspored. Ovaj rezultat važi za [sintetički zadatak](README.md#podela-podataka) sa unapred određenim formatom upita.

## Brzina i memorija

| Pokretanje | Petlja obuke (s) | Tokena/s | Cela obuka (s) | RSS obuke (KiB) | Upita/s na testu | RSS testa (KiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 8,228 | 7.001 | 10,17 | 2.696 | 1.807 | 2.796 |
| 2 | 8,176 | 7.045 | 10,05 | 2.728 | 1.697 | 2.792 |
| 3 | 7,894 | 7.296 | 9,78 | 2.688 | 1.740 | 2.704 |
| Medijana | 8,176 | 7.045 | 10,05 | 2.696 | 1.740 | 2.792 |

- Petlja obrađuje 600 × 8 × 12 = 57.600 ulaznih tokena. Obuhvata računanje izlaza i gradijenata, ažuriranje težina i ispis napretka. Cela obuka uključuje inicijalizaciju, dve validacije i čuvanje težina.
- Brzina ocenjivanja obuhvata formiranje 1.536 primera, predikciju iz 11 tokena i računanje metrike u već pokrenutom procesu. Učitavanje težina i vreme pokretanja programa nisu uključeni u broj upita u sekundi.
- Vremena petlji meri monotoni sat. GNU time meri ukupno trajanje procesa i najveći rezidentni skup stranica (RSS). Najveći zabeleženi RSS tokom obuke bio je 2.728 KiB, odnosno 2,66 MiB. Sam fajl sa težinama ima 19.540 bajtova.

## Provera

```sh
make ports-test
for trial in 1 2 3
do
    make benchmark
done
sha256sum models/ports-v1.bin
```

SHA-256 priloženog modela je `4a9400291e7fc177570237bb86cb6ce16d5c52bef83921d37f15003d5b89b3a9`.

Provera konačnim razlikama na jednom zapisu pokrila je svih 4.880 parametara. Korak je bio 0,001 i najveća apsolutna razlika 0,000481. Menjanje ili uklanjanje budućih tokena ostavilo je izlaze prethodnih pozicija nepromenjenim. Testovi uključuju proveru podele podataka, učitavanja oštećenih fajlova i odbijanja neispravnih upita. Za prolaz testa obuke potrebno je najmanje 95% tačnih odgovora.

Iste provere prošle su na početnom kompajleru i na kompajleru pisanom u Klinu. Kada je izgrađen `release-stage2`, druga provera se pokreće ovako.

```sh
make BUILD=build/native KLINC=../klin/tests/tmp/bootstrap/release-stage2 ports-test
```

Izdanje Klina `0.1.0-preview` je provereno i iz čiste kopije bez prethodno izgrađenog kompajlera. Ponovljena obuka na istom računaru dala je identičan fajl sa težinama.
