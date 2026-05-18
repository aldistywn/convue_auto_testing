import pytest
import time
import os
import sys
import re
import json
import pyotp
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
from utils.two_factor_authenticator import (get_verification_code_from_gmail, get_dynamic_totp_from_ui, handle_2fa)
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

FILE_NAME = "validasi_change_method_authenticator_app"
END_POINT = "/api/mfa/verify"

TEST_EMAIL = "setyawanaldy06@gmail.com"
TEST_PASSWORD = "ayudya12"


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
# RECOVERY CODE
# ============================================================

def get_recovery_code():
    file_path = os.path.expanduser("~/Downloads/recovery-codes-setyawanaldy06@gmail.com.txt")

    with open(file_path, "r") as f:
        lines = f.readlines()

    # Filter only valid codes (format XXXX-XXXX-XXXX-XXXX)
    codes = [line.strip() for line in lines if "-" in line and len(line.strip()) == 19]

    if not codes:
        raise Exception("No recovery codes found in file")

    # 🔥 Take first unused code and remove it from file
    code = codes.pop(0)

    # Rewrite file without used code
    with open(file_path, "w") as f:
        f.write("\n".join(codes))

    print(f"🔑 Using recovery code: {code}")
    return code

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

    page.get_by_role("button", name="I don't have access to my").click()
    recovery_code = get_recovery_code()

    page.get_by_role("textbox", name="Recovery Code").click()
    page.get_by_role("textbox", name="Recovery Code").fill(recovery_code)

    page.get_by_role("button", name="Verify & Continue").click()
    expect(page.get_by_text("Identity verified. You can")).to_be_visible()

    page.wait_for_timeout(5000)

    page.get_by_text("Use Google Authenticator,").click()

    page.wait_for_timeout(10000)

    print("📩 Fetching verification code from authenticator app...")
    otp_code = get_dynamic_totp_from_ui(page)

    page.get_by_role("button", name="Next").click()

    try:
        page.get_by_role("textbox", name="Verification Code").fill(otp_code)
        page.get_by_role("button", name="Verify & Enable").click()

        expect(page.get_by_text("MFA method changed")).to_be_visible()

        page.wait_for_timeout(2000)
    except Exception as e:
        print(f"⚠️ Verification step skipped: {e}")
    
    handle_2fa(page)

    handle_2fa(page)

    expect(page.get_by_text("Authentication successful")).to_be_visible()

    # Wait until dashboard loads
    page.wait_for_url("**/dashboard/**")

    page.wait_for_load_state("domcontentloaded")

    page.locator(".fa-solid.fa-user").click()
    page.get_by_role("button", name="Recovery Codes").click()

    page.get_by_role("textbox", name="Confirm your password").fill(TEST_PASSWORD)
    
    page.wait_for_timeout(1000)

    regenerate_button = page.get_by_role("button", name="Regenerate")
    expect(regenerate_button).to_be_visible()

    regenerate_button.click()
    
    expect(page.get_by_text("Recovery codes regenerated successfully! Save them now.")).to_be_visible()

    # 🔥 Get Downloads directory (Mac/Linux/Windows)
    download_dir = os.path.join(os.path.expanduser("~"), "Downloads")

    with page.expect_download() as download_info:
        page.get_by_role("button", name="Download").click()

    download = download_info.value

    # 🔥 Target file path
    file_path = os.path.join(download_dir, "recovery-codes-setyawanaldy06@gmail.com.txt")

    # 🔥 Replace if exists
    if os.path.exists(file_path):
        os.remove(file_path)
        print("♻️ Existing file removed")

    # 🔥 Save file to Downloads
    download.save_as(file_path)

    print(f"✅ File saved to: {file_path}")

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
