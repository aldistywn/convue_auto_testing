import pytest
import time
import os
import sys
import re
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

FILE_NAME = "reset_pw_user"
END_POINT = "/api/user/reset_password_by_user_acc_id"

TEST_EMAIL = "ayudyaaldi12@gmail.com"
TEST_PASSWORD = "aldi12"

# ============================================================
# GMAIL EMAIL FETCHER
# ============================================================

def get_latest_email_html():

    token_path = os.path.join(auto_testing_dir, "token.json")

    creds = Credentials.from_authorized_user_file(token_path)
    service = build("gmail", "v1", credentials=creds)

    # Poll Gmail until the reset password email arrives
    messages = []

    for _ in range(10):  # wait up to ~30 seconds
        results = service.users().messages().list(
            userId="me",
            q='subject:"Password" newer_than:10m',
            maxResults=1
        ).execute()

        messages = results.get("messages", [])

        if messages:
            break

        print("⏳ Waiting for reset email...")
        time.sleep(3)

    if not messages:
        raise Exception("Reset password email not found in Gmail")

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

    return decoded_html


# ============================================================
# EXTRACT PASSWORD FROM EMAIL
# ============================================================

def extract_password_from_email(email_html):

    # try to find password pattern in email
    match = re.search(r"password[:\s]*([A-Za-z0-9@#$%^&*!]+)", email_html, re.IGNORECASE)

    if match:
        return match.group(1)

    # fallback: look for strong random string
    match = re.search(r"[A-Za-z0-9@#$%^&*!]{8,}", email_html)

    if match:
        return match.group(0)

    print("📄 Email body preview:", email_html[:200])
    raise Exception("Password not found in email — check if this is the reset email")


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

    page.locator(".fa-solid.fa-gear").first.click()
    page.get_by_role("link", name=" Manage Users").click()

    page.wait_for_timeout(10000)

    page.locator(".q-btn.q-btn-item.non-selectable.no-outline.btn-action.q-btn--unelevated.q-btn--rectangle.bg-primary").first.click()
    page.get_by_role("button", name="Confirm").click()

    expect(page.get_by_text("Password Successfully Reset,")).to_be_visible()

    # Removed logout block as per instructions

    print("📩 Fetching reset email from Gmail...")

    email_html = get_latest_email_html()

    print("📨 Displaying email UI in Playwright browser")

    page.set_content(email_html)

    page.wait_for_timeout(4000)

    new_password = extract_password_from_email(email_html)

    print(f"🔑 New password extracted: {new_password}")

    # -------------------------------------------------
    # Open a new browser window (new context) for login
    # -------------------------------------------------
    print("🪟 Opening new browser window for second login...")

    browser = page.context.browser
    new_context = browser.new_context()
    new_page = new_context.new_page()

    new_page.goto(BASE_URL)

    new_page.get_by_role("textbox", name="Email").fill("setyawanaldy06@gmail.com")
    new_page.get_by_role("textbox", name="Password").fill(new_password)

    # toggle password visibility if the icon exists (safe click)
    try:
        new_page.get_by_text("visibility_off").click(timeout=2000)
    except:
        pass

    page.wait_for_timeout(4000)

    new_page.locator("button[type='submit']").click()

    # verify login success in the new window
    new_page.wait_for_url("**/dashboard/**")

    page.wait_for_load_state("domcontentloaded")
    
    print("✅ Login with new password successful (new browser window)")

    # continue actions using the new page
    page = new_page

    page.locator(".fa-solid.fa-user").click()
    page.get_by_role("link", name="View Profile").click()

    page.wait_for_url("**/change_profile")

    # Change password
    page.get_by_role("textbox", name="Current Password").fill(new_password)
    page.get_by_role("textbox", name="New Password").fill("ayudya12")

    page.get_by_role("button", name="Change").click()

    expect(page.get_by_text("Success, Success change password.")).to_be_visible()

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
        raise Exception("API WAS NOT DETECTED OR VALIDATED!")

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