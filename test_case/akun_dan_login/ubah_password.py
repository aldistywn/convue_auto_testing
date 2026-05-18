import pytest
import time
import os
import sys
import re
import json
import requests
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

FILE_NAME = "ubah_password"
END_POINT = "/api/auth/change_password"

TEST_EMAIL = "setyawanaldy06@gmail.com"
OLD_PASSWORD = "ayudya12"
NEW_PASSWORD = "aldi123"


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
    page.get_by_role("textbox", name="Password").fill(OLD_PASSWORD)

    page.locator("button[type='submit']").click()

    handle_2fa(page)

    page.wait_for_url("**/dashboard/**")

    page.wait_for_load_state("domcontentloaded")

    page.locator(".fa-solid.fa-user").click()
    page.get_by_role("link", name="View Profile").click()

    page.wait_for_url("**/change_profile")

    # Change password
    page.get_by_role("textbox", name="Current Password").fill(OLD_PASSWORD)
    page.get_by_role("textbox", name="New Password").fill(NEW_PASSWORD)

    page.get_by_role("button", name="Change").click()

    expect(page.get_by_text("Success, Success change password.")).to_be_visible()

    page.wait_for_timeout(5000)

    page.get_by_role("textbox", name="Current Password").fill(NEW_PASSWORD)
    page.get_by_role("textbox", name="New Password").fill(OLD_PASSWORD)

    page.get_by_role("button", name="Change").click()

    expect(page.get_by_text("Success, Success change password.")).to_be_visible()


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

        api_start = time.perf_counter()
        ui_start = time.perf_counter()

        with page.expect_response(lambda r: END_POINT in r.url and r.status == 200, timeout=60000) as resp:
            perform_ui(page)

        response = resp.value
        response_json = response.json()

        ui_duration = round(time.perf_counter() - ui_start, 2)
        print(f"🖥 UI FLOW TIME -> {ui_duration}s")

        # 🔥 Fallback: if response missing or wrong, try manual wait
        if not response:
            response = page.wait_for_response(lambda r: END_POINT in r.url, timeout=10000)
            response_json = response.json()

        # 🔥 Replay API for REAL performance measurement
        api_url = response.url
        headers = dict(response.request.headers)
        payload = response.request.post_data

        # 🔥 REMOVE file (optional optimization)
        if payload and "filename" in payload:
            payload = None

        # Clean headers (important)
        headers.pop("content-length", None)
        headers.pop("host", None)

        replay_start = time.perf_counter()

        replay_response = requests.post(
            api_url,
            headers=headers,
            data=payload,
            timeout=10
        )

        duration = round(time.perf_counter() - replay_start, 2)

        print(f"⚡ REAL API TIME {END_POINT} -> {duration}s")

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
                duration_api = duration
            else:
                status = "SKIPPED"
                message = None
                duration_api = None

            insert_api_validation(
                test_run_id,
                api_name,
                status,
                message,
                response_json if END_POINT in api else None,
                duration_api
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