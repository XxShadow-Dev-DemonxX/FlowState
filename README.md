# Flowstate: a personal finance analyser

_README last updated: 23 December 2026 (version 4.0.0)_

A financial analysis tool that shows where your money comes from, and where it goes, by reading transaction history from CSV files your bank lets you download (currently only supports ASB).  
Built with privacy first - everything happens on your own computer.

I built this tool to solve a personal mystery. Every week I’d try to save money, and every week my bank balance would vanish anyway! I was being robbed... but I was also the culprit. I mean, with food, bills, subscriptions, jumbling up in my head, it was hard to see where everything was going. I’ve always been a visual learner, so I built Flowstate to turn raw bank statements into a clear picture of where my money actually comes and goes. (Spoiler: it's mostly food...)

## What the tool does

Drop your transaction CSV exports onto the window and it shows:

- A **flow diagram (sankey)** of where the money came from and what it was spent on, for all your accounts together or one diagram  
per account, with the share each part makes up. Click a band to see its transactions and the payees that make up most of it.
- Opening balance, money in, money out, net and closing balance, and a chart of each account's balance over time. You can add each day's money in and out to the chart.
- Every transaction, sorted into categories like Groceries, Eating out and Bills. It guesses payments to and from people, asks you about transactions it doesn't know how to categorise, and remembers your answer. You can move a single transaction (a gift, say) or everything from a payee to another category, and add or rename categories to suit you. Any of these can be undone.
- Optional **AI suggestions** for the payees it doesn't recognise, using a model that runs on your own computer (see below).

You can save the diagram as a picture, or save an **Excel workbook** (`.xlsx`) with:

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

- Does not connect to internet unless you turn on looking up shops online (see below). There are no updates, no tracking and
no accounts. The optional AI suggestions only talk to Ollama on your own computer (`127.0.0.1`), and Ollama's cloud models
are refused.
- The AI is only sent payee names, the payment type and the bank's note, never amounts, dates, balances or account numbers.
Its suggestions are marked and aren't saved until you press **Keep**.
- If you turn on **Look up shops online**, the names of shops you paid by card (EFTPOS) are sent to OpenStreetMap, along
with your internet address, as any website visit would. Nothing else is: no people's names, transfers, notes, amounts,
dates or account numbers. What it finds is kept in `lookups.json` so each name is only sent once.
- Files are read and processed in memory. It only saves a workbook or picture when you ask it to, where you choose.
- The categories you pick are remembered in `%LOCALAPPDATA%\Flowstate\categories.json`, on your computer only. That file has
payee names (which can include people's names and account numbers), and the bank id and account number of any single
transaction you moved. It also has the names of categories you added or renamed. Whether AI suggestions are on, and which
model, is kept separately in `settings.json` in the same folder, and shops looked up online in `lookups.json`. It never has amounts, and **Forget them**
at the bottom of the window deletes your answers but keeps your categories.
- Text from the bank file (like a payee name) is always stored as plain text, so it can't run as an Excel formula.
- The `data/` folder and all `.xlsx` files are ignored by git, so real statements don't get committed by accident.

## How to run

Download `Flowstate.exe` from the [latest release](https://github.com/XxShadow-Dev-DemonxX/flowstate/releases/latest) and open it.
There's nothing to install. It isn't code-signed, so Windows may show an "unknown publisher" warning the first time: click
**More info**, then **Run anyway**.

It needs Windows 10 or 11 and Microsoft's WebView2, which most computers already have. The app tells you if it's missing.

Then:

1. In ASB internet banking, open your desired account, pick the dates, apply filters, then download and export as **CSV - Generic (Opening/Closing + Running)**. If there's more than one CSV option, choose the one that includes balances: the file has a `Balance` column and starts with an
   `Opening Balance` row. The CSV without balances works too, but its balances can be wrong if your dates end before today.
2. Drop your CSV file(s) onto the window, or click **Browse**. To try it out first, use the made-up statements in `samples/`.
3. Pick categories for the payees it asks about. **Save as Excel** and **Save diagram** are there if you want to keep a copy.

### AI suggestions (optional)

Flowstate can ask a language model to suggest categories for the payees it doesn't recognise. The model runs in
[Ollama](https://ollama.com), a free app, on your own computer, so nothing is sent over the internet.

1. Install Ollama, then download a small model by typing this in a terminal: `ollama pull llama3.2:3b` (about 2 GB).
   Smaller models are faster, especially if they fit in your graphics card's memory. `llama3.2:3b` fits in a 4 GB card;
   in testing, `gemma3:4b` got a few more right but was about three times slower on that card.
2. In Flowstate, open **Categories**, tick **Suggest categories with AI** and pick the model.
3. Click **Suggest with AI** above the payees that need a category. The first time can take a minute while the model loads.
4. Its suggestions are marked **AI guess** in the list (search for "AI guess" to see them all). Press **Keep** if it's right,
   or pick another category. **Undo** takes all of them back.

The AI only suggests a category when it says it's sure, but it can still be wrong, especially about small local shops it
can't know. Check its guesses before keeping them. It never does any sums.

#### Looking up shops online (optional)

A small model doesn't know most local shops, so it can look them up in [OpenStreetMap](https://www.openstreetmap.org)
first. Tick **Look up shops online first** in **Categories** (it asks you to agree the first time). Then **Suggest with
AI** searches OpenStreetMap for each shop you paid by card and tells the AI what kind of place it is, such as a clothes
shop or a restaurant. Hover over **AI guess** to see what was found.

- This uses the internet. The shop names, and your internet address, go to the OpenStreetMap Foundation in the UK, under
  their [usage policy](https://operations.osmfoundation.org/policies/nominatim/). Nothing else from your files is sent.
- It's a free service run by volunteers, so Flowstate looks up one shop a second, and each name only once. Saved
  lookups can be deleted with **Forget them** in **Categories**.
- It only knows places someone has mapped, and the bank often cuts names short, so many shops won't be found.
- If OpenStreetMap ever asks apps to use a different address, it can be changed in `settings.json` (`lookup` → `address`).

Shop details © OpenStreetMap contributors, available under the
[Open Database Licence](https://www.openstreetmap.org/copyright).

### Running from source

You'll need Git and Python 3.11 or newer (developed and tested on Python 3.14).

```powershell
git clone https://github.com/XxShadow-Dev-DemonxX/flowstate.git
cd flowstate
python -m venv .venv
.venv\Scripts\python -m pip install --require-hashes -r requirements.txt
.venv\Scripts\python -m flowstate
```

### Building the .exe yourself

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m PyInstaller --noconfirm Flowstate.spec
```

This makes `dist\Flowstate.exe`, a single file (about 14 MB) that runs without Python installed.

### Checking your own export files

`tools/check_format.py` describes the layout of an export (columns, date order, number formats and so on) without
printing any amounts, names or account numbers, so its output is safe to share when reporting a problem:

```powershell
.venv\Scripts\python tools\check_format.py data\your-export.csv
```

## Current Limitations

- Only **ASB everyday and savings account** CSV exports are supported. Credit cards and other banks aren't yet.
Everyday accounts have been checked against a real export, savings accounts haven't been tested yet.
- Categories come from a list of keywords, so some payees will be missed or sorted wrongly until you correct them.
- If your files cover different dates for different accounts, the "All accounts" closing balance adds up balances from
different days. The app tells you when that happens.
- Money moved between accounts you've loaded is left out of the "All accounts" totals. If you only load one of the
accounts, the transfer still counts as money in or out.
- With the older CSV that has no `Balance` column, balances are worked out backwards from the one balance in the file. The
app warns you if that balance is for a different day.
- Windows only.

## Plans

Next:

- Your own subcategories, if grouping by payee turns out not to be enough.

Later:

- Other New Zealand banks (ANZ, Westpac, BNZ, Kiwibank).
- An optional personal library that keeps your own statements over time, for long-term trends.
- Simple financial advice from a local AI model (running on your own computer).
- Choosing the workbook's columns and colours before exporting.

## Credits

The flow diagrams were inspired by [SankeyMATIC](https://sankeymatic.com) and are laid out with
[D3](https://d3js.org) (licences in `flowstate/gui/web/d3/LICENSES.txt`). The window uses
[pywebview](https://pywebview.flowrl.com). Shops looked up online come from [OpenStreetMap](https://www.openstreetmap.org/copyright)
(© OpenStreetMap contributors).

## Versions

**Version 4.0** (December 2026, current)

- Optional AI suggestions: a model running in Ollama on your own computer suggests categories for payees Flowstate doesn't
  recognise. Turn it on in **Categories**, then click **Suggest with AI**. Its guesses are marked, kept with **Keep**, and
  can all be undone.
- It's only sent payee names, payment types and the bank's notes, never amounts, and only talks to your own computer.
- Optionally, shops can be looked up in OpenStreetMap first, so the AI knows what kind of place each one is. Off unless
  you turn it on.
- More shop words are recognised, even when the bank runs them onto the name (`PARKSIDEDAIRY`) or cuts them short.

**Version 3.4** (December 2026)

- Payments to and from people are guessed from how they were paid, and marked "Guessed". **Keep** saves a guess as your answer.
- **Undo** (or Ctrl+Z) takes back moving a transaction, keeping a guess, changing categories or forgetting your answers.
- Warnings about the files fold into one line. Click it to read them all.

**Version 3.3** (December 2026)

- Clicking a category lists its biggest payees, with totals and percentages. Click a payee to see only its transactions.
- Payees show the bank's note, so a payment to an account number says who it was for.
- The diagram can be used with the keyboard, and dropping a file that's already loaded says so.

**Version 3.2** (December 2026)

- Add your own categories, for money in or money out, and rename or delete them.
- "New category" is in every category list, so you can add one while sorting a transaction.

**Version 3.1** (December 2026)

- Transactions sit beside the diagram, so clicking a band shows them straight away.
- Percentages on the diagram, and an explanation of "From balance" and "Left over".
- Money in and out for each day can be shown on the balance chart.
- The first screen explains how to get your files from ASB and what you'll see.

**Version 3: Flowstate** (December 2026)

The tool is now about seeing your money, and the Excel workbook is an optional extra.

- New window with drag & drop, replacing the one with a single Generate button that read everything in a `data` folder.
- Flow diagrams of where money came from and went, for all accounts together or each one.
- Transactions are sorted into categories, which you can correct and the app remembers.
- You choose where to save the workbook, and can save the diagram as a picture.
- Renamed from Financial Statement Generator.

**Version 2: Financial Statement Generator** (December 2026)

Still turned bank CSVs into an Excel workbook, but rebuilt to be reliable and to show more than the transactions.

- New Summary sheet with totals and charts of money in, money out and balances, plus a Daily Balances sheet.
- Several exports for the same account are merged in date order, without counting anything twice.
- Reads ASB's newer CSV that includes balances, and leaves transfers between your own accounts out of the combined totals.
- Warns you when something in a file doesn't add up, and asks before replacing a workbook.
- Amounts and dates became real Excel numbers and dates.

**Version 1** (July 2025)

A small program to automate work I help my father with. It took bank statement CSVs and formatted them into an Excel
workbook that looked like a printed bank statement, with a sheet for each one and a running balance.
