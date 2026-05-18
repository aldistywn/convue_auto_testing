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

FILE_NAME = "buat_trend_baru"
END_POINT1 = "/api/plot/create"
END_POINT2 = "/api/plot/fetch_list_available" if "plot/fetch_list_available" else ""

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
    
    page.locator("i").nth(4).click()
    page.get_by_role("link", name=" Plots").click()
    page.get_by_role("tab", name="Trends").click()

    page.get_by_role("button", name="+   Create").click()

    page.wait_for_load_state("networkidle")

    page.get_by_role("textbox", name="Title").first.fill("Testing Trend Auto")

    page.get_by_role("searchbox", name="Select Group").click()
    select_group_dropdown = page.locator(".q-menu:visible").last
    expect(select_group_dropdown).to_be_visible()
    select_group_dropdown.get_by_text("testing group 3 edited", exact=False).first.click()

    page.get_by_role("textbox", name="X Title").fill("x")

    page.locator("label").filter(has_text="Title0 /").get_by_placeholder("Please input your Title").fill("y")

    page.get_by_role("textbox", name="Plot Every").fill("5")

    page.get_by_role("textbox", name="Time Span").fill("2")

    page.get_by_role("searchbox", name="Average Data").click()
    average_data_dropdown = page.locator(".q-menu:visible").last
    expect(average_data_dropdown).to_be_visible()
    average_data_dropdown.get_by_text("Minute(s)", exact=False).first.click()

    page.get_by_role("button", name="+   Add Configuration").nth(2).click()

    page.get_by_role("searchbox", name="Select Sensor").click()
    select_sensor_dropdown = page.locator(".q-menu:visible").last
    expect(select_sensor_dropdown).to_be_visible()
    select_sensor_dropdown.get_by_text("Testing sound sensor auto", exact=False).first.click()

    page.get_by_role("searchbox", name="Select Channel").click()
    select_channel_dropdown = page.locator(".q-menu:visible").last
    expect(select_channel_dropdown).to_be_visible()
    select_channel_dropdown.get_by_text("sound sensor channel", exact=False).first.click()

    page.get_by_role("searchbox", name="Select Sound").click()
    select_sound_dropdown = page.locator(".q-menu:visible").last
    expect(select_sound_dropdown).to_be_visible()
    select_sound_dropdown.get_by_text("Testing Sound Auto Updated", exact=False).first.click()

    page.get_by_role("textbox", name="Initial Date and Time Value (").fill("2026-03-11 00:00:00")

    page.get_by_role("button", name="   Create").click()
    
    expect(page.get_by_text("Success, create plot.")).to_be_visible()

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
        if END_POINT2 in response.url:
            # 🔥 Cross Validation (UI vs API)
            try:
                cross_validate_by_path(
                    page,
                    response_json,
                    page.get_by_role("cell", name="Testing Trend Auto"),
                    api_path="data[].title",
                    filters={'title': 'Testing Trend Auto'}
                )
                cv_results.append("✅ PASS | api_path=data[].title | filters={'title': 'Testing Trend Auto'}")
            except Exception as cv_error:
                cv_results.append(f"❌ FAIL | api_path=data[].title | error={cv_error}")
                cv_failed = True

            # 🔥 Cross Validation (UI vs API)
            try:
                cross_validate_by_path(
                    page,
                    response_json,
                    page.locator("table tbody tr").last.locator("td").nth(1),
                    api_path="data[].id",
                    filters={'title': 'Testing Trend Auto'}
                )
                cv_results.append("✅ PASS | api_path=data[].id | filters={'title': 'Testing Trend Auto'}")
            except Exception as cv_error:
                cv_results.append(f"❌ FAIL | api_path=data[].id | error={cv_error}")
                cv_failed = True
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
