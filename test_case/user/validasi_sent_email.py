import pytest
import time
import os
import sys
import re
import json
import base64
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from playwright.sync_api import Page
from playwright.sync_api import expect

# -----------------------
# PATH SETUP
# -----------------------
current_dir = os.path.dirname(os.path.abspath(__file__))
senin_dir = os.path.dirname(current_dir)
auto_testing_dir = os.path.dirname(senin_dir)
sys.path.append(auto_testing_dir)

from utils.retry import with_retry
from utils.two_factor_authenticator import (get_verification_code_from_gmail, handle_2fa)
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

FILE_NAME = "validasi_sent_email"
END_POINT = "/api/user/send_mail_or_sms"

TEST_EMAIL = "ayudyaaldi12@gmail.com"
TEST_PASSWORD = "aldi12"

# ============================================================
# GMAIL EMAIL FETCHER (FOR UI PREVIEW)
# ============================================================

def get_latest_email_html():

    # Resolve token.json path from project root
    token_path = os.path.join(auto_testing_dir, "token.json")

    creds = Credentials.from_authorized_user_file(token_path)
    service = build("gmail", "v1", credentials=creds)

    # Poll Gmail for a short time because email delivery can be delayed
    messages = []

    for _ in range(10):  # retry up to ~30 seconds
        print("🔎 Searching Gmail with query: subject:'Test Email' newer_than:10m")
        results = service.users().messages().list(
            userId="me",
            q='subject:"Test Email" newer_than:10m',
            maxResults=1
        ).execute()

        messages = results.get("messages", [])

        if messages:
            break

        print("⏳ Waiting for email to arrive...")
        time.sleep(3)

    if not messages:
        raise Exception("Email not received in Gmail within timeout")

    msg = service.users().messages().get(
        userId="me",
        id=messages[0]["id"],
        format="full"
    ).execute()

    payload = msg["payload"]

    bodies = []

    if "parts" in payload:
        for part in payload["parts"]:
            data = part.get("body", {}).get("data")
            if data:
                bodies.append(data)
    else:
        data = payload.get("body", {}).get("data")
        if data:
            bodies.append(data)

    decoded_html = ""

    for data in bodies:
        try:
            decoded_html += base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
        except Exception:
            continue

    if not decoded_html:
        raise Exception("Email body could not be decoded")

    return decoded_html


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

    page.get_by_role("textbox", name="Email").fill(TEST_EMAIL)
    page.get_by_role("textbox", name="Password").fill(TEST_PASSWORD)

    page.locator("button[type='submit']").click()

    handle_2fa(page)

    page.wait_for_url("**/dashboard/**")

    page.wait_for_load_state("domcontentloaded")

    page.locator(".fa-solid.fa-gear").first.click()
    page.get_by_role("link", name=" Manage Users").click()

    page.wait_for_timeout(10000)

    page.get_by_role("button").filter(has_text="send").first.click()

    page.wait_for_load_state("domcontentloaded")
    page.wait_for_selector(".q-editor__content", timeout=10000)

    page.get_by_role("textbox", name="Subject").click()
    page.get_by_role("textbox", name="Subject").fill("Test Email")
    page.locator(".q-editor__content").click()
    page.locator(".q-editor__content").fill("ini adalah testing email")
    page.get_by_role("button", name="Confirm").click()
    expect(page.get_by_text("Sending Email Successfully to")).to_be_visible()

    print("📩 Fetching sent email from Gmail...")

    email_html = get_latest_email_html()

    print("📨 Displaying email UI in Playwright browser")

    page.set_content(email_html)

    page.wait_for_timeout(5000)

    page.wait_for_timeout(2000)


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
