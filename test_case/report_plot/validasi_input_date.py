import pytest
import time
import os
import sys
import re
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
from utils.cross_validation import (cross_validate_ui_api)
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

FILE_NAME = "validasi_input_date"
END_POINT1 = "/api/report/update"
END_POINT2 = "/api/report/fetch_by_id"

TEST_EMAIL = "setyawanaldy06@gmail.com"
TEST_PASSWORD = "ayudya12"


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

    if END_POINT1 in url:
        assert response_json.get("status_code") == 200
        assert "data" in response_json

        data = response_json["data"]

        print("✅ User Update Validation Passed")
        return True
    
    if END_POINT2 in url:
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

    page.locator(".fa-solid.fa-file-contract").first.click()
    page.get_by_role("link", name=" Report Plots").click()

    page.get_by_role("button").filter(has_text="edit").nth(3).click()

    page.wait_for_timeout(2000)

    page.get_by_role("searchbox", name="Select Schedule").click()
    schedule_dropdown = page.locator(".q-menu:visible").last
    expect(schedule_dropdown).to_be_visible()
    schedule_dropdown.get_by_text("Monthly On", exact=False).first.click()

    page.get_by_role("textbox", name="Date", exact=True).fill("32")

    page.get_by_role("textbox", name="Time").fill("13:45")

    page.wait_for_timeout(2000)

    page.get_by_role("textbox", name="Date", exact=True).click()
    page.get_by_role("textbox", name="Date", exact=True).fill("31")

    page.wait_for_timeout(2000)

    page.get_by_role("button", name="   Update").click()
    
    expect(page.get_by_text("Success, update data report.")).to_be_visible()

    page.get_by_role("button").filter(has_text="edit").nth(3).click()

    page.wait_for_timeout(2000)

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

def replay_and_validate(requests, token, mfa_token, client, test_run_id, page):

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

        if END_POINT1 in req["url"] or END_POINT2 in req["url"] and raw_body:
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

                # 🔥 Cross Validation ONLY for LIST API (avoid bool data error)
                if END_POINT2 in req["url"]:
                  cross_validate_ui_api(
                    page,
                    response_json,
                    page.get_by_role("textbox", name="Date", exact=True),
                    ["data", "schedule_param", "date"]
                )
                  cross_validate_ui_api(
                    page,
                    response_json,
                    page.get_by_role("textbox", name="Time"),
                    ["data", "schedule_param", "time"]
                )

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
            test_run_id,
            page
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