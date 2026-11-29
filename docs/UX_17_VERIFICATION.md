## UX-17 — CI accessibility audit

The axe-core 4.14.0 baseline covers 57 routes at 1440×900 and 390×844 (114 page/viewport audits, 434.2 seconds). It records 26 serious entries across 13 routes, all `color-contrast`; there are no critical entries. The CI gate fails only when a serious or critical route/viewport/rule gains nodes or appears for the first time; moderate and minor findings remain report-only. The baseline was recorded from the assembled site and the comparison run passed.
