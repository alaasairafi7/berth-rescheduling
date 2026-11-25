# Data source and licence

**Source.** Port de Barcelona, "Escales arribades" (arrival port calls), 2025, listed in the Spanish open data catalogue at https://datos.gob.es/ca/catalogo/ea0001302-escalas-llegadas1, with the files on the port's portal at https://opendata.portdebarcelona.cat/en/dataset/escales-arribades. Downloaded as `escales_arribades_2025 3.csv` (10,309 records).

**Licence.** The data are published under the Creative Commons Attribution-ShareAlike 4.0 International licence (CC BY-SA 4.0), https://creativecommons.org/licenses/by-sa/4.0/. The team checked the licence on the portal on 25 November 2026.

**Changes made by the authors.** Records with missing fields, an ETD not after the ETA, invalid quay modules or duplicates were removed (8,675 port calls remain). From these, the golden set keeps 50 cases (448 rows) with only the call ID, berth, quay modules, ETA and ETD. The saved runs contain these rows as the systems received them.

**Licence of derived data.** The raw file, the golden set (`*/golden_set/`), the saved runs (`*/results/runs/`) and the report tables built from them are shared under the same licence, CC BY-SA 4.0. Attribution: "Port de Barcelona open data, port calls 2025, CC BY-SA 4.0; cleaned and subset by Al Sairafi, Alhazmi and Qadi."

**Code.** The licence above covers the data only, not the code in this repository.
