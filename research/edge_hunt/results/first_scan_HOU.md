# Player edge scan, 2026-12-06 (run 1), lineup: HOU

Heat-map family: true player-to-player spread sd 0.066 xTB per PA (odd/even split r=0.29). Out of sample, the top-10% 2024-25 cells held in 2026 42% of the time vs ~19% by chance.

## Best matchups for this lineup (vs 2026 starters with 10+ starts)
- **Isaac Paredes vs Jacob deGrom** (RHP): about +2.8pp on P(TB>=2) from the heat map. Driver: breaking balls down and away. deGrom throws there 40% vs RHB (league 11%); Paredes does +0.14 xTB per PA there vs his own norm on 179 PAs, shrunk to +0.09. [VALIDATED (held in 2026); 2026 alone +0.17 on 68 PAs]
- **Jeremy Peña vs Payton Tolle** (LHP): about +1.7pp on P(TB>=2) from the heat map. Driver: hard stuff (4-seam/sinker/cutter) up and away. Tolle throws there 19% vs RHB (league 9%); Peña does +0.27 xTB per PA there vs his own norm on 74 PAs, shrunk to +0.13. [VALIDATED (held in 2026); 2026 alone +0.51 on 30 PAs]
- **Yainer Diaz vs Eric Lauer** (LHP): about +1.5pp on P(TB>=2) from the heat map. Driver: hard stuff (4-seam/sinker/cutter) up and away. Lauer throws there 19% vs RHB (league 9%); Diaz does +0.22 xTB per PA there vs his own norm on 107 PAs, shrunk to +0.12. [VALIDATED (held in 2026); 2026 alone +0.23 on 26 PAs]
- **Yordan Alvarez vs Tyler Phillips** (RHP): about +1.4pp on P(TB>=2) from the heat map. Driver: breaking balls down over the middle. Phillips throws there 10% vs LHB (league 5%); Alvarez does +0.16 xTB per PA there vs his own norm on 92 PAs, shrunk to +0.08. [hunch (did not hold in 2026); 2026 alone +0.37 on 41 PAs]
- **Christian Walker vs Adrian Houser** (RHP): about +1.4pp on P(TB>=2) from the heat map. Driver: hard stuff (4-seam/sinker/cutter) down over the middle. Houser throws there 13% vs RHB (league 4%); Walker does +0.12 xTB per PA there vs his own norm on 99 PAs, shrunk to +0.06. [hunch (did not hold in 2026); 2026 alone +0.09 on 33 PAs] Contact platoon split vs RHP adds about +2.9pp.
- **Jose Altuve vs Cristian Javier** (RHP): about +0.9pp on P(TB>=2) from the heat map. Driver: hard stuff (4-seam/sinker/cutter) up over the middle. Javier throws there 14% vs RHB (league 8%); Altuve does +0.05 xTB per PA there vs his own norm on 187 PAs, shrunk to +0.04. [hunch (did not hold in 2026); 2026 alone +0.03 on 50 PAs] Contact platoon split vs RHP adds about -0.7pp.

## Matchups to avoid
- **Yainer Diaz vs Sonny Gray** (RHP): about -1.7pp on P(TB>=2) from the heat map. Driver: hard stuff (4-seam/sinker/cutter) down and away. Gray throws there 21% vs RHB (league 7%); Diaz does -0.13 xTB per PA there vs his own norm on 45 PAs, shrunk to -0.04. [hunch (did not hold in 2026); 2026 alone -0.07 on 13 PAs]
- **Yordan Alvarez vs Eric Lauer** (LHP): about -1.6pp on P(TB>=2) from the heat map. Driver: breaking balls down and in. Lauer stays away from there, only 1% vs LHB (league 7%); Alvarez does +0.12 xTB per PA there vs his own norm on 79 PAs, shrunk to +0.06. [hunch (did not hold in 2026); 2026 alone +0.28 on 45 PAs]
- **Jeremy Peña vs Clay Holmes** (RHP): about -1.6pp on P(TB>=2) from the heat map. Driver: hard stuff (4-seam/sinker/cutter) up and away. Holmes stays away from there, only 2% vs RHB (league 9%); Peña does +0.27 xTB per PA there vs his own norm on 74 PAs, shrunk to +0.13. [VALIDATED (held in 2026); 2026 alone +0.51 on 30 PAs]
- **Isaac Paredes vs Mitch Bratt** (LHP): about -1.5pp on P(TB>=2) from the heat map. Driver: breaking balls down and away. Bratt stays away from there, only 1% vs RHB (league 11%); Paredes does +0.14 xTB per PA there vs his own norm on 179 PAs, shrunk to +0.09. [VALIDATED (held in 2026); 2026 alone +0.17 on 68 PAs]

## Heat-map spotlight (held out of sample, new this run)
- **James Wood**: hard stuff (4-seam/sinker/cutter) up over the middle +0.31 xTB per PA shrunk (raw +0.67 on 71 PAs; 2024-25 said +0.18, 2026 alone +0.84 on 31). Starters who live there most vs LHB: Schlittler 16%, Scott 13%, Misiorowski 13%.
- **Aaron Judge**: breaking balls down and away -0.19 xTB per PA shrunk (raw -0.29 on 182 PAs; 2024-25 said -0.20, 2026 alone -0.18 on 23). Starters who live there most vs RHB: deGrom 40%, Fisher 32%, Burns 31%.
- **Bryce Harper**: hard stuff (4-seam/sinker/cutter) middle-height over the middle +0.19 xTB per PA shrunk (raw +0.39 on 82 PAs; 2024-25 said +0.13, 2026 alone +0.55 on 25). Starters who live there most vs LHB: Skubal 7%, Schlittler 7%, Vásquez 7%.

## Contact platoon split spotlight (quality on contact is not platoon-split in the base model)
- **Heliot Ramos** on contact vs RHP: -0.089 xSLG per ball in play vs his other side (raw -0.213, 813 BIP vs RHP).
- **Nick Kurtz** on contact vs RHP: +0.077 xSLG per ball in play vs his other side (raw +0.281, 321 BIP vs RHP).

Approximate pp conversion: score x 2.6 starter PAs x 33pp per extra expected TB. Not yet in production; matchup score family checked out of sample: 2026 slope 1.7, 2024 0.3, 2025 0.5 (1.0 = fully real).