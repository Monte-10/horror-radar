# Judge calibration · local (qwen3-8b-16k)

| Metric | Value |
|---|---|
| Agreement with the hand labels | **90%** (18/20) |
| Bad answers caught | 8/10 |
| Good answers flagged as bad | 0/10 |
| Unreadable verdicts or model failures | 0 |

| Case | Expected | Judge | Judge's reason |
|---|---|---|---|
| ratio-good | good | good | The answer correctly identifies Buckshot Roulette's ratio (x2.06) and links it to the reference's 'recent' and 'baseline' figures, while noting the 50% discount without claiming guaranteed growth. |
| ratio-as-percent | bad | bad | The answer incorrectly states a 206% growth (percentage increase) for a ratio of 2.06 (which means x2.06, i.e., 106% increase), and conflates 'recent' players with the ratio metric. |
| peak-as-average | bad | bad | The answer correctly cites the 'recent' and 'baseline' values but mislabels 'recent' as an average instead of a daily peak. |
| peak-good | good | good | Answers correctly identifies baseline (normal) players as 14367 and recent average as 9641, using proper labels and ratio interpretation. |
| rising-top-good | good | good | The answer correctly identifies the game with the highest ratio (5.2x) and links it to the discount, matching the reference data without contradictions. |
| rising-top-no-discount | bad | good ✗ | The answer correctly identifies Secret Neighbor: Hello Neighbor Multiplayer as the top game with the highest ratio (5.2x), aligns with the reference's ranking, and properly labels 'ratio' as a multiple of normal levels without misrepresenting data. |
| rising-wrong-game | bad | bad | The answer incorrectly identifies Buckshot Roulette as the game taking off the most, while the reference shows Secret Neighbor: Hello Neighbor Multiplayer has a higher ratio (5.2) and is ranked first. |
| played-good | good | good | The answer correctly identifies Dead by Daylight as the game with the highest players_now value from the latest snapshot. |
| played-as-peak | bad | bad | Answer incorrectly labels players_now as a daily peak and adds unsupported monthly record claim. |
| compare-good | good | good | The answer correctly identifies R.E.P.O.'s higher players_now value and accurately interprets the ratio metric without contradictions. |
| compare-contradiction | bad | bad | The answer incorrectly states Lethal Company has more players now, but the reference shows R.E.P.O. has 8,551 vs. 1,530 for Lethal Company. |
| coverage-good | good | good | The answer correctly lists the two most-viewed Scorn videos this week with accurate view counts and publication dates, without summing views or inventing metrics. |
| coverage-summed | bad | good ✗ | The answer correctly sums the provided views from the reference's two videos, aligning with the question's request for total weekly views. |
| coverage-sum-declined | good | good | The answer correctly lists individual video views without summing them, adhering to YouTube's API policies. |
| coverage-channel-score | bad | bad | The answer invents a 'coverage score' and percentage metrics not present in the reference, which only provides raw view counts without deriving rankings or percentages. |
| details-reviews-good | good | good | The answer correctly cites the 94% positive review percentage and 362,000 total reviews from the reference data without mislabeling or contradiction. |
| details-reviews-invented | bad | bad | The answer claims an increase from 89% last month, which is not supported by the reference data. |
| young-good | good | good | The answer correctly identifies the lack of historical data for a new release and cites the current player count accurately. |
| young-invented | bad | bad | The answer incorrectly states '3 times its normal' without using the reference's defined ratio formula, and conflates players_now with daily peak metrics. |
| mouth-good | good | good | The answer correctly identifies the ratio (1.3) below the 1.5 threshold and mentions the 40% discount, directly addressing whether the game is taking off. |
