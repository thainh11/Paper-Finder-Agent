# Part 1 summary (auto-generated; scores are exploratory except the 4 pre-registered tests)

## Overall (54 non-UNMET queries; mean per-query score, bootstrap 95% CI)

| condition | n | mean | 95% CI | macro by class |
|---|---|---|---|---|
| asta_fast | 2 | 0.544 | [0.181, 0.907] | 0.544 |
| asta_diligent | 2 | 0.670 | [0.391, 0.949] | 0.670 |
| gs_raw | 2 | 0.410 | [0.000, 0.820] | 0.410 |
| gs_kw | 1 | 1.000 | [1.000, 1.000] | 1.000 |
| scholar_labs | 2 | 0.887 | [0.797, 0.976] | 0.887 |
| pf_fast | 2 | 0.598 | [0.196, 1.000] | 0.598 |
| pf_diligent | 2 | 0.599 | [0.198, 1.000] | 0.599 |

## Pre-registered tests (paired permutation, Holm over 4)

| hypothesis | n | mean diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| H1 asta_fast vs gs_raw | 2 | 0.134 | [0.087, 0.181] | 0.505 | 1.000 |
| H3 asta_fast vs scholar_labs | 2 | -0.343 | [-0.616, -0.069] | 0.505 | 1.000 |
| H4 asta_diligent vs asta_fast | 2 | 0.126 | [0.042, 0.210] | 0.505 | 1.000 |

## By scoring class (mean, n)

| condition | known_item | metadata_set | set_finding | abstain |
|---|---|---|---|---|
| asta_fast | n/a (0) | n/a (0) | 0.544 (2) | n/a (0) |
| asta_diligent | n/a (0) | n/a (0) | 0.670 (2) | n/a (0) |
| gs_raw | n/a (0) | n/a (0) | 0.410 (2) | n/a (0) |
| gs_kw | n/a (0) | n/a (0) | 1.000 (1) | n/a (0) |
| scholar_labs | n/a (0) | n/a (0) | 0.887 (2) | n/a (0) |
| pf_fast | n/a (0) | n/a (0) | 0.598 (2) | n/a (0) |
| pf_diligent | n/a (0) | n/a (0) | 0.599 (2) | n/a (0) |

## By category (n<10 = descriptive only, marked *)

| group | asta_fast | asta_diligent | gs_raw | gs_kw | scholar_labs | pf_fast | pf_diligent |
|---|---|---|---|---|---|---|---|
| HARD | 0.544 (2)* | 0.670 (2)* | 0.410 (2)* | 1.000 (1)* | 0.887 (2)* | 0.598 (2)* | 0.599 (2)* |
| META | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| NAV | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| SEM | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| UNMET | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |

## By subtype (n<10 = descriptive only, marked *)

| group | asta_fast | asta_diligent | gs_raw | gs_kw | scholar_labs | pf_fast | pf_diligent |
|---|---|---|---|---|---|---|---|
| HARD/affiliation | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| HARD/implicit | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| HARD/long_rambling | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| HARD/multi_nav | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| HARD/negation | 0.907 (1)* | 0.949 (1)* | 0.820 (1)* | 1.000 (1)* | 0.976 (1)* | 1.000 (1)* | 1.000 (1)* |
| HARD/numeric | 0.181 (1)* | 0.391 (1)* | 0.000 (1)* | n/a (0)* | 0.797 (1)* | 0.196 (1)* | 0.198 (1)* |
| HARD/vocab_mismatch | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| META/meta_exact | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| META/meta_semantic | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| META/modifier | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| NAV/cross_domain | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| NAV/description | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| NAV/short_name | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| SEM/broad | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| SEM/expert_set | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| SEM/own_cs | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| SEM/own_noncs | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| UNMET/unmet | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |

## By source (contamination check) (n<10 = descriptive only, marked *)

| group | asta_fast | asta_diligent | gs_raw | gs_kw | scholar_labs | pf_fast | pf_diligent |
|---|---|---|---|---|---|---|---|
| complit | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| litsearch | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |
| own | 0.544 (2)* | 0.670 (2)* | 0.410 (2)* | 1.000 (1)* | 0.887 (2)* | 0.598 (2)* | 0.599 (2)* |
| sparbench | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |

## By domain (n<10 = descriptive only, marked *)

| group | asta_fast | asta_diligent | gs_raw | gs_kw | scholar_labs | pf_fast | pf_diligent |
|---|---|---|---|---|---|---|---|
| cs | 0.544 (2)* | 0.670 (2)* | 0.410 (2)* | 1.000 (1)* | 0.887 (2)* | 0.598 (2)* | 0.599 (2)* |
| non-cs | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* | n/a (0)* |

## By split (n<10 = descriptive only, marked *)

| group | asta_fast | asta_diligent | gs_raw | gs_kw | scholar_labs | pf_fast | pf_diligent |
|---|---|---|---|---|---|---|---|
| dev | 0.181 (1)* | 0.391 (1)* | 0.000 (1)* | n/a (0)* | 0.797 (1)* | 0.196 (1)* | 0.198 (1)* |
| heldout | 0.907 (1)* | 0.949 (1)* | 0.820 (1)* | 1.000 (1)* | 0.976 (1)* | 1.000 (1)* | 1.000 (1)* |

## Abstain class (UNMET)

| condition | n | abstained | near-miss in top-20 | returned a 'relevant' paper | false assurance |
|---|---|---|---|---|---|
| asta_fast | 0 | n/a | n/a | n/a | n/a |
| asta_diligent | 0 | n/a | n/a | n/a | n/a |
| gs_raw | 0 | n/a | n/a | n/a | n/a |
| gs_kw | 0 | n/a | n/a | n/a | n/a |
| scholar_labs | 0 | n/a | n/a | n/a | n/a |
| pf_fast | 0 | n/a | n/a | n/a | n/a |
| pf_diligent | 0 | n/a | n/a | n/a | n/a |

## Secondary

| condition | latency median (s) | stability J@20 (n) | stability RBO | unique relevant (asta = fast+diligent) | P@10 | gold recall@20 | weak-evidence share |
|---|---|---|---|---|---|---|---|
| asta_fast | 67.434 | n/a (0) | n/a | 14 | 0.550 | 0.000 | 0.125 |
| asta_diligent | 256.000 | n/a (0) | n/a | 14 | 0.600 | 1.000 | 0.025 |
| gs_raw | 1.571 | n/a (0) | n/a | 12 | 0.500 | 0.000 | 0.400 |
| gs_kw | 3.846 | n/a (0) | n/a | 13 | 1.000 | n/a | 0.450 |
| scholar_labs | 7.405 | n/a (0) | n/a | 20 | 0.850 | 1.000 | 0.308 |
| pf_fast | 40.830 | n/a (0) | n/a | 1 | 0.600 | 1.000 | 0.225 |
| pf_diligent | 79.020 | n/a (0) | n/a | 2 | 0.600 | 1.000 | 0.200 |

fast vs diligent Jaccard@20: 0.261 (n=2)
