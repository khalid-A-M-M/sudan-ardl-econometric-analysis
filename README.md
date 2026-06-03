# Econometric Analysis of Inflation, Trade Openness, and Economic Growth in Sudan Using ARDL

## Overview

This project presents an applied econometric study of the relationship between inflation, trade openness, and economic growth in Sudan using annual open data from the World Bank.

The analysis follows a graduate-level research structure: data preparation, descriptive analysis, unit-root testing, ARDL model selection, long-run estimation, error-correction modeling, diagnostic testing, and interpretation of results.

## Research Topic

**The impact of inflation and trade openness on economic growth in Sudan: an ARDL and error-correction approach using World Bank open data.**

## Variables

- `GDP_Growth`: annual GDP growth rate
- `Inflation`: annual consumer price inflation
- `Trade_Openness`: trade as a percentage of GDP

## Econometric Workflow

1. Build a cleaned annual Sudan macroeconomic dataset.
2. Produce descriptive statistics and correlation matrix.
3. Conduct simplified ADF unit-root tests.
4. Estimate candidate ARDL models and select the best lag structure by AIC.
5. Estimate an ECM-style short-run model using the lagged residual from the long-run equation.
6. Generate diagnostic tests and EViews-like tables.
7. Create an Arabic academic Word report with English tables and figures.

## Visual Results

![Sudan macro series](reports/figures/sudan_macro_series.png)

![Correlation heatmap](reports/figures/correlation_heatmap.png)

![ARDL actual fitted](reports/figures/ardl_actual_fitted.png)

![ECM residuals](reports/figures/ecm_residuals.png)

## Main Outputs

```text
reports/sudan_ardl_phd_style_report_ar.docx
reports/executive_summary_ar.md
reports/tables/
reports/figures/
data/processed/sudan_ardl_dataset.csv
scripts/build_sudan_ardl_analysis.py
```

## How to Run

```bash
pip install -r requirements.txt
python scripts/build_sudan_ardl_analysis.py
```

## Tools Used

- Python
- pandas
- numpy
- scipy
- matplotlib
- python-docx
- World Bank Open Data
