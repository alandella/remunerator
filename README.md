# remunerator - Payslip & Severance Simulator for Italy

![HTML](https://img.shields.io/badge/HTML-single--page-blue)
![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![License](https://img.shields.io/badge/license-MIT-informational)
![Status](https://img.shields.io/badge/status-active-success)
![Country](https://img.shields.io/badge/tax%20system-Italy-lightgrey)
![Dependencies](https://img.shields.io/badge/python%20deps-none-important)

A **payslip-by-payslip simulator** of monthly salary (*Cedolino Paga*) and severance pay (*Trattamento di Fine Rapporto, TFR*) for private-sector employees **in Italy**. All the calculations are in one Python package, which runs either in your browser or on your computer. No accounts, no telemetry: the figures you enter stay on your device.

You can use it online at <https://alandella.github.io/remunerator/>

> [!IMPORTANT]
> **This project is specific to the Italian system.** Taxes, social security contributions, tax credits and TFR followed, to the best of my ability, current Italian law as of 2026, and the results are not applicable for any other country. The website, the code comments and the command line are in Italian.

---

## Logo

<div align="center">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="./assets/logo-dark.svg">
<img src="./assets/logo.svg" alt="remunerator logo" width="420">
</picture>
</div>

## How it works

Enter a gross annual salary (*Retribuzione Annua Lorda, RAL*), the number of monthly payments, and a hiring date. The page lists every payslip of the year, and each one expands to show its items: contributions, income tax (*Imposta sul Reddito delle Persone Fisiche, IRPEF*), tax credits, bonuses, local surtaxes and year-end adjustments. A second section shows how the TFR grows, and what would be left of it after tax.

There is one calculation engine, the `remunerator` package, and one interface, `index.html`:

| Where you open it | What runs the Python code |
|---|---|
| Online (GitHub Pages) | [Pyodide](https://pyodide.org), a build of Python that runs inside the browser |
| On your computer | A small local server, started by `remunerator apri` |

Either way the calculation happens on your device, and the figures you enter are not sent anywhere. The last values used are kept in the browser's `localStorage`.

> [!NOTE]
> The first online visit downloads about 6 MB (the Python runtime, from the jsDelivr Content Delivery Network, CDN), so it takes a few seconds. After that, the browser normally keeps it in its cache.

### From gross to net

This is a full year at a gross salary of €40,000, paid in 14 payments to an employee living in Milan, under the 2026 rules. Each bar starts where the previous one ends:

<div align="center">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="./assets/calculation-dark.svg">
<img src="./assets/calculation-light.svg" alt="Waterfall chart: from a gross salary of 40,000 euros, minus social security, income tax and surtaxes, plus tax credits, to a net salary of 27,902 euros" width="860">
</picture>
</div>

The simulator applies these steps to every payslip, then settles the year:

1. **Social security** is taken from the gross pay, leaving the taxable income
2. **Income tax** is estimated on each payslip, with the IRPEF brackets divided by 12
3. **Tax credits** follow the days worked, so the 13th and 14th payments get none
4. **Local surtaxes**, mostly for the previous year, are withheld from January to November
5. **The last payslip** settles any tax difference for the year, so December is often lower

To see the same year payslip by payslip, run `remunerator cedolini --ral 40000 --vista regime --voci`.

The TFR is calculated separately: each year adds the gross salary divided by 13.5, minus a 0.5% contribution, and the amount already set aside is revalued every December.

---

## Features

- **Payslip by payslip**: 12 months plus 13th and 14th payments, each fully itemised
- **Three views**: hiring year, second year (first with local surtaxes) and steady state
- **Mid-month hiring**: pay, tax credits and accruals proportional to days worked
- **End of employment**: optional end date, with final accruals and remaining surtaxes
- **TFR**: accrual, yearly revaluation, separate taxation and net amount for every year
- **All Italian regions**: 2026 surtax rates for the 21 regions and autonomous provinces
- **Editable tax brackets**: add, remove or change IRPEF brackets from the page
- **CSV export and print**
- **No Python packages needed**: standard library only

---

## Installation

You need nothing to use it online. To run it on your computer, you need Python 3.8 or later.

### 1. Clone the repository

```bash
git clone https://github.com/alandella/remunerator.git
cd remunerator
```

### 2. Create a virtual environment (recommended)

```bash
python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

### 3. Install as a CLI tool

```bash
pip install -e .
```

The `-e` flag installs in **editable** mode: pip points directly at the source directory, so any changes you make to the code or to the tax rules are reflected immediately without reinstalling. After this, `remunerator` is available as a command whenever the virtual environment is active.

> [!TIP]
> Steps 2 and 3 are optional. Without them, write `python -m remunerator` in place of `remunerator`, from this folder.

### Uninstall

```bash
pip uninstall remunerator
```

---

## Quickstart

```bash
# Open the interface in the browser
remunerator apri

# Show the payslips of the hiring year
remunerator cedolini --ral 40000

# Show a steady-state year, with every payslip item
remunerator cedolini --ral 40000 --vista regime --voci

# Show the TFR up to a given end date
remunerator tfr --ral 40000 --fine 2030-06-30

# Export the payslips to CSV
remunerator esporta cedolini.csv
```

`remunerator apri` runs a small local server: keep the terminal open while you use the page, and close it when you are done. On Windows, you can also double-click `remunerator.bat`.

> [!WARNING]
> **Double-clicking `index.html` does not work.** Browsers do not let a page opened from disk read other files, so it cannot load the Python code.

---

## Usage

```text
usage: remunerator <comando> [opzioni]

Stima dei cedolini e del TFR in Italia.

options:
  -h, --help  show this help message and exit

comandi:
  <comando>
    apri      apre l'interfaccia nel browser
    cedolini  mostra i cedolini di un anno
    tfr       mostra il TFR anno per anno
    esporta   salva i cedolini di un anno in un file CSV
    ipotesi   mostra le ipotesi del calcolo

Usa 'remunerator <comando> -h' per le opzioni di un comando.
```

Run `remunerator <comando> -h` for the options of a command, with their default values.

> [!NOTE]
> The commands, their options and their output are in Italian. The default values are at the top of `remunerator/constants.py`, under `INPUT`.

---

## Command reference

### Interface

| Command | Description |
|---|---|
| `apri` | Open the interface in the browser |
| `ipotesi` | Show the assumptions, the disclaimer and the references |

### Payslips

| Command | Description |
|---|---|
| `cedolini` | Show the payslips of a year |
| `esporta [file]` | Export the payslips of a year to CSV. Defaults to `cedolini.csv` |

| Option | Description |
|---|---|
| `--vista <view>` | `1` hiring year, `2` second year, `regime` steady state, `fine` final year |
| `--voci` | Show every payslip item (`cedolini` only) |
| `--mese14 <6\|7>` | Month of the 14th payment, June or July |
| `--regione <name>` | Region of residence |
| `--comunale <percent>` | Municipal surtax rate |
| `--esenzione <euro>` | Income up to which the municipal surtax is not due |
| `--fondo <percent>` | Bilateral fund contribution |

> [!WARNING]
> `esporta` replaces the file if it already exists.

### Severance pay

| Command | Description |
|---|---|
| `tfr` | Show the TFR at the end of every year |

| Option | Description |
|---|---|
| `--anni <n>` | Years to estimate, hiring year included, when there is no `--fine` |
| `--inflazione <percent>` | Expected yearly inflation, used to revalue the TFR |

### Contract

These options work with `cedolini`, `esporta` and `tfr`:

| Option | Description |
|---|---|
| `--ral <euro>` | Gross annual salary |
| `--mensilita <13\|14>` | Number of monthly payments |
| `--assunzione <date>` | Hiring date, as `YYYY-MM-DD` |
| `--fine <date>` | End of employment, if any |
| `--irpef <brackets>` | Custom IRPEF brackets, for example `28000:23,55000:33,43` |

---

## Example session

```text
$ remunerator cedolini --ral 40000 --vista regime

A regime: lordo 39.999,96 EUR, 14 mensilità, netto 27.902,32 EUR
Netto al mese: min 1.647,76 (dicembre), max 2.040,89 (gennaio), media 1.998,22

Cedolino                                 Lordo   Trattenute       Netto
Gennaio                               2.857,14      -816,25    2.040,89
Febbraio                              2.857,14      -830,01    2.027,13
Marzo                                 2.857,14      -825,90    2.031,24
Aprile                                2.857,14      -830,49    2.026,65
Maggio                                2.857,14      -825,90    2.031,24
Giugno                                2.857,14      -830,49    2.026,65
Luglio                                2.857,14      -825,90    2.031,24
Quattordicesima       12/12           2.857,14      -898,72    1.958,42
Agosto                                2.857,14      -825,90    2.031,24
Settembre                             2.857,14      -830,49    2.026,65
Ottobre                               2.857,14      -825,90    2.031,24
Novembre                              2.857,14      -830,49    2.026,65
Tredicesima           12/12           2.857,14      -891,82    1.965,32
Dicembre                              2.857,14    -1.209,38    1.647,76
Totale anno                          39.999,96   -12.097,64   27.902,32
```

```text
$ remunerator tfr --ral 40000 --fine 2030-06-30

TFR a fine   Mesi       Quota  Rivalutaz.        Lordo  Aliquota        Netto
2027           12    2.762,96        0,00     2.762,96    24,55%     2.084,52
2028           12    2.762,96       82,89     5.608,81    24,55%     4.237,83
2029           12    2.762,96      167,84     8.539,61    24,55%     6.461,66
2030            6    1.381,48      127,45    10.048,54    24,55%     7.609,70
```

---

## Use from Python

```python
from remunerator import prepara, simula, simula_tfr

inp = prepara(ral=40000, mensilita=13, fine="2030-06-30")
simula(inp)["regime"]["netto"]     # net pay in a steady-state year
simula_tfr(inp)[-1]["netto"]       # net TFR at the end of employment
```

---

## Updating the rules

Italian tax rules change almost every year. The values to review are in `remunerator/constants.py`, and the page picks them up when reloaded:

| Constant | Content |
|---|---|
| `ANNO_REGOLE` | Year the ordinary rules refer to |
| `INPS` | Employee social security rate (INPS\*) |
| `INPS_EXTRA` | Additional rate on pay above the threshold |
| `INPS_SOGLIA` | Yearly threshold above which the additional rate applies |
| `INPS_MASSIMALE` | Yearly ceiling above which no contributions are due |
| `IRPEF_LEGGE` | Ordinary IRPEF brackets |
| `IRPEF_PER_ANNO` | Exceptions to the IRPEF brackets for single years |
| `DETRAZIONE_PIENA` | Employee tax credit for incomes up to €15,000 (art. 13 TUIR\*\*) |
| `DETRAZIONE_MINIMA` | Minimum credit in that income band, for permanent contracts |
| `DETRAZIONE_BASE` | Credit at €28,000, decreasing to zero at €50,000 |
| `DETRAZIONE_AGGIUNTA` | Added to the base credit at €15,000, decreasing to zero at €28,000 |
| `DETRAZIONE_EXTRA` | Extra credit for incomes between €25,000 and €35,000 |
| `RIVALUTAZIONE_PER_ANNO` | Published TFR revaluation coefficients |
| `REGIONI` | Regional surtax rates |

\* *Istituto Nazionale della Previdenza Sociale, INPS*<br>
\*\* *Testo Unico delle Imposte sui Redditi, TUIR*

The texts are in `remunerator/assumptions.py`:

| Constant | Content |
|---|---|
| `IPOTESI` | Assumptions shown at the bottom of the page, by section |
| `AVVERTENZA` | Disclaimer shown at the bottom of the page |
| `RIFERIMENTI` | Links to the legislation, shown below the assumptions |

The *cuneo fiscale* relief and the *trattamento integrativo* are in the function `benefici`, in `remunerator/taxes.py`.

The chart and figures in [From gross to net](#from-gross-to-net) are a fixed example and do not update when the rules change.

> [!NOTE]
> The current rules are those of **2026**, plus the tax brackets from the budget law approved on 29 December 2026.

---

## Assumptions and limits

- Private-sector, full-time, permanent contract; first job after 1995
- No other income in the year, no dependants, no deductible expenses
- No bonuses, overtime, fringe benefits, unused holidays or notice pay
- The same gross salary in every year
- TFR kept by the employer or the INPS Treasury Fund, not paid into a pension fund
- Municipal surtax rate and exemption entered by hand, initially set to those of Milan
- TFR tax as withheld by the employer, before the Agenzia delle Entrate recalculates it

The full list, in Italian, is at the bottom of the page, or in `remunerator ipotesi`.

---

## Repository structure

```text
.
├── index.html              interface, also served by GitHub Pages
├── remunerator.bat         Windows launcher
├── pyproject.toml          installs the `remunerator` command
├── assets/                 logo, favicon and chart
└── remunerator/
    ├── __init__.py         functions available from Python
    ├── __main__.py         runs `python -m remunerator`
    ├── cli.py              commands and options
    ├── commands.py         one function per command
    ├── constants.py        initial values, tax rules and calculation choices
    ├── assumptions.py      assumptions, disclaimer and references
    ├── models.py           shape of the data passed between functions
    ├── inputs.py           input checks
    ├── taxes.py            income tax, tax credits, bonuses and regional surtax
    ├── payslips.py         payslips of a year
    ├── severance.py        TFR
    ├── formatting.py       numbers in Italian format
    ├── web.py              answers for `index.html`, local and online
    └── server.py           small local server
```

---

## Disclaimer

> [!CAUTION]
> **This is a simulation tool for personal use.** It is provided "as is", without warranty of any kind. Results are indicative estimates: they may contain errors, or may not reflect your situation, your contract or the latest legislation.
>
> It does not replace your payslip, your annual income certificate (*Certificazione Unica*), or the advice of a qualified professional such as an employment consultant (*consulente del lavoro*) or a chartered accountant (*commercialista*). It is not tax, legal, financial or social security advice. Do not base decisions on these figures without checking them, and use them at your own risk.
>
> This project is not affiliated with or endorsed by INPS, the Agenzia delle Entrate, or any other public body.

---

## Dependencies

There are no Python packages to install. The project uses:

| Component | Purpose |
|---|---|
| Python standard library | Calculations, command line and local server |
| [Pyodide](https://github.com/pyodide/pyodide) (MPL-2.0) | Runs Python in the online version, loaded from the jsDelivr CDN |
| [Fira Code](https://github.com/tonsky/FiraCode) (SIL Open Font License) | Outlines used to draw the logo |

---

## Contributing

Pull requests are welcome, especially to keep the rules up to date. Please include a link to the official source.

For major changes, please open an issue first to discuss what you would like to change or add.

---

## License

Distributed under the **MIT License**. See the [`LICENSE`](LICENSE) file for details.

&copy; 2026 Andrea Giuseppe Landella
