"""
Zephyr Scale CSV Upload Agent
==============================
Uploads a CSV file of test cases into Zephyr Scale (Tests) in Jira Server/DC.

Usage:
    python zephyr_upload_agent.py

Requirements:
    pip install requests pandas

Configuration:
    Edit the CONFIG section below with your Jira credentials and project details.
"""

import requests
import pandas as pd
import os
import sys
import base64
from datetime import datetime

# ─────────────────────────────────────────────
#  CONFIG — edit these values before running
# ─────────────────────────────────────────────

JIRA_BASE_URL   = os.environ.get("JIRA_BASE_URL",  "https://jira.trimble.tools")
JIRA_USERNAME   = os.environ.get("JIRA_USERNAME", "poornashree_t@trimble.com")
JIRA_PAT        = os.environ.get("JIRA_PAT",      "ODUxMTczMzE4MzUxOlV0FtPnOGOaXF1M/1rwAntWdrXE")
JIRA_AUTH_MODE  = os.environ.get("JIRA_AUTH_MODE","auto")
PROJECT_KEY     = os.environ.get("PROJECT_KEY",   "HON")
CSV_FILE_PATH   = os.environ.get("CSV_FILE_PATH", "TestCases_HON-37162.csv")
TARGET_FOLDER   = os.environ.get("TARGET_FOLDER", "/EstimationMEP/Ajit Play")

# ─────────────────────────────────────────────
#  COLUMN MAPPING
#  Map your CSV column headers → Zephyr fields
#  Keys   = your CSV column names (exactly as they appear)
#  Values = Zephyr ATM field names
# ─────────────────────────────────────────────

COLUMN_MAPPING = {
    "Test Name"                             : "name",
    "Preconditions / Setup"                 : "precondition",
    "Objective / Validations"               : "objective",
    "Test Script (Step-by-Step) - Actions"  : "step_action",
    "Expected Result"                       : "step_expected",
    "Automation"                            : "customFields:Automation",
    "Teardown"                              : "None"
}

# ─────────────────────────────────────────────
#  AGENT CODE — no need to edit below this line
# ─────────────────────────────────────────────

def print_banner():
    print("\n" + "="*55)
    print("   Zephyr Scale CSV Upload Agent")
    print("="*55)
    print(f"   Jira URL    : {JIRA_BASE_URL}")
    print(f"   Project     : {PROJECT_KEY}")
    print(f"   CSV File    : {CSV_FILE_PATH}")
    print(f"   Folder      : {TARGET_FOLDER}")
    print(f"   Started at  : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*55 + "\n")


def validate_config():
    """Check all required config values are filled in."""
    errors = []
    if JIRA_AUTH_MODE.lower() == "basic" and (not JIRA_USERNAME or len(JIRA_USERNAME) < 5):
        errors.append("JIRA_USERNAME is required for basic auth")
    if not JIRA_PAT or len(JIRA_PAT) < 10:
        errors.append("JIRA_PAT is not set")
    if not os.path.exists(CSV_FILE_PATH):
        errors.append(f"CSV file not found: {CSV_FILE_PATH}")
    if errors:
        print("❌ Configuration errors:")
        for e in errors:
            print(f"   • {e}")
        print("\nPlease edit the CONFIG section in the script and try again.")
        sys.exit(1)
    if JIRA_AUTH_MODE.lower() not in ("auto", "bearer", "basic"):
        errors.append("JIRA_AUTH_MODE must be one of: auto, bearer, basic")
    if errors:
        print("❌ Configuration errors:")
        for e in errors:
            print(f"   • {e}")
        print("\nPlease edit the CONFIG section in the script and try again.")
        sys.exit(1)
    print("✅ Configuration valid\n")


def _base_headers():
    return {
        "X-Atlassian-Token": "no-check",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }


def _build_auth_headers(auth_mode):
    headers = _base_headers()
    mode = auth_mode.lower()
    if mode == "bearer":
        headers["Authorization"] = f"Bearer {JIRA_PAT}"
    elif mode == "basic":
        token = base64.b64encode(f"{JIRA_USERNAME}:{JIRA_PAT}".encode()).decode()
        headers["Authorization"] = f"Basic {token}"
    else:
        raise ValueError(f"Unsupported auth mode: {auth_mode}")
    return headers


def resolve_auth_headers():
    """Return working auth headers. In auto mode, try bearer then basic."""
    mode = JIRA_AUTH_MODE.lower().strip()
    if mode in ("bearer", "basic"):
        return mode, _build_auth_headers(mode)

    # Auto mode: Jira Server/DC PAT commonly works with Bearer.
    return "auto", None


def test_connection():
    """Verify Jira connection and credentials."""
    print("🔗 Testing Jira connection...")
    url = f"{JIRA_BASE_URL}/rest/api/2/myself"
    selected_mode, fixed_headers = resolve_auth_headers()
    attempts = []
    if fixed_headers is not None:
        attempts.append((selected_mode, fixed_headers))
    else:
        attempts.append(("bearer", _build_auth_headers("bearer")))
        attempts.append(("basic", _build_auth_headers("basic")))

    try:
        last_response = None
        for mode, headers in attempts:
            response = requests.get(url, headers=headers, timeout=15)
            last_response = response
            if response.status_code == 200:
                user = response.json()
                print(f"✅ Connected as: {user.get('displayName', JIRA_USERNAME)} (auth: {mode})\n")
                return headers
            if response.status_code not in (401, 403):
                print(f"❌ Connection failed — status {response.status_code}")
                print(f"   Response: {response.text[:300]}")
                sys.exit(1)

        print("❌ Authentication failed for all configured auth modes")
        if last_response is not None:
            print(f"   Last status: {last_response.status_code}")
            print(f"   Response: {last_response.text[:300]}")
        print("   Tip: For Jira Server/DC PAT, set JIRA_AUTH_MODE to 'bearer'.")
        sys.exit(1)
    except requests.exceptions.ConnectionError:
        print(f"❌ Cannot reach {JIRA_BASE_URL} — check the URL and your network")
        sys.exit(1)


def load_and_preview_csv():
    """Load CSV and show a preview of columns and row count."""
    print(f"📂 Loading CSV: {CSV_FILE_PATH}")
    df = pd.read_csv(CSV_FILE_PATH)
    print(f"   Rows found  : {len(df)}")
    print(f"   Columns     : {list(df.columns)}\n")

    # Check which mapped columns exist in CSV
    print("🗂  Column mapping check:")
    valid_mappings = {}
    for csv_col, zephyr_field in COLUMN_MAPPING.items():
        if csv_col in df.columns:
            print(f"   ✅ '{csv_col}' → {zephyr_field}")
            valid_mappings[csv_col] = zephyr_field
        else:
            print(f"   ⚠️  '{csv_col}' not found in CSV — skipping")
    print()

    if "name" not in valid_mappings.values():
        print("❌ No column mapped to 'name' (test case title). Please update COLUMN_MAPPING.")
        sys.exit(1)

    return df, valid_mappings


def build_test_case_payload(header_row, all_rows, valid_mappings):
    """Convert a grouped set of CSV rows (one test case + its steps) to a Zephyr ATM payload."""
    payload = {
        "projectKey": PROJECT_KEY,
        "status": "Draft",
        "folder": TARGET_FOLDER,
    }

    step_action_col   = next((c for c, f in valid_mappings.items() if f == "step_action"),   None)
    step_expected_col = next((c for c, f in valid_mappings.items() if f == "step_expected"), None)

    # Fill top-level scalar fields and customFields from the header row
    for csv_col, zephyr_field in valid_mappings.items():
        if zephyr_field in ("None", "step_action", "step_expected"):
            continue
        value = header_row.get(csv_col, "")
        if pd.isna(value):
            continue
        value = str(value).strip()
        if not value:
            continue
        if zephyr_field.startswith("customFields:"):
            cf_name = zephyr_field.split(":", 1)[1]
            payload.setdefault("customFields", {})[cf_name] = value
        else:
            payload[zephyr_field] = value

    # Build step-by-step testScript from every row that belongs to this test case
    api_steps = []
    for step_row in all_rows:
        action   = ""
        expected = ""
        if step_action_col:
            v = step_row.get(step_action_col, "")
            if not pd.isna(v):
                action = str(v).strip()
        if step_expected_col:
            v = step_row.get(step_expected_col, "")
            if not pd.isna(v):
                expected = str(v).strip()
        if action or expected:
            api_steps.append({
                "description":    action,
                "expectedResult": expected,
                "testData":       ""
            })

    if api_steps:
        payload["testScript"] = {
            "type":  "STEP_BY_STEP",
            "steps": api_steps
        }

    return payload


def upload_test_case(payload, session):
    """POST a single test case to Zephyr ATM API."""
    url = f"{JIRA_BASE_URL}/rest/atm/1.0/testcase"
    response = session.post(url, json=payload, timeout=30)
    return response


def run_agent():
    print_banner()
    validate_config()
    auth_headers = test_connection()

    df, valid_mappings = load_and_preview_csv()

    # Setup session with auth and headers (same method as confirmed working debug test)
    session = requests.Session()
    session.headers.update(auth_headers)

    # Group CSV rows by test case: a row with a non-empty Test Name starts a new test case;
    # subsequent NaN-named rows are its steps.
    name_col = next((c for c, f in valid_mappings.items() if f == "name"), None)
    test_cases = []          # list of (header_row, [all_rows_including_header])
    current_header = None
    current_rows   = []

    for _, row in df.iterrows():
        name_val = row.get(name_col, "")
        if not pd.isna(name_val) and str(name_val).strip():
            if current_header is not None:
                test_cases.append((current_header, current_rows))
            current_header = row
            current_rows   = [row]
        else:
            if current_header is not None:
                current_rows.append(row)

    if current_header is not None:
        test_cases.append((current_header, current_rows))

    total     = len(test_cases)
    success   = 0
    failed    = 0
    failed_rows = []

    print(f"🚀 Uploading {total} test cases to Zephyr...")
    print(f"   Project : {PROJECT_KEY}")
    print(f"   Folder  : {TARGET_FOLDER}\n")

    for tc_num, (header_row, all_rows) in enumerate(test_cases, start=1):
        payload   = build_test_case_payload(header_row, all_rows, valid_mappings)
        test_name = payload.get("name", f"Test Case {tc_num}")

        response = upload_test_case(payload, session)

        if response.status_code in (200, 201):
            created = response.json()
            key = created.get("key", "N/A")
            print(f"   ✅ [{tc_num}/{total}] '{test_name}' → {key}")
            success += 1
        else:
            print(f"   ❌ [{tc_num}/{total}] '{test_name}' → Error {response.status_code}: {response.text[:80]}")
            failed += 1
            failed_rows.append({"row": tc_num, "name": test_name, "error": response.text[:200]})

    # Summary
    print("\n" + "="*55)
    print("   Upload Complete")
    print("="*55)
    print(f"   Total rows  : {total}")
    print(f"   ✅ Succeeded : {success}")
    print(f"   ❌ Failed    : {failed}")
    print(f"   Finished at : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*55)

    if failed_rows:
        print("\n⚠️  Failed rows:")
        for f in failed_rows:
            print(f"   Row {f['row']}: {f['name']}")
            print(f"   Error: {f['error']}\n")


if __name__ == "__main__":
    run_agent()
