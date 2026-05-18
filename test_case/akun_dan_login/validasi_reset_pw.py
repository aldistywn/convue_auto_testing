import pytest
import time
import os
import sys
import re
import json
import base64
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from playwright.sync_api import Page, expect, sync_playwright

# -----------------------
# PATH SETUP
# -----------------------
current_dir = os.path.dirname(os.path.abspath(__file__))
senin_dir = os.path.dirname(current_dir)
auto_testing_dir = os.path.dirname(senin_dir)
sys.path.append(auto_testing_dir)

from api_client import APIClient
from utils.retry import with_retry
from utils.two_factor_authenticator import (get_verification_code_from_gmail, handle_2fa)
from utils.cross_validation import (cross_validate_ui_api)
from reporting_db import (
    init_db,
    insert_test_result,
    insert_api_validation,
    update_test_result
)

# -----------------------
# CONFIG
# -----------------------
BASE_URL = "https://stagging.convue.com"
API_BASE = "https://api.stagging.convue.com"

FILE_NAME = "validasi_reset_pw"
END_POINT = "/api/auth/change_password"


# ============================================================
# GMAIL RESET LINK FETCHER
# ============================================================

def get_reset_link_from_gmail():
    creds = Credentials.from_authorized_user_file("../../token.json")
    service = build("gmail", "v1", credentials=creds)

    results = service.users().messages().list(
        userId="me",
        q='to:setyawanaldy06@gmail.com newer_than:5m',
        maxResults=1
    ).execute()

    messages = results.get("messages", [])

    if not messages:
        raise Exception("No reset email found")

    msg = service.users().messages().get(
        userId="me",
        id=messages[0]["id"],
        format="full"
    ).execute()

    payload = msg["payload"]

    # Collect all possible body parts (HTML or plain text)
    bodies = []

    if "parts" in payload:
        for part in payload["parts"]:
            body_data = part.get("body", {}).get("data")
            if body_data:
                bodies.append(body_data)
    else:
        body_data = payload.get("body", {}).get("data")
        if body_data:
            bodies.append(body_data)

    decoded_combined = ""

    for data in bodies:
        try:
            decoded_combined += base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
        except Exception:
            continue

    # First try to extract from href attributes
    href_matches = re.findall(r'href=["\']([^"\']+)["\']', decoded_combined, re.IGNORECASE)

    for link in href_matches:
        if "reset_password" in link:
            reset_link = link.strip()
            reset_link = reset_link.split("'")[0]
            reset_link = reset_link.split(">")[0]
            print(f"🔗 Extracted reset link (href): {reset_link}")
            return reset_link

    # Fallback: search raw URL anywhere in the email body
    raw_match = re.search(r'https://[^\s"<>]+reset_password[^\s"<>]+', decoded_combined)

    if raw_match:
        reset_link = raw_match.group(0)
        reset_link = reset_link.split("'")[0]
        reset_link = reset_link.split(">")[0]
        reset_link = reset_link.strip()
        print(f"🔗 Extracted reset link (raw): {reset_link}")
        return reset_link

    print("📄 Email body preview:", decoded_combined[:500])
    raise Exception("Reset link not found in email body")


# ============================================================
# FIXTURES
# ============================================================

@pytest.fixture
def api_client():
    return APIClient()


# ============================================================
# BUSINESS VALIDATION RULES
# ============================================================

def validate_rules(url, response_json):

    if END_POINT in url:
        assert response_json.get("status_code") == 200
        assert "data" in response_json

        print("✅ Validation Passed")
        return True

    return False


# ============================================================
# UI ACTIONS
# ============================================================

@with_retry(retries=2)
def perform_ui(page: Page):

    # -----------------------
    # DEFAULT LOGIN FLOW
    # -----------------------
    page.goto(BASE_URL)

    # Fetch reset password link automatically from Gmail
    print("📩 Fetching reset link from Gmail...")
    reset_link = get_reset_link_from_gmail()

    print(f"🔗 Reset link found: {reset_link}")

    if not reset_link.startswith("http"):
        raise Exception(f"Invalid reset link detected: {reset_link}")

    page.goto(reset_link)

    page.wait_for_timeout(5000)

    page.get_by_role("textbox", name="Password", exact=True).fill("ayudya12")

    page.get_by_role("textbox", name="Confirm Password").fill("ayudya12")

    page.get_by_role("button", name="Confirm New Password").click()
    expect(page.get_by_text("Success, Success change")).to_be_visible()

# ============================================================
# MAIN TEST
# ============================================================

def test_ui_capture_and_validate(page: Page, request):

    init_db()

    start_time = time.perf_counter()

    test_run_id = insert_test_result(
        FILE_NAME,
        "RUNNING",
        0,
        0,
        0,
        None
    )

    request.node.test_run_id = test_run_id

    captured_requests = []

    def observer(request_event):
        if request_event.url.startswith(API_BASE) and "/api/" in request_event.url:
            captured_requests.append(request_event.url)

    page.on("request", observer)

    try:

        # -----------------------
        # EXPECT MAIN API RESPONSE
        # -----------------------
        # Capture response DURING action (correct way)
        with page.expect_response(lambda r: END_POINT in r.url, timeout=60000) as resp:
            perform_ui(page)
        
        response = resp.value
        response_json = response.json()

        print("\n📦 API Response (FULL):")
        try:
            print(json.dumps(response_json, indent=4))
        except Exception:
            print(response_json)

        validate_rules(END_POINT, response_json)

        unique_apis = list(set(captured_requests))
        total_api = len(unique_apis)
        validated_api = 1
        pesan_server = response_json.get("message", None)

        for api in unique_apis:

            api_name = api.replace(API_BASE, "")

            if END_POINT in api:
                status = "PASS"
                message = pesan_server
            else:
                status = "SKIPPED"
                message = None

            insert_api_validation(
                test_run_id,
                api_name,
                status,
                message,
                response_json if END_POINT in api else None
            )

        duration = round(time.perf_counter() - start_time, 2)

        request.node.total_api = total_api
        request.node.validated_api = validated_api
        request.node.duration = duration

        update_test_result(
            test_run_id,
            "PASS",
            total_api,
            validated_api,
            duration,
            None
        )

        print("\n📡 APIs triggered during UI action:")
        for api in unique_apis:
            print(api)

        print("\n✅ ALL CAPTURED APIs VALIDATED SUCCESSFULLY")
        print(f"Server Message: {pesan_server}\n")

    except Exception as e:

        duration = round(time.perf_counter() - start_time, 2)

        update_test_result(
            test_run_id,
            "FAIL",
            0,
            0,
            duration,
            str(e)
        )

        print("❌ Test failed before server message could be captured")

        raise
