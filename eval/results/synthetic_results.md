# Synthetic evaluation (NOT real humming)

60 catalogue songs, 3 simulated hums per song, 15 out-of-catalogue songs as negatives, seed 42.

## solo voice reference (YIN)

- top-1 91.7%, top-3 95.6%, MRR 0.939 (180 queries)
- stage 1 alone (interval DTW): top-1 93.9%; true song inside its top-5 / top-8 / top-20: 99.4% / 99.4% / 100.0%
- median DTW cost: true song 0.35, best song for out-of-catalogue hums 0.83
- catalogue build 13.0 s, median query 0.299 s

| max_cost | correct & accepted | wrong & accepted | out-of-catalogue falsely accepted |
|---|---|---|---|
| 0.4 | 69.4% | 1.7% | 2.2% |
| 0.6 | 90.6% | 2.2% | 20.0% |
| 0.8 | 91.7% | 3.9% | 46.7% |
| 1.0 | 91.7% | 6.1% | 88.9% |
| 1.2 | 91.7% | 6.7% | 97.8% |
| 1.4 | 91.7% | 7.2% | 97.8% |

## melody + chord pad reference (salience)

- top-1 92.2%, top-3 95.6%, MRR 0.946 (180 queries)
- stage 1 alone (interval DTW): top-1 94.4%; true song inside its top-5 / top-8 / top-20: 98.9% / 100.0% / 100.0%
- median DTW cost: true song 0.36, best song for out-of-catalogue hums 0.76
- catalogue build 18.8 s, median query 0.292 s

| max_cost | correct & accepted | wrong & accepted | out-of-catalogue falsely accepted |
|---|---|---|---|
| 0.4 | 60.6% | 1.1% | 2.2% |
| 0.6 | 88.9% | 2.2% | 17.8% |
| 0.8 | 92.2% | 3.9% | 53.3% |
| 1.0 | 92.2% | 6.7% | 95.6% |
| 1.2 | 92.2% | 7.8% | 100.0% |
| 1.4 | 92.2% | 7.8% | 100.0% |
