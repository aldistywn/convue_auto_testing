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

FILE_NAME = "buat_sensor_sound_baru"
END_POINT1 = "/api/sensor/create"
END_POINT2 = "/api/sensor/fetch_list_available" if "sensor/fetch_list_available" else ""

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
    page.get_by_role("link", name=" Manage Sensors").click()
    page.get_by_role("button", name="+   Create").click()

    page.wait_for_timeout(5000)

    page.get_by_role("textbox", name="Sensor Name").fill("Testing sound sensor auto")

    page.get_by_role("textbox", name="Display Name").fill("Testing sound sensor auto")

    page.get_by_role("searchbox", name="Type").click()
    select_type_dropdown = page.locator(".q-menu:visible").last
    expect(select_type_dropdown).to_be_visible()
    select_type_dropdown.get_by_text("Sound", exact=False).first.click()

    page.get_by_role("textbox", name="Search Location (e.g. -7.").fill("-21.822645937284864, 139.219909765625")

    page.get_by_role("textbox", name="URL sensor").fill("https://youtube.com/shorts/N3ZN5Z9lOmI?si=M6zB-HfqgOEXNI9a")

    page.get_by_role("textbox", name="Value").fill("3")

    page.get_by_role("textbox", name="File Name (e.g. sensor.txt)").fill("sound_sensor.txt")

    page.get_by_role("textbox", name="Start Effective Date and Time").click()
    page.get_by_role("textbox", name="Start Effective Date and Time").fill("2026-02-16 00:00:00")

    page.get_by_role("textbox", name="Serial Number").fill("12345")

    page.get_by_role("textbox", name="Variable").fill("distance")

    page.get_by_role("spinbutton", name="Value").fill("5")

    # ---- Red Alarm dropdown ----
    page.get_by_role("searchbox", name="Red Alarm").click()

    red_alarm_dropdown = page.locator(".q-menu:visible").last
    expect(red_alarm_dropdown).to_be_visible()

    red_alarm_dropdown.locator(".q-item__label").filter(
        has_text=re.compile("Eng", re.I)
    ).first.click()

    # ---- Amber Alarm dropdown ----
    page.get_by_role("searchbox", name="Amber Alarm").click()

    amber_alarm_dropdown = page.locator(".q-menu:visible").last
    expect(amber_alarm_dropdown).to_be_visible()

    amber_alarm_dropdown.locator(".q-item__label").filter(
        has_text=re.compile("Eng", re.I)
    ).first.click()

    # ---- Watchdog Alarm dropdown ----
    page.get_by_role("searchbox", name="Watchdog Alarm").click()

    watchdog_alarm_dropdown = page.locator(".q-menu:visible").last
    expect(watchdog_alarm_dropdown).to_be_visible()

    watchdog_alarm_dropdown.locator(".q-item__label").filter(
        has_text=re.compile("Eng", re.I)
    ).first.click()

    page.get_by_role("textbox", name="Watchdog Alarm").fill("5")

    page.get_by_role("button", name="+   Add Configuration").nth(1).click()

    page.get_by_role("textbox", name="Channel Name").fill("sound sensor channel")

    page.get_by_role("textbox", name="Unit").fill("sound sensor channel")

    page.get_by_role("textbox", name="Column No.").fill("5")

    page.wait_for_timeout(5000)
    
    page.get_by_role("button", name="   Create").click()

    expect(page.get_by_text("Sensor Created")).to_be_visible(timeout=30000)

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
            if "cv_results" not in locals():
                cv_results = []
            try:
                cross_validate_by_path(
                    page,
                    response_json,
                    page.get_by_role("cell", name="sound_sensor.txt").nth(1),
                    api_path="data[].file_name",
                    filters={'file_name': 'sound_sensor.txt'}
                )
                cv_results.append("✅ PASS | api_path=data[].file_name | filters={'file_name': 'sound_sensor.txt'}")
            except Exception as cv_error:
                cv_results.append(f"❌ FAIL | api_path=data[].file_name | error={cv_error}")
                raise

            # 🔥 Cross Validation (UI vs API)
            if "cv_results" not in locals():
                cv_results = []
            try:
                cross_validate_by_path(
                    page,
                    response_json,
                    page.locator("table tbody tr").nth(3).locator("td").nth(1),
                    api_path="data[].id",
                    filters={}
                )
                cv_results.append("✅ PASS | api_path=data[].id | filters={}")
            except Exception as cv_error:
                cv_results.append(f"❌ FAIL | api_path=data[].id | error={cv_error}")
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
