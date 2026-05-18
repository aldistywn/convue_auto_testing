import pytest
import time
import os
import sys
import re
import base64
from googleapiclient.discovery import build
import json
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

from api_client import APIClient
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

FILE_NAME = "validasi_email_set_alarm"
END_POINT = "/api/camera/email"

TEST_EMAIL = "setyawanaldy06@gmail.com"
TEST_PASSWORD = "ayudya12"

# ============================================================
# GMAIL EMAIL FETCHER (DISPLAY EMAIL UI)
# ============================================================

def get_latest_email_html():

    token_path = os.path.join(auto_testing_dir, "token.json")

    creds = Credentials.from_authorized_user_file(token_path)
    service = build("gmail", "v1", credentials=creds)

    print("📩 Searching Gmail for report email...")

    messages = []

    for _ in range(10):
        results = service.users().messages().list(
            userId="me",
            q='subject:watchdog subject:alarm subject:aldy-01-cam newer_than:1d',
            maxResults=1
        ).execute()

        messages = results.get("messages", [])

        if messages:
            break

        print("⏳ Waiting for report email...")
        time.sleep(3)

    if not messages:
        raise Exception("Report email not found in Gmail")

    msg = service.users().messages().get(
        userId="me",
        id=messages[0]["id"],
        format="full"
    ).execute()

    payload = msg["payload"]

    # -------------------------------------------------
    # Extract email subject (title)
    # -------------------------------------------------
    subject = "(No Subject)"

    headers = payload.get("headers", [])
    for h in headers:
        if h.get("name", "").lower() == "subject":
            subject = h.get("value", "(No Subject)")
            break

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

    # Append attachment preview if exists
    attachments_html = ""
    if "parts" in payload:
        for part in payload["parts"]:
            filename = part.get("filename")
            body = part.get("body", {})
            attachment_id = body.get("attachmentId")
            mime_type = part.get("mimeType", "")
            if filename and attachment_id:
                attachments_html += f"<p>Attachment: {filename} ({mime_type})</p>"
                # For PDF preview, we could add iframe or embed if we had data, but here just list attachments.

    # -------------------------------------------------
    # Build final HTML with title and attachments
    # -------------------------------------------------

    final_html = f"""
    <div style='font-family: Arial, sans-serif; padding:20px'>
        <h1>📧 {subject}</h1>
        <hr>
        {decoded_html}
    """

    if attachments_html:
        final_html += "<hr><h2>📎 Attachments</h2>" + attachments_html

    final_html += "</div>"

    return final_html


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

    page.get_by_role("textbox", name="Email").fill(TEST_EMAIL)
    page.get_by_role("textbox", name="Password").fill(TEST_PASSWORD)

    page.locator("button[type='submit']").click()

    handle_2fa(page)

    # Wait until dashboard loads
    page.wait_for_url("**/dashboard/**")

    page.wait_for_load_state("domcontentloaded")

    page.locator("i").nth(5).click()
    page.get_by_role("link", name=" Manage Cameras").click()
    page.locator(".q-btn.q-btn-item.non-selectable.no-outline.btn-action.q-btn--unelevated.q-btn--rectangle.bg-negative").click()
    page.wait_for_timeout(5000)

    print("📨 Fetching email content from Gmail...")

    email_html = get_latest_email_html()

    print("🖥 Displaying email in Playwright browser")

    page.set_content(email_html)

    page.wait_for_timeout(5000)

# ============================================================
# TOKEN EXTRACTION
# ============================================================

def extract_token_and_cookies(page, client):

    # ===============================
    # 1️⃣ Get token from localStorage
    # ===============================
    token = page.evaluate("""
        () => {
            return window.localStorage.getItem('access_token') ||
                   window.localStorage.getItem('token');
        }
    """)

    # ===============================
    # 2️⃣ Get cookies from context
    # ===============================
    cookies = page.context.cookies()

    mfa_token = None

    for cookie in cookies:
        client.session.cookies.set(cookie["name"], cookie["value"])

        # If token not found in localStorage, try cookie
        if "token" in cookie["name"].lower() and not token:
            token = cookie["value"]
        if "mfa_trusted_token" in cookie["name"]:
            mfa_token = cookie["value"]

    # ===============================
    # 3️⃣ Logging
    # ===============================
    if token:
        print(f"✅ Token captured: {token[:10]}...")
    else:
        print("⚠️ No explicit token found. Using cookies only.")

    return token, mfa_token

# ============================================================
# REPLAY ENGINE
# ============================================================

def replay_and_validate(requests, token, mfa_token, client, test_run_id):

    total_api = len(requests)
    validated_api = 0
    last_message = None
    validation_executed = False

    print(f"\n🔥 Captured {total_api} API calls")
    print("\n🔁 Replaying Captured APIs...\n")

    for req in requests:

        api_start = time.perf_counter()

        clean_token = token.replace("Bearer ", "") if token else ""
        clean_headers = {
            "Authorization": f"Bearer {clean_token}",
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        }

        raw_body = req.get("body", "")
        final_payload = {}

        if END_POINT in req["url"] and raw_body:
            match = re.search(r'name="data"\s+(.*?)\s+---', raw_body, re.DOTALL)
            
            if match:
                # This is your target: {"email":"setyawanaldy06@gmail.com", ...}
                user_json_str = match.group(1).strip()
                
                # Reconstruct the payload exactly like your manual successful test
                final_payload = {
                    "platform": "BUILD_VERSION",
                    "version": "4.12.0",
                    "token": clean_token,
                    "mfa_trusted_token": mfa_token,
                    "data": user_json_str # Inject the extracted JSON string
                }
                print(f"✅ Successfully extracted payload")
            else:
                final_payload = raw_body
        else:
            final_payload = raw_body

        # Replay using the reconstructed dictionary
        response = client.replay_request(
            method=req["method"],
            url=req["url"],
            headers=clean_headers,
            body=final_payload
        )
    
        if "application/json" not in response.headers.get("Content-Type", ""):
            continue

        response_json = response.json()
        duration = round(time.perf_counter() - api_start, 2)
        print(f"⏱ {req['url']} -> {duration}s")
        api_name = req["url"].replace(API_BASE, "")

        try:
            result = validate_rules(req["url"], response_json)

            if result:
                validation_executed = True
                validated_api += 1

                # Capture message from the validated API
                last_message = response_json.get("message", None)

                insert_api_validation(
                    test_run_id,
                    api_name,
                    "PASS",
                    response_json.get('message', ''),
                    response_json,
                    duration
                )
            else:
                insert_api_validation(
                    test_run_id,
                    api_name,
                    "SKIPPED",
                    None,
                    None,
                    duration
                )

        except Exception as e:
            insert_api_validation(
                test_run_id,
                api_name,
                "FAIL",
                str(e),
                None,
                duration
            )
            raise


    if not validation_executed:
        print("⚠️ No API use on this action")

    return total_api, validated_api, last_message


# ============================================================
# MAIN TEST
# ============================================================

def test_ui_capture_and_auto_api_replay(page: Page, api_client, request):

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

    def handle_request(request):

        if request.url.startswith(API_BASE) and "/api/" in request.url:

            captured_requests.append({
                "method": request.method,
                "url": request.url,
                "headers": dict(request.headers),
                "body": request.post_data
            })

    page.on("request", handle_request)

    try:

        perform_ui(page)

        page.wait_for_timeout(2000)

        token, mfa_token = extract_token_and_cookies(page, api_client)

        total_api, validated_api, pesan_server = replay_and_validate(
            captured_requests,
            token,
            mfa_token,
            api_client,
            test_run_id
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