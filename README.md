# Connected but not leading: Bitcoin and NASDAQ-100 volatility spillovers, 2015–2026

Code, results and manuscript for a study of volatility spillovers between Bitcoin and the
NASDAQ-100, from February 2015 to December 2026. The sample covers the early market, the
pandemic boom, the 2022–2023 downturn and the spot-ETF period.

**Research preprint** · [Victor Odhiambo Adero](https://orcid.org/0009-0004-9707-9954) · Independent researcher · 28 December 2026

[Read the paper](paper/manuscript.pdf) · [Zenodo DOI 10.5281/zenodo.25709029](https://doi.org/10.5281/zenodo.25709029) · [Download BibTeX](https://aderovick.github.io/bitcoin-nasdaq-spillover/citation.bib) · [Contact the author](https://aderovick.github.io/contact/)

This is an independent research preprint. AI assistants helped with the code, drafting and review. It has not undergone journal peer review.

The author received no external funding for this study and declares no competing interests.

[Explore the findings](https://aderovick.github.io/bitcoin-nasdaq-spillover/)

## Findings

| | 2015–2019 | 2020–2021 | 2022–2023 | 2024–2026 |
|---|---|---|---|---|
| Daily return correlation | 0.02 | 0.35 | 0.47 | 0.23 |
| Weekly volatility spillover index (%) | 0.7 | 2.0 | 13.0 | 8.1 |
| Net direction significant? | no | no | no | no |

The two markets moved together more closely after 2019. The first increase in correlation
and the subsequent decline after 2022–2023 hold up in a paired block bootstrap. The intermediate
increase from 0.35 to 0.47 is uncertain.

Only one of 40 baseline daily tests in Table 4 rejects at 5% before adjustment. None meets the
Bonferroni threshold. The apparent lead could reflect different observation times. The weekly tests
and net-spillover intervals provide little evidence of a stable lead in either direction.
The one-week and ten-week spillover indices are separate estimates. Their difference cannot
identify a causal share for common shocks.

Baseline estimates are in [`results/results.json`](results/results.json). The paper is in
[`paper/manuscript.docx`](paper/manuscript.docx) and [`paper/manuscript.pdf`](paper/manuscript.pdf).

## Methods

1. GJR-GARCH(1,1) with Student-*t* errors for each daily return series.
2. Engle (2002) DCC(1,1) conditional correlation, fitted to the standardized residuals.
3. Cheung–Ng (1996) causality-in-variance tests in both directions, run with and without lag 1.
4. Diebold–Yilmaz (2012) spillover index on weekly log realized variance:
   - VAR lag order chosen by BIC
   - 999-replication residual bootstrap
   - a one-week (*H* = 1) benchmark for contemporaneous dependence
   - HC3 Granger tests
   - 104-week rolling windows
5. Robustness checks
   - [paired circular block bootstrap](results/correlation_sensitivity.json) with 1,999 draws and block lengths of 5, 10 and 20 trading days
   - rolling windows of 78 and 156 weeks
   - horizons of 5 and 20 weeks
   - VAR(1)
   - symmetric GARCH and EGARCH filters

`src/spillover/methods.py` contains the DCC estimator, the Cheung–Ng test, the spillover
index, the bootstrap and the Granger test, written for this study. `tests/test_methods.py`
checks each one on simulated data with known answers.

## Reproduce

Use a clean Python environment with the versions in the requirements file.

```
python -m pip install -r requirements.txt
python analysis/get_data.py        # downloads the two FRED series, checks SHA-256
python -m pytest tests             # method tests on simulated data
python analysis/run_analysis.py    # writes results/
python analysis/correlation_sensitivity.py  # paired block bootstrap
python analysis/make_figures.py    # writes figures/
python paper/build_paper.py        # writes paper/manuscript.docx from results/results.json
```

The manuscript builder loads key estimates from the saved results and checks author-year citations.
The PDF is a print export of the Word document. The daily sample ends on 24 December 2026.
The final week includes the Bitcoin observation on 25 December. Both inputs and the derived
time series should be checked against the original sample before comparing estimates.

## Data

| Series | Source | FRED id |
|---|---|---|
| Coinbase Bitcoin, USD, daily as of 5 p.m. PST per FRED | Coinbase | [CBBTCUSD](https://fred.stlouisfed.org/series/CBBTCUSD) |
| NASDAQ-100, daily close | Nasdaq, Inc. | [NASDAQ100](https://fred.stlouisfed.org/series/NASDAQ100) |

Via FRED, Federal Reserve Bank of St. Louis. © 2018 Coinbase and © 2016 NASDAQ OMX Group, Inc.
See the [provider notices and use restrictions](https://fred.stlouisfed.org/legal/) before downloading.
Both series are copyrighted by their providers, so the raw files are **not** included.
`analysis/get_data.py` downloads them from FRED. FRED keeps adding new days and may revise the
most recent ones, so `data/CHECKSUMS.txt` records the SHA-256 of the rows the study uses
(from 1 February 2015 through 24 December 2026 for Nasdaq and 25 December 2026 for Coinbase), taken from files downloaded on 28 December 2026. The
script reports whether a fresh download contains exactly those rows.

The `results/` folder holds only derived statistics: correlation paths, spillover estimates and
weekly log realized variance.

## Layout

```
analysis/   get_data.py, run_analysis.py, correlation_sensitivity.py, make_figures.py
docs/       interactive study page and a copy of the preprint PDF
src/        spillover/ (data loading, estimators)
tests/      estimator tests on simulated data
results/    results.json and derived CSV files
figures/    the four figures of the paper
paper/      manuscript builder, reference list, manuscript (DOCX, PDF)
```

## Cite the preprint

```bibtex
@unpublished{adero2026bitcoin,
  author = {Adero, Victor Odhiambo},
  title  = {Connected but not leading: volatility spillovers between {Bitcoin} and the {NASDAQ-100} from 2015 to the spot-{ETF} era},
  year   = {2026},
  note   = {Research preprint, 28 December 2026},
  doi    = {10.5281/zenodo.25709029},
  url    = {https://aderovick.github.io/bitcoin-nasdaq-spillover/}
}
```

[GitHub citation](CITATION.cff) · [Zenodo archive](https://zenodo.org/records/25709029)

## Licence

- Code: MIT (see [`LICENSE`](LICENSE)).
- Manuscript, figures and derived results: CC BY 4.0 (see [`LICENSE-paper.md`](LICENSE-paper.md)).
- The raw data remain under their providers' terms.
