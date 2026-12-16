# Labelling guide addendum: owner rulings from the global gold set (2026-12-16)

**Status:** Rulings made by the owner while checking the 350-work global gold set (H39, BQ-G4) and the second
reader's disagreements (H99, BQ-G5). They make the boundary cases in
[LABELING_GUIDE_TAXONOMY_2026-11.md](LABELING_GUIDE_TAXONOMY_2026-11.md) section 3 concrete. They do not change
`guide_v3`; where this page is more specific, it applies. Each ruling names a work from
`curation/annotations/annotations_global_SC.csv` as its worked example.

**Why this page exists:** in the second-reader check ([BQ_G5_SECOND_READER.md](BQ_G5_SECOND_READER.md)) every
disagreement involved the `lifecycle_and_society` tier. The owner's own first, blind answers moved on the same
boundary. Writing the rulings down is meant to make that tier reproducible.

## 1. Is plastic a subject at all?

| Case | Answer | Example |
|---|---|---|
| Litter or trash as a subject (litter census, beach litter) | plastic-related: litter is mostly plastic | W2009163505 (litter census, lifecycle) |
| Waste collection, routing or municipal waste systems | plastic-related, lifecycle | W2973110493 (waste collection routes) |
| A list of waste streams, materials or themes that names plastics, in a waste or material context | plastic-related, lifecycle | W7165393426 (EPR explainer: plastic packaging among streams); W4283823592 (symposium listing plastics among materials) |
| A list of pollutants or threats that names microplastics (one of many stressors) | not plastic-related | W2901199346 (12 freshwater threats); W4406832917 (sea turtle threats) |
| EPR or waste policy about a non-plastic product | not plastic-related | W4403645729 (tobacco EPR) |
| E-waste management that covers EPR or plastics recycling | plastic-related, lifecycle | W2120361749 (computer waste, game theory) |
| Polymer science that only mentions recycling or upcycling as motivation | not plastic-related | W4286615442 (ionic compatibilisation) |
| Polymer or catalysis work framed around chemical recycling of plastics | plastic-related, lifecycle | W4400038731 (chemically recyclable polythioureas) |
| Composite materials engineering with plastic as an ingredient, no waste or recycling frame | not plastic-related | W2021684953 (wood-plastic composites) |
| Composites made from plastic waste or recycled plastic | plastic-related, lifecycle | W4205586805 (mortar with recycled plastics); W3096371149 (tyre rubber in asphalt) |
| A record with only keywords | not plastic-related | W7140274910 |
| No abstract and an uninformative title | adjudication hold; the owner decides with the OpenAlex topic | W276668908 (not related); W4413659352 (left as a hold) |

## 2. Core or lifecycle?

Keep `core` when plastic pollution itself is the framed problem; use `lifecycle_and_society` when plastics are a
material, product, waste stream or policy object.

| Case | Tier | Example |
|---|---|---|
| Bioplastic or biodegradable material work (synthesis, production, films), even when the introduction mentions pollution | lifecycle | W4405218092 (carrageenan-starch films); W3102032044 (PHA from food waste) |
| Recycling, upcycling and degradation of plastics by microbes or catalysts | lifecycle | W2009646475 (PET aminolysis); W4387455363 (microbial PET degradation) |
| Plastic bag bans and consumer packaging behaviour | lifecycle | W4403002196 (bag ban repeal); W983121427 (vendors and a bag ban) |
| Plastic waste trade, informal waste pickers, plastics governance and circular economy | lifecycle | W7164353140 (plastic colonialism); W4366263188 (informal waste collectors); W4406132137 (Galapagos circular economy) |
| Political critique of plastic roads or recycling as a fix | lifecycle | W7160654518 |
| Treaties and laws aimed at plastic pollution | core | W4412689561 (treaty finance); W4405525248 (Philippine law on plastic pollution) |
| Machine learning that detects plastic waste among other waste types | core | W4389204248 (waste detection, owner ruling) |
| Garbage and globalisation essays that use plastic debris as the example | core | W2900688998 |
| Outreach or teaching about plastic pollution | core | W3041546733 (community outreach on marine plastic) |
| Pilot exception: nanofabrication of biodegradable plastics | core (owner pilot answer; later bioplastic works are lifecycle) | W1985526137 |

## 3. Chemicals in plastics

- BPA, phthalates or other additives leaching from plastics count as `chemicals-in-plastics` even as a side point of
  the paper. Example: W2004243790 (rebuttal mentioning BPA from polycarbonate cages).
- A waste-management paper that only mentions additives in plastic waste is lifecycle, not chemicals. Example:
  W2120361749.

## 4. Records and notices

- An editorial notice (an Expression of Concern, a correction) takes its subject paper's label. Example: W7203858129.
- Micro- and nano-particles in a plastics study count as plastic (`core`). Example: W7125529661.
- When the title and abstract do not match (an OpenAlex record error), label from the abstract. Example:
  W2127391942.

## 5. Centrality

A work kept as plastic-related in the lifecycle tier has `plastics_centrality` of `primary` or `substantial`.
`incidental` and `none` mean not plastic-related (taxonomy addendum section 4). When the owner keeps a list-style
work as plastic-related (section 1), record `substantial`. `scripts/merge_claude_labels.py` refuses a plastic-related
row with `incidental` or `none`.
