"""Remove test/demo data. Dry run by default; pass --apply to delete. Idempotent.

  python scripts/prod_cleanup.py            # dry run: counts only
  python scripts/prod_cleanup.py --apply    # delete
  python scripts/prod_cleanup.py --apply --all-pre-launch   # also wipe every lead, report, log and checkout record
                                                            # (keeps catalog, sample report, owner admin). Only before real customers exist.
Admins can run the default mode from Admin > Production cleanup when APP_ENV=production or ALLOW_PROD_CLEANUP=true.
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
load_dotenv(Path(__file__).resolve().parent.parent / ".env")
from cleanup import run  # noqa: E402

if __name__ == "__main__":
    apply, everything = "--apply" in sys.argv, "--all-pre-launch" in sys.argv
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    r = run(db, apply, everything)
    print(f"Database: {os.environ['DB_NAME']}  mode: {'APPLY' if apply else 'DRY RUN'}{' (all pre-launch data)' if everything else ''}")
    print(f"Test/demo users e.g.: {', '.join(r['examples'])}")
    for c, n in r["counts"].items():
        print(f"  {c:24} {n}")
    print(f"Total documents {'deleted' if apply else 'to delete'}: {r['total']}")
    print(f"Kept: {r['kept']}")
