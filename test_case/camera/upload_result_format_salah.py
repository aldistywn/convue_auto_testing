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
from utils.two_factor_authenticator import (get_verification_code_from_gmail, handle_2fa)
from utils.cross_validation import (cross_validate_by_path, cross_validate_ui_api)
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

FILE_NAME = "upload_result_format_salah"
END_POINT1 = "/api/camera/upload_camera_result"
END_POINT2 = "/api/" if "" else ""

TEST_EMAIL = "setyawanaldy06@gmail.com"
TEST_PASSWORD = "ayudya12"


# ============================================================
# BUSINESS VALIDATION RULES
# ============================================================

def validate_rules(url, response_json):

    if END_POINT1 in url or (END_POINT2 and END_POINT2 in url):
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
    
    page.locator("i").nth(5).click()
    page.get_by_role("link", name=" Manage Cameras").click()

    page.locator(".q-btn.q-btn-item.non-selectable.no-outline.btn-action").first.click()

    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(7000)

    file_path = os.path.expanduser("~/Desktop/Screenshot 2026-02-26 at 15.53.05.png")

    # Upload file
    page.get_by_role("button", name="Upload Result").set_input_files(file_path)

    page.wait_for_timeout(2000)

    page.get_by_role("button", name="   Upload").click()
    expect(page.get_by_role("cell", name="Invalid file name")).to_be_visible(timeout = 50000)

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
        responses = []

        def response_observer(response):
            if response.url.startswith(API_BASE):
                responses.append(response)

        page.on("response", response_observer)
        perform_ui(page)

        matched_responses = [
            res for res in responses
            if END_POINT1 in res.url or (END_POINT2 and END_POINT2 in res.url)
        ]
        if not matched_responses:
            raise Exception("Configured API endpoint was not captured from UI flow.")

        preferred = [res for res in matched_responses if END_POINT2 and END_POINT2 in res.url]
        response = preferred[-1] if preferred else matched_responses[-1]
        response_json = response.json()

        print("\n📦 API Response (FULL):")
        try:
            print(json.dumps(response_json, indent=4))
        except Exception:
            print(response_json)

        validate_rules(response.url, response_json)

        cv_results = []
        if END_POINT1 in response.url:
            # 🔥 Cross Validation (UI vs API)
            if "cv_results" not in locals():
                cv_results = []
            try:
                cross_validate_by_path(
                    page,
                    response_json,
                    page.get_by_role("cell", name="Invalid file name"),
                    api_path="data.detail[].message",
                    filters={}
                )
                cv_results.append("✅ PASS | api_path=data.detail[].message | filters={}")
            except Exception as cv_error:
                cv_results.append(f"❌ FAIL | api_path=data.detail[].message | error={cv_error}")
                raise

            # 🔥 Cross Validation (UI vs API)
            if "cv_results" not in locals():
                cv_results = []
            try:
                cross_validate_by_path(
                    page,
                    response_json,
                    page.get_by_role("cell", name="Screenshot 2026-02-26 at 15.53.05.png"),
                    api_path="data.detail[].image_name",
                    filters={}
                )
                cv_results.append("✅ PASS | api_path=data.detail[].image_name | filters={}")
            except Exception as cv_error:
                cv_results.append(f"❌ FAIL | api_path=data.detail[].image_name | error={cv_error}")
                raise
        cv_summary = "\n".join(cv_results).strip()

        unique_apis = list(set(captured_requests))
        total_api = len(unique_apis)
        validated_api = sum(
            1 for api in unique_apis
            if END_POINT1 in api or (END_POINT2 and END_POINT2 in api)
        )
        pesan_server = response_json.get("message", None)
        cv_message = response_json.get("message", "") or ""
        if cv_summary:
            cv_message = f"{cv_message}\n{cv_summary}".strip()

        for api in unique_apis:

            api_name = api.replace(API_BASE, "")

            if END_POINT1 in api or (END_POINT2 and END_POINT2 in api):
                status = "PASS"
                message = cv_message
            else:
                status = "SKIPPED"
                message = None

            insert_api_validation(
                test_run_id,
                api_name,
                status,
                message,
                response_json if (END_POINT1 in api or (END_POINT2 and END_POINT2 in api)) else None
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
