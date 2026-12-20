# Stockroom

**Know what's on hand. Know what changed.** Stockroom is a development-stage
inventory and purchasing app built with FastAPI and THESAGRA.

<p align="center">
  <a href="stockroom/static/media/inventory-check.mp4">
    <img src="stockroom/static/media/poster-inventory.jpg" alt="Play Stockroom's inventory story" width="900">
  </a>
  <br>
  <a href="stockroom/static/media/inventory-check.mp4">▶ Watch the inventory story</a>
</p>

The [live product page](https://stockroom-production-ac27cb95.up.railway.app/landingpage)
follows an item from stock count to delivery. Scroll through the story, use the
chapter timeline, explore the feature tabs, and open the FAQ. It uses real
Stockroom screens and locally hosted video footage; the scenario and inventory
data are staged.

## What it does

- Keep a searchable product catalog with SKUs, barcodes, suppliers, and reorder
  points.
- Record stock counts separately from reasoned, attributable adjustments.
- Create supplier purchase orders and update stock when deliveries are received.
- Review inventory movements, orders, and workspace activity.
- Invite teammates and manage workspace roles.

## Run locally

Requires Python 3.11+ and the
[THESAGRA project](https://github.com/AdityaShinde-git/THESAGRA-) checked out
beside this repository.

```powershell
python -m pip install -e ..\THESAGRA
python -m pip install -e .
python -m stockroom
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) for the local app or
[http://127.0.0.1:8000/landingpage](http://127.0.0.1:8000/landingpage) for its
local product story. The hosted story is at
[stockroom-production-ac27cb95.up.railway.app/landingpage](https://stockroom-production-ac27cb95.up.railway.app/landingpage).
Interactive API docs are at `/docs`.

On first run, Stockroom creates `stockroom.db` in the current directory. Set
`THESAGRA_DB_PATH` to use a different local database file.

## First-time setup

There is no default account. Before the first run, create a one-time bootstrap
key of at least 20 characters:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set it as `STOCKROOM_BOOTSTRAP_TOKEN`, start Stockroom, and use the setup screen
to create the first owner. Bootstrap closes after an owner is created. For
HTTPS deployments, set `STOCKROOM_COOKIE_SECURE=true` when TLS terminates before
the app.

<details>
<summary>Optional: connect to a remote THESAGRA server</summary>

Set these variables on the Stockroom service:

```text
THESAGRA_HOST=<private server hostname>
THESAGRA_PORT=5439
THESAGRA_DATABASE=stockroom
THESAGRA_APP_USERNAME=stockroom_app
THESAGRA_APP_PASSWORD=<app-user secret>
```

Create a restricted database user with `CONNECT`, `READ`, `WRITE`, and the
permissions needed for Stockroom to create tables. Keep its password in your
hosting provider's secrets. `THESAGRA_URL` can be used instead of the separate
host settings; set `THESAGRA_TLS=true` if the server requires TLS.

</details>

## Development

Run the tests from the repository root:

```powershell
python -m pytest
```

## Add a large construction demo dataset

To add clearly labeled cafe products to the live app, run this from the
repository root. In Windows PowerShell:

```powershell
python scripts\seed_demo.py
```

In a Linux shell:

```sh
python3 scripts/seed_demo.py
```

In the Railway shell, first confirm the deployed revision contains the script:

```sh
ls -l /app/scripts/seed_demo.py
```

The Railway shell may not put Python on `PATH`. Use the interpreter running the
app:

```sh
readlink -f /proc/1/exe
```

If this prints a Python interpreter path, run:

```sh
"$(readlink -f /proc/1/exe)" /app/scripts/seed_demo.py
```

If PID 1 is not Python, find the app process with
`ps -eo pid,args | grep -E '[u]vicorn|[p]ython'`, then use
`readlink -f /proc/<PID>/exe` with its PID.

If the `ls` command says the script does not exist, deploy the repository
revision containing `scripts/seed_demo.py` first.

The script signs into the live Stockroom site using your account, shows the
workspaces you can access, and previews the sample data before making changes.
Choose your intended workspace and type `ADD DEMO DATA` to continue. The large
dataset adds up to 25 categories, 20 suppliers, 250 construction products,
100 sales orders, and 25 purchase orders. Ten purchase orders are received,
five are partially received, and ten remain open. Sales orders deduct inventory
through Stockroom's normal workflow.

All sample records are visibly labeled `Demo` or `DEMO`; no existing records
are deleted, and demo stock quantities are not reset on reruns. Rerunning the
same script version avoids duplicate seeded orders. Transactions use the
current time, not invented historical dates. Your password is requested
securely and is not saved. This is staged sample data, not verified stock or
real supplier/customer information.

Before manually migrating a local database, stop Stockroom and run:

```powershell
python -m stockroom.migrate --database .\stockroom.db
```

The migration creates a timestamped backup beside the database. Keep it until
you have verified the migrated data.

## Current limitations

Stockroom and THESAGRA are experimental and are not ready for warehouse-critical
or production multi-tenant use. Multi-process database isolation, crash
recovery, and backup/restore behavior are not production-grade. Email delivery,
password reset, distributed rate limiting, warehouse access controls, and
several advanced inventory workflows are unfinished. India GST support is not
implemented.

The film uses licensed Mixkit footage; see the
[Mixkit Free Stock Video License](https://mixkit.co/license/#videoFree).
