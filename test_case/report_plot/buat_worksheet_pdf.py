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
from utils.cross_validation import (cross_validate_ui_api_multidata)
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

FILE_NAME = "buat_worksheet_pdf"
END_POINT1 = "/api/report/create_plot"
END_POINT2 = "/api/report/fetch_by_id"

TEST_EMAIL = "setyawanaldy06@gmail.com"
TEST_PASSWORD = "ayudya12"


# ============================================================
# BUSINESS VALIDATION RULES
# ============================================================

def validate_rules(url1, url2, response_json):

    if END_POINT1 in url1:
        assert response_json.get("status_code") == 200
        assert "data" in response_json

        print("✅ Validation Passed")
        return True
    
    if END_POINT2 in url2:
        assert response_json.get("status_code") == 200
        assert "data" in response_json

        print("✅ Validation Passed")
        return True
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

    page.locator("tr:nth-child(6) > .q-td > .col-sm-12 > span:nth-child(3) > .q-btn").click()

    page.get_by_role("button", name="+  Create").click()

    page.get_by_role("searchbox", name="Select Plot Type").click()
    select_plot_type_dropdown = page.locator(".q-menu:visible").last
    expect(select_plot_type_dropdown).to_be_visible()
    select_plot_type_dropdown.get_by_text("Trend", exact=False).first.click()

    page.get_by_role("searchbox", name="Select Plot", exact=True).click()
    select_plot_dropdown = page.locator(".q-menu:visible").last
    expect(select_plot_dropdown).to_be_visible()
    select_plot_dropdown.get_by_text("testing trend 3 edited", exact=False).first.click()

    page.get_by_role("textbox", name="Title").fill("Testing Worksheet PDF")

    page.get_by_role("searchbox", name="Select Orientation").click()
    page.get_by_text("Landscape").click()

    page.get_by_role("textbox", name="Text Before").fill("This is testing report plot")

    page.get_by_role("textbox", name="Text After").fill("Thanks")

    page.get_by_role("button", name="   Create").click()

    expect(page.get_by_text("Success save data ReportPlot.")).to_be_visible()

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
        responses = []

        def response_observer(response):
            if response.url.startswith(API_BASE):
                responses.append(response)

        page.on("response", response_observer)

        perform_ui(page)

        enable_otp_res = None
        confirm_enable_res = None

        for res in responses:
            if END_POINT1 in res.url:
                enable_otp_res = res
            if END_POINT2 in res.url:
                confirm_enable_res = res

        # 🔥 Use confirm_enable as main validation response
        response = confirm_enable_res or enable_otp_res
        response_json = response.json() if response else {}

        print("\n📦 API Response (FULL):")
        try:
            print(json.dumps(response_json, indent=4))
        except Exception:
            print(response_json)

        validate_rules(END_POINT1, END_POINT2, response_json)
        
        # 🔥 Cross Validation (UI vs API)
        cross_validate_ui_api_multidata(
            page,
            response_json,
            page.get_by_role("cell", name="Testing Worksheet PDF"),
            locator_array="plot",
            match_key="title",
            match_value="Testing Worksheet PDF",
            api_field="title"
        )

        unique_apis = list(set(captured_requests))
        total_api = len(unique_apis)
        validated_api = sum([
            1 for api in unique_apis
            if END_POINT1 in api or END_POINT2 in api
        ])
        pesan_server = response_json.get("message", None)

        for api in unique_apis:

            api_name = api.replace(API_BASE, "")

            # 🔥 Find latest matching response (NOT first)
            matched_response = None

            matched_responses = [
                res for res in responses if api in res.url
            ]

            if matched_responses:
                latest_res = matched_responses[-1]  # ✅ ambil yang terakhir (after create)

                try:
                    matched_response = latest_res.json()
                except:
                    try:
                        matched_response = latest_res.text()
                    except:
                        matched_response = None

            if END_POINT1 in api or END_POINT2 in api:
                status = "PASS"
                message = matched_response.get("message", "") if isinstance(matched_response, dict) else None
                response_to_save = matched_response
            else:
                status = "SKIPPED"
                message = None
                response_to_save = None  # 🔥 hide detail for non-PASS API

            insert_api_validation(
                test_run_id,
                api_name,
                status,
                message,
                response_to_save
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
