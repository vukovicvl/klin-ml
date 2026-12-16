# A route length check on the UK National Dark Fibre Facility

The physical star and the reference triangle come from D. J. Ives et al., [Distributed abstraction and verification of an installed optical fibre network, Fig. 1b and 1c](https://www.nature.com/articles/s41598-021-89976-w.pdf#page=2), Scientific Reports (2021), [DOI 10.1038/s41598-021-89976-w](https://doi.org/10.1038/s41598-021-89976-w). The paper is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

I replaced the facility names with local IDs and converted the rounded distances from kilometres to metres. The paper identifies the original sites, so these IDs provide no confidentiality guarantee. This example contains no geographic coordinates, operator GIS export or customer records.

| Physical section | Length | Reference pair | Published virtual length |
| --- | ---: | --- | ---: |
| N1 – H1 | 282 km | N1 – N2 | 411 km |
| N2 – H1 | 129 km | N2 – N3 | 148 km |
| N3 – H1 | 19 km | N3 – N1 | 301 km |

The two slots on each section and the three patch mappings at H1 are synthetic. They let the passive network engine represent each pair connected through the central switch. Their numbers have no meaning for real strands, splices, wavelengths or spare capacity. The experiment used a directed virtual ring. The additional reverse traversal checks consistency in Klin's bidirectional representation.

Run these commands from `klin-ml`.

```sh
make ndff-test
python3 tools/assistant.py --source examples/ndff 'Which routes connect N1 and N2?'
```

The model selects the corridor operation. Klin computes the distance from `nodes.csv`, `sections.csv` and `links.csv`. Only the [test harness](../../tools/reference.py) reads `routes.csv` to compare the result against the published triangle. An incorrect reference fails the test. The three comparisons exercise one topology with a single English question pattern.

To check a separate network locally, prepare [compatible GIS files](../../GIS.md) and an independent `routes.csv` with one row per distinct site pair and headers `source,destination,length_m`. Use unambiguous IDs such as N1 and N2. For topology without location data, replace `sites.csv` with `nodes.csv` containing `id,kind` and supply a positive integer `length_m` on every section. Map export requires coordinates. Run `python3 tools/reference.py /path/to/network` after building with `make context`. A check passes when at least one corridor has the stated length in metres and the same sequence of sections works in reverse.
