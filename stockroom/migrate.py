import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil

from .store import InventoryStore


def create_local_backup(database_path):
    database = Path(database_path).resolve()
    if not database.is_file():
        return None

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup_directory = database.parent / f"{database.stem}-backup-{timestamp}"
    backup_directory.mkdir()
    shutil.copy2(database, backup_directory / database.name)

    wal_path = database.with_suffix(".wal")
    if wal_path.is_file():
        shutil.copy2(wal_path, backup_directory / wal_path.name)
    return backup_directory


def main():
    parser = argparse.ArgumentParser(
        description="Back up and migrate a local Stockroom THESAGRA database."
    )
    parser.add_argument(
        "--database",
        default=os.environ.get("THESAGRA_DB_PATH", "stockroom.db"),
        help="Path to the local THESAGRA database file.",
    )
    args = parser.parse_args()
    database_path = Path(args.database).resolve()
    backup_directory = create_local_backup(database_path)

    store = InventoryStore(database_path)
    try:
        products = store.list_products()
        orders = store.list_orders()
        organization_count = store._execute(
            "SELECT COUNT(*) FROM organizations;"
        ).rows[0][0]
        variant_count = store._execute(
            "SELECT COUNT(*) FROM product_variants;"
        ).rows[0][0]
        mismatches = store.reconcile_inventory()
        if mismatches:
            raise RuntimeError(
                f"Inventory reconciliation failed for {len(mismatches)} "
                f"balance bucket(s): {mismatches[:5]}"
            )
        print(f"Database migrated: {database_path}")
        if backup_directory:
            print(f"Backup created: {backup_directory}")
        print(
            f"Organizations: {organization_count}; "
            f"products: {len(products)}; variants: {variant_count}; "
            f"orders: {len(orders)}; inventory reconciliation: clean"
        )
    finally:
        store.close()


if __name__ == "__main__":
    main()
