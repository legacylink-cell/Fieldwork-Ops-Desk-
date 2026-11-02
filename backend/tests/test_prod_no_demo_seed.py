"""Production startup never creates demo or seed data; an old Halden record is only disabled, then removable via Delete client."""
import json
import os
import secrets
import subprocess
import sys


def test_production_startup_creates_no_demo_data():
    env = {**os.environ, "APP_ENV": "production", "DB_NAME": f"fw_prodseed_test_{secrets.token_hex(4)}"}
    p = subprocess.run([sys.executable, "/app/backend/tests/prod_seed_check.py"], env=env, capture_output=True, text=True, timeout=120)
    line = next((ln for ln in p.stdout.splitlines() if ln.startswith("RESULT ")), None)
    assert line, p.stdout[-2000:] + p.stderr[-2000:]
    r = json.loads(line[7:])
    assert r["created_demo_users"] == []
    assert r["new_automations"] == 0 and r["new_invoices"] == 0 and r["demo_leads"] == 0 and r["chatbots"] == 0
    assert r["halden_exists"] and r["halden_disabled"] and r["old_records_kept"]
    assert r["admin_list_disabled"]
    assert r["delete_ok"] and r["gone_after_delete"] and r["in_trash"]
