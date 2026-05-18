import pytest
import time
import os
import sys
from playwright.sync_api import Page, expect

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

TEST_EMAIL = "setyawanaldy06@gmail.com"
TEST_PASSWORD = "ayudya12"


# ============================================================
# FIXTURES
# ============================================================

@pytest.fixture
def api_client():
    return APIClient()

# ============================================================
# BUSINESS VALIDATION
# ============================================================

def validate_rules(url, response_json):

    if "/api/auth/login" in url:
        assert response_json.get("status_code") == -4 or 302
        assert "data" in response_json
        assert "user_data" in response_json["data"]

        print("✅ Business Login Validation Passed")
        return True

    return False

# ============================================================
# UI ACTION
# ============================================================

@with_retry(retries=2)
def perform_ui(page: Page):

    page.goto(BASE_URL)

    page.get_by_role("textbox", name="Email").fill(TEST_EMAIL)
    page.get_by_role("textbox", name="Password").fill(TEST_PASSWORD)

    page.locator("button[type='submit']").click()

    handle_2fa(page)

    # Wait until dashboard
    page.wait_for_url("**/dashboard/**")

    page.wait_for_load_state("domcontentloaded")
    
    page.locator("i").nth(4).click()
    page.get_by_role("link", name=" Views").click()
    page.locator(".fa-solid.fa-user").click()
    page.get_by_role("link", name="View Profile").click()
    expect(page.locator("div").filter(has_text="View Profile/User/View Profile").nth(4)).to_be_visible()

# ============================================================
# REPLAY + VALIDATION ENGINE
# ============================================================

def replay_and_validate(requests, api_client, test_run_id, page):

    total_api = len(requests)
    validated_api = 0
    last_message = None
    validation_executed = False

    print(f"\n🔥 Captured {total_api} API calls")
    print("\n🔁 Replaying Captured APIs...\n")

    for req in requests:

        api_start = time.perf_counter()

        response = api_client.replay_request(
            method=req["method"],
            url=req["url"],
            headers=req["headers"],
            body=req["body"]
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

                # 🔥 Cross Validation (UI vs API)
                cross_validate_ui_api(
                    page,
                    response_json,
                    page.locator("input[type='email']").first,
                    ["data", "user_data", "email"]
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
        "login_valid_with_2FA",
        "RUNNING",
        0,
        0,
        0,
        None
    )

    request.node.test_run_id = test_run_id

    captured_requests = []

    # Network Capture
    def handle_request(request):
        if request.url.startswith(API_BASE) and "/api/" in request.url:
            captured_requests.append({
                "method": request.method,
                "url": request.url,
                "headers": dict(request.headers),
                "body": request.post_data
            })

    # Register listener BEFORE UI action
    page.on("request", handle_request)

    try:
        # -----------------------
        # UI LOGIN
        # -----------------------
        perform_ui(page)

        page.wait_for_timeout(2000)

        # -----------------------
        # REPLAY + VALIDATE
        # -----------------------
        total_api, validated_api, pesan_server = replay_and_validate(
            captured_requests,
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
        print(f"Server Message: {pesan_server} \n")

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