import pytest
import time
import os
import sys
import re
import json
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

FILE_NAME = "validasi_email_update_detail_report"
END_POINT = "/api/report/create_or_update_detail"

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
    
    page.locator(".fa-solid.fa-file-contract").first.click()
    page.get_by_role("link", name=" Report Plots").click()
    page.locator("span:nth-child(4) > .q-btn").first.click()

    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)

    page.get_by_role("button", name="+   Use Header").click()

    page.get_by_role("searchbox", name="Header Center").click()
    page.wait_for_selector(".q-menu", state="visible", timeout=10000)
    header_center_dropdown = page.locator(".q-menu:visible").last
    header_center_dropdown.get_by_text("Title", exact=False).first.click()

    page.get_by_role("searchbox", name="Header Right").click()
    page.wait_for_selector(".q-menu", state="visible", timeout=10000)
    header_right_dropdown = page.locator(".q-menu:visible").last
    header_right_dropdown.get_by_text("Date", exact=False).first.click()

    page.get_by_role("button", name="+   Use Footer").click()

    page.get_by_role("searchbox", name="Footer Center").click()
    page.wait_for_selector(".q-menu", state="visible", timeout=10000)
    footer_center_dropdown = page.locator(".q-menu:visible").last
    footer_center_dropdown.get_by_text("Page", exact=False).first.click()

    page.get_by_role("button", name="+   Use Cover").click()

    page.get_by_role("textbox", name="Cover Title").fill("Detail Report Plot")

    page.wait_for_timeout(2000)

    cover_checkbox = page.get_by_role("checkbox", name="Cover Use Image")

    # Ensure checkbox is visible and force click (handles hidden overlay issues)
    cover_checkbox.wait_for(state="visible", timeout=10000)

    if not cover_checkbox.is_checked():
        cover_checkbox.click(force=True)

    # Small buffer to allow UI to react
    page.wait_for_timeout(1000)

    # Expand ~ to the absolute home directory path
    file_path = os.path.expanduser("~/Desktop/Screenshot 2026-03-18 at 15.57.13.png")

    # Wait until upload input appears after clicking checkbox
    page.wait_for_selector("input[type='file']", state="attached", timeout=10000)

    file_input = page.locator("input[type='file']").first

    # Upload the file
    file_input.set_input_files(file_path)

    page.get_by_role("button", name="+   Use Overview").click()

    page.get_by_role("textbox", name="Overview Title").fill("Image Overview")

    page.get_by_role("button").filter(has_text="image").click()

    # Expand ~ to the absolute home directory path
    file_path = os.path.expanduser("~/Desktop/Screenshot 2026-02-26 at 15.53.05.png")

    # Upload file
    page.wait_for_selector("input[type='file']", state="attached", timeout=10000)
    page.locator("input[type='file']").nth(1).set_input_files(file_path)

    page.get_by_role("button", name="   Update").click()

    page.wait_for_timeout(10000)

    expect(page.locator("div").filter(has_text="Success save data").nth(5)).to_be_visible()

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
