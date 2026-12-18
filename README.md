# Financial Statement Generator

_README last updated: 19 December 2026 (version 0.5.0)_

Turns ASB bank account CSV exports into a custom Excel workbook. Currently formatted like a printed bank statement, with charts and summary of income/outcome.
I often find it difficult to track my financials. This tool is made to visualise where my money comes and goes, by reading straight from transaction statements. SPOILER: It's mostly food...

## What the tool does

Give it (currently only ASB accounts) transaction CSV exports, and it creates a single `.xlsx` file:

- **Summary** sheet: opening balance, money in, money out, net and closing balance for each account (and all accounts
  together), a bar chart of money in vs money out by week or month, and a line chart of each account's balance over time.
- One sheet **per account**: Date, Transaction Description, Debit, Credit and running Balance, with opening and closing
  balance rows.
- **Daily Balances** sheet: each account's balance at the end of every day (the data behind the line chart).

Several exports for the same account (e.g. one for each month) are merged into one sheet in date order, and transactions
that appear in more than one file are only counted once. Amounts and dates are Excel numbers and dates, so you can
sum, filter and sort them, and the charts are normal Excel charts you can edit.


## Privacy

The tool is built with privacy first:

- Does not connect to internet. There are no updates, no tracking and no accounts.
- Files are read and processed in memory. The only thing it writes is the workbook you asked for. No copies, temp files
  or logs of your data are left behind.
- Text from the bank file (like a payee name) is always stored as plain text, so it can't run as an Excel formula.
- The `data/` folder and all `.xlsx` files are ignored by git, so real statements don't get committed by accident.

## How to run

You'll need Git and Python 3.11 or newer (developed and tested on Python 3.14, on Windows).

```powershell
git clone https://github.com/XxShadow-Dev-DemonxX/forYanda.git
cd forYanda
python -m venv .venv
.venv\Scripts\python -m pip install --require-hashes -r requirements.txt
```

Then:

1. In ASB internet banking, open your desired account, pick the dates, apply filters, then download and export as **CSV - Generic (Opening/Closing + Running)**. If there's more than one CSV option, choose the one that includes balances: the file has a `Balance` column and starts with an
   `Opening Balance` row. The CSV without balances works too, but its balances can be wrong if your dates end before today.
2. Make a folder called `data` in the project folder and put your CSV file(s) in it.
   (To try out some samples, copy the sample statements from `samples/` into `data/` instead.)
3. Start the app from the project folder and click **Generate**:
   ```powershell
   .venv\Scripts\python -m statement_generator
   ```
4. The workbook is saved in the project folder, named after the dates it covers, e.g.
   `01 Jul 2025 to 31 Jul 2025 Financial Statement.xlsx`. It asks before replacing an existing file.

On macOS or Linux, use `.venv/bin/python` instead of `.venv\Scripts\python`.

### Building the .exe yourself

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m PyInstaller --noconfirm "Financial Statement Generator.spec"
```

This makes `dist\Financial Statement Generator.exe`, a single file (about 14 MB) that runs without Python installed.
It isn't code-signed, so Windows SmartScreen may show an "unknown publisher" warning the first time.

### Checking your own export files

`tools/check_format.py` describes the layout of an export (columns, date order, number formats and so on) without
printing any amounts, names or account numbers, so its output is safe to share when reporting a problem:

```powershell
.venv\Scripts\python tools\check_format.py data\your-export.csv
```

## Current Limitations

- Only **ASB everyday and savings account** CSV exports are supported. Credit cards and other banks aren't yet.
  Everyday accounts have been checked against a real export, savings accounts haven't been tested yet.
- The window is basic for now: it reads every CSV in `data/` and saves to the folder you run it from. There's no file
  picker or drag & drop yet.
- Money moved between accounts you've loaded is left out of the "All accounts" totals. If you only load one of the
  accounts, the transfer still counts as money in or out.
- With the older CSV that has no `Balance` column, balances are worked out backwards from the one balance in the file. The
  app warns you if that balance is for a different day.
- There's no download of the `.exe` yet. For now you run it from source or build it yourself (see above).
- Only tested on Windows.

## Plans

Next:
- A new window that shows your money: drag & drop your files, then see a flow diagram of where it came from and went, for
  each account or all of them together. Exporting to Excel becomes optional.
- Sorting transactions into categories that you can correct.
- A ready-made `.exe` to download from the GitHub Releases page, plus a sample workbook to look at.

Later:
- Other New Zealand banks (ANZ, Westpac, BNZ, Kiwibank).
- An optional personal library that keeps your own statements over time, for long-term trends.
- Sorting spending into categories with a local AI model (running on your own computer) and simple financial advice.
- Choosing the workbook's columns and colours before exporting.

## History

**16 December 2026:** README rewritten for version 0.4.0. Since the first version the tool has been restructured and
tested, gained merging of multiple statements, error checking and the Summary sheet with charts, and is heading
towards a general personal finance tool.

**July 2025:** Original README:

> Program to automate work I help my father with
>
> Takes multiple bank statements and formats them into an Excel spreadsheet in a pre-customised format for my father.
> Allows for easy viewing of information, patterns, etc.
> You might be thinking, "oh, how kind of him to make use of his skills to help his father". Don't be mistaken, this is for my sake. I'm automating this to help myself...
