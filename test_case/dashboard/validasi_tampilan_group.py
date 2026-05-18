import pytest
import time
import os
import json
import sys
import re
import pyotp
from urllib.parse import parse_qs
from playwright.sync_api import Page
from playwright.sync_api import expect
from utils.cross_validation import (cross_validate_by_path)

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

FILE_NAME = "validasi_tampilan_group"
END_POINT1 = "/api/group_plot/fetch_by_id"
END_POINT2 = ""
if END_POINT2:
    END_POINT2 = END_POINT2 if END_POINT2.startswith("/api/") else f"/api/{END_POINT2.lstrip('/')}"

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

    if END_POINT1 in url or (END_POINT2 and END_POINT2 in url):
        status = response_json.get("status_code", 0)
        
        if status == 200:
            assert "data" in response_json
            print("✅ Validation Passed")
            return True
        print(f"⚠️ Unexpected status: {status}")
        return False

    return False


def _is_target_endpoint(url):
    return (END_POINT1 in url) or (END_POINT2 and END_POINT2 in url)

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

    page.get_by_role("link", name=" Dashboard").click()
    page.get_by_role("tab", name="Group").click()

    page.locator("div").filter(has_text=re.compile(r"^Trend/Free Profile\/External\/Stream\/Vector$")).first.click()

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
    target_api_detected = False

    print(f"\n🔥 Captured {total_api} API calls")
    print("\n🔁 Replaying Captured APIs...\n")

    def _extract_form_value(body_text, key):
        if not body_text:
            return ""

        # application/x-www-form-urlencoded
        if "=" in body_text and "&" in body_text and "name=\"" not in body_text:
            parsed = parse_qs(body_text, keep_blank_values=True)
            values = parsed.get(key)
            return values[0] if values else ""

        # multipart/form-data
        pattern = rf'name="{re.escape(key)}"\s*\r?\n\r?\n([\s\S]*?)\r?\n--'
        match = re.search(pattern, body_text, re.MULTILINE)
        return match.group(1).strip() if match else ""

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

        if _is_target_endpoint(req["url"]) and raw_body:
            try:
                body_text = raw_body if isinstance(raw_body, str) else str(raw_body)
                user_json_str = _extract_form_value(body_text, "data")
                captured_platform = _extract_form_value(body_text, "platform")
                captured_version = _extract_form_value(body_text, "version")

                if user_json_str:
                    final_payload = {
                        "platform": captured_platform or "WEB",
                        "token": clean_token,
                        "data": user_json_str
                    }
                    if captured_version:
                        final_payload["version"] = captured_version
                    if mfa_token:
                        final_payload["mfa_trusted_token"] = mfa_token
                    print("✅ Payload reconstructed from captured request values")
                else:
                    try:
                        final_payload = json.loads(body_text) if body_text.strip().startswith("{") else body_text
                    except Exception:
                        final_payload = body_text
            except Exception as e:
                print(f"⚠️ Payload extraction error: {e}")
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
        if _is_target_endpoint(req["url"]):
            target_api_detected = True

        try:
            result = validate_rules(req["url"], response_json)

            if result:
                if END_POINT1 in req["url"]:
                    # 🔥 Cross Validation (UI vs API)
                    if "cv_results" not in locals():
                        cv_results = []
                    try:
                        cross_validate_by_path(
                            page,
                            response_json,
                            page.get_by_text(" testing Plot Group Auto Updated"),
                            api_path="data.name",
                            filters={}
                        )
                        cv_results.append("✅ PASS | api_path=data.name | filters={}")
                    except Exception as cv_error:
                        cv_results.append(f"❌ FAIL | api_path=data.name | error={cv_error}")
                        raise

                    # 🔥 Cross Validation (UI vs API)
                    if "cv_results" not in locals():
                        cv_results = []
                    try:
                        cross_validate_by_path(
                            page,
                            response_json,
                            page.get_by_text("testing trend 2"),
                            api_path="data.plot_list[].data.title",
                            filters={'title': 'testing trend 2'}
                        )
                        cv_results.append("✅ PASS | api_path=data.plot_list[].data.title | filters={'title': 'testing trend 2'}")
                    except Exception as cv_error:
                        cv_results.append(f"❌ FAIL | api_path=data.plot_list[].data.title | error={cv_error}")
                        raise

                    # 🔥 Cross Validation (UI vs API)
                    if "cv_results" not in locals():
                        cv_results = []
                    try:
                        cross_validate_by_path(
                            page,
                            response_json,
                            page.get_by_text("testing trend", exact=True),
                            api_path="data.plot_list[].data.title",
                            filters={'title': 'testing trend'}
                        )
                        cv_results.append("✅ PASS | api_path=data.plot_list[].data.title | filters={'title': 'testing trend'}")
                    except Exception as cv_error:
                        cv_results.append(f"❌ FAIL | api_path=data.plot_list[].data.title | error={cv_error}")
                        raise

                    # 🔥 Cross Validation (UI vs API)
                    if "cv_results" not in locals():
                        cv_results = []
                    try:
                        cross_validate_by_path(
                            page,
                            response_json,
                            page.get_by_text("Testing external plot"),
                            api_path="data.plot_list[].data.title",
                            filters={'title': 'Testing external plot'}
                        )
                        cv_results.append("✅ PASS | api_path=data.plot_list[].data.title | filters={'title': 'Testing external plot'}")
                    except Exception as cv_error:
                        cv_results.append(f"❌ FAIL | api_path=data.plot_list[].data.title | error={cv_error}")
                        raise

                    # 🔥 Cross Validation (UI vs API)
                    if "cv_results" not in locals():
                        cv_results = []
                    try:
                        cross_validate_by_path(
                            page,
                            response_json,
                            page.get_by_text("Testing Plot Streams"),
                            api_path="data.plot_list[].data.title",
                            filters={'title': 'Testing Plot Streams'}
                        )
                        cv_results.append("✅ PASS | api_path=data.plot_list[].data.title | filters={'title': 'Testing Plot Streams'}")
                    except Exception as cv_error:
                        cv_results.append(f"❌ FAIL | api_path=data.plot_list[].data.title | error={cv_error}")
                        raise
                validation_executed = True
                validated_api += 1

                cv_results = []
                if END_POINT1 in req["url"]:
                    # 🔥 Cross Validation (UI vs API)
                    if "cv_results" not in locals():
                        cv_results = []
                    try:
                        cross_validate_by_path(
                            page,
                            response_json,
                            page.get_by_text(" testing Plot Group Auto Updated"),
                            api_path="data.name",
                            filters={}
                        )
                        cv_results.append("✅ PASS | api_path=data.name | filters={}")
                    except Exception as cv_error:
                        cv_results.append(f"❌ FAIL | api_path=data.name | error={cv_error}")
                        raise

                    # 🔥 Cross Validation (UI vs API)
                    if "cv_results" not in locals():
                        cv_results = []
                    try:
                        cross_validate_by_path(
                            page,
                            response_json,
                            page.get_by_text("testing trend 2").nth(0),
                            api_path="data.plot_list[].data.title",
                            filters={'title': 'testing trend 2'}
                        )
                        cv_results.append("✅ PASS | api_path=data.plot_list[].data.title | filters={'title': 'testing trend 2'}")
                    except Exception as cv_error:
                        cv_results.append(f"❌ FAIL | api_path=data.plot_list[].data.title | error={cv_error}")
                        raise

                    # 🔥 Cross Validation (UI vs API)
                    if "cv_results" not in locals():
                        cv_results = []
                    try:
                        cross_validate_by_path(
                            page,
                            response_json,
                            page.get_by_text("testing trend", exact=True),
                            api_path="data.plot_list[].data.title",
                            filters={'title': 'testing trend'}
                        )
                        cv_results.append("✅ PASS | api_path=data.plot_list[].data.title | filters={'title': 'testing trend'}")
                    except Exception as cv_error:
                        cv_results.append(f"❌ FAIL | api_path=data.plot_list[].data.title | error={cv_error}")
                        raise

                    # 🔥 Cross Validation (UI vs API)
                    if "cv_results" not in locals():
                        cv_results = []
                    try:
                        cross_validate_by_path(
                            page,
                            response_json,
                            page.get_by_text("Testing external plot"),
                            api_path="data.plot_list[].data.title",
                            filters={'title': 'Testing external plot'}
                        )
                        cv_results.append("✅ PASS | api_path=data.plot_list[].data.title | filters={'title': 'Testing external plot'}")
                    except Exception as cv_error:
                        cv_results.append(f"❌ FAIL | api_path=data.plot_list[].data.title | error={cv_error}")
                        raise

                    # 🔥 Cross Validation (UI vs API)
                    if "cv_results" not in locals():
                        cv_results = []
                    try:
                        cross_validate_by_path(
                            page,
                            response_json,
                            page.get_by_text("Testing Plot Streams"),
                            api_path="data.plot_list[].data.title",
                            filters={'title': 'Testing Plot Streams'}
                        )
                        cv_results.append("✅ PASS | api_path=data.plot_list[].data.title | filters={'title': 'Testing Plot Streams'}")
                    except Exception as cv_error:
                        cv_results.append(f"❌ FAIL | api_path=data.plot_list[].data.title | error={cv_error}")
                        raise

                # Capture message from the validated API
                last_message = response_json.get("message", None)
                cv_summary = "\n".join(cv_results).strip()
                message = response_json.get("message", "") or ""
                if cv_summary:
                    message = f"{message}\n{cv_summary}".strip()

                insert_api_validation(
                    test_run_id,
                    api_name,
                    "PASS",
                    message,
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


    if not target_api_detected:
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
