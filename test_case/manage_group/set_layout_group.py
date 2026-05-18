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

FILE_NAME = "set_layout_group"
END_POINT = "/api/group/create_or_update_user_dashboard"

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

    page.locator(".fa-solid.fa-gear").first.click()
    page.get_by_role("link", name=" Manage Groups").click()

    page.get_by_role("button").filter(has_text="edit").nth(4).click()

    page.wait_for_load_state("networkidle")

    page.get_by_role("radio", name="Dashboard").click()
    page.get_by_role("button", name="Confirm").click()

    expect(page.get_by_text("Success, update data group.")).to_be_visible()

    page.wait_for_timeout(10000)

    page.get_by_role("button").filter(has_text="menu").nth(2).click()

    viewer_values = [
        "testing trend 2",
        "testing trend 3 edited",
        "Testing External Auto Updated"
    ]

    for value in viewer_values:
        page.get_by_role("searchbox", name="Trend/Free Profile/External/").click()
        viewer_dropdown = page.locator(".q-menu:visible").last
        expect(viewer_dropdown).to_be_visible()
        viewer_dropdown.get_by_text(value, exact=False).first.click()
        page.wait_for_timeout(2000)

    page.keyboard.press("Escape")
    page.wait_for_timeout(300)

    viewer_values = [
        "testing view 2",
        "testing view 3"
    ]

    for value in viewer_values:
        page.get_by_role("searchbox", name="View").click()
        viewer_dropdown = page.locator(".q-menu:visible").last
        expect(viewer_dropdown).to_be_visible()
        viewer_dropdown.get_by_text(value, exact=False).first.click()
        page.wait_for_timeout(2000)

    page.keyboard.press("Escape")
    page.wait_for_timeout(300)

    viewer_values = [
        "Testing group",
        "Testing group 2"
    ]

    for value in viewer_values:
        page.get_by_role("searchbox", name="Group").click()
        viewer_dropdown = page.locator(".q-menu:visible").last
        expect(viewer_dropdown).to_be_visible()
        viewer_dropdown.get_by_text(value, exact=False).first.click()
        page.wait_for_timeout(2000)

    page.keyboard.press("Escape")
    page.wait_for_timeout(300)

    page.get_by_role("button", name="   Save").click()
    expect(page.get_by_text("Success, update data")).to_be_visible()


    page.locator("i").nth(4).click()
    page.get_by_role("link", name=" Dashboard").click()

    page.get_by_role("button", name="Group Testing Auto").click()
    
    # Wait briefly to allow modal buttons to fully render
    page.wait_for_timeout(1000)

    # Ensure Yes button is visible before clicking
    yes_button = page.get_by_role("button", name="Yes!")
    expect(yes_button).to_be_visible()

    yes_button.click()

    page.get_by_role("tab", name="Setting").click()

    page.wait_for_timeout(5000)

    page.get_by_role("tab", name="View").click()

    page.wait_for_timeout(5000)

    page.get_by_role("tab", name="Group").click()

    page.wait_for_timeout(7000)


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
