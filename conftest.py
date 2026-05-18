import pytest
import os
import re
from datetime import datetime
from reporting_db import update_test_result
from playwright.sync_api import sync_playwright


# ============================================================
# Ensure artifact folders exist
# ============================================================

os.makedirs("videos", exist_ok=True)
os.makedirs("screenshots", exist_ok=True)


# ============================================================
# Global pacing between Playwright actions
# ============================================================

STEP_DELAY_MS = int(os.environ.get("PLAYWRIGHT_STEP_DELAY_MS", "1000"))
STEP_SCREENSHOT_ENABLED = os.environ.get("PLAYWRIGHT_STEP_SCREENSHOT", "1") != "0"


# ============================================================
# Browser Fixture (Optimized Chrome Launch)
# ============================================================

@pytest.fixture(scope="session")
def browser():

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=False,
            slow_mo=STEP_DELAY_MS,
            args=[
                "--start-maximized",
                "--disable-extensions",
                "--disable-background-networking",
                "--disable-sync",
                "--disable-notifications",
                "--disable-infobars",
                "--disable-gpu"
            ]
        )

        yield browser

        browser.close()


# ============================================================
# Context Fixture (Per Test)
# ============================================================

@pytest.fixture(scope="function")
def context(browser):

    context = browser.new_context(
        no_viewport=True,  # Use real screen size
        record_video_dir="videos/",
        record_video_size={"width": 1920, "height": 1080},  # Full HD video
    )

    yield context

    # Important: close context to finalize video file
    context.close()


# ============================================================
# Page Fixture
# ============================================================

@pytest.fixture(scope="function")
def page(context, request):
    page = context.new_page()

    if not STEP_SCREENSHOT_ENABLED:
        yield page
        return

    class LocatorProxy:
        _ACTION_METHODS = {
            "click",
            "dblclick",
            "fill",
            "press",
            "check",
            "uncheck",
            "hover",
            "tap",
            "clear",
            "select_option",
            "set_input_files",
            "drag_to",
        }

        def __init__(self, locator, capture_cb, step_state):
            self._locator = locator
            self._capture_cb = capture_cb
            self._step_state = step_state

        def __getattr__(self, name):
            attr = getattr(self._locator, name)
            if not callable(attr):
                return attr

            def wrapped(*args, **kwargs):
                result = attr(*args, **kwargs)
                if name in self._ACTION_METHODS:
                    self._step_state["count"] += 1
                    self._capture_cb(f"locator_{name}", self._step_state["count"])
                if hasattr(result, "__class__") and result.__class__.__name__ == "Locator":
                    return LocatorProxy(result, self._capture_cb, self._step_state)
                return result

            return wrapped

    class PageProxy:
        _ACTION_METHODS = {
            "goto",
            "go_back",
            "go_forward",
            "reload",
            "click",
            "dblclick",
            "fill",
            "hover",
            "press",
            "check",
            "uncheck",
            "tap",
            "select_option",
            "set_input_files",
            "drag_and_drop",
            "mouse_wheel",
        }

        _LOCATOR_FACTORIES = {
            "locator",
            "get_by_role",
            "get_by_text",
            "get_by_label",
            "get_by_placeholder",
            "get_by_test_id",
            "get_by_title",
            "get_by_alt_text",
        }

        def __init__(self, raw_page, capture_cb, step_state):
            self._page = raw_page
            self._capture_cb = capture_cb
            self._step_state = step_state

        def __getattr__(self, name):
            attr = getattr(self._page, name)
            if not callable(attr):
                return attr

            def wrapped(*args, **kwargs):
                result = attr(*args, **kwargs)
                if name in self._LOCATOR_FACTORIES and hasattr(result, "__class__") and result.__class__.__name__ == "Locator":
                    return LocatorProxy(result, self._capture_cb, self._step_state)
                if name in self._ACTION_METHODS:
                    self._step_state["count"] += 1
                    self._capture_cb(f"page_{name}", self._step_state["count"])
                return result

            return wrapped

    def _safe_slug(raw: str) -> str:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", raw).strip("_")
        return slug[:80] or "step"

    file_name = os.path.splitext(request.fspath.basename)[0]
    test_name = request.node.name
    session_stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    per_step_dir = os.path.join(
        "screenshots",
        "steps",
        f"{_safe_slug(file_name)}_{_safe_slug(test_name)}_{session_stamp}"
    )
    os.makedirs(per_step_dir, exist_ok=True)

    def _capture_step(label: str, step_no: int):
        filename = f"step_{step_no:03d}_{_safe_slug(label)}.png"
        path = os.path.join(per_step_dir, filename)
        try:
            page.screenshot(path=path, full_page=True)
        except Exception as e:
            print(f"⚠️ Step screenshot failed ({filename}): {e}")

    step_state = {"count": 0}
    wrapped_page = PageProxy(page, _capture_step, step_state)
    yield wrapped_page


# ============================================================
# Pytest Hook — Screenshot + Video + DB Update
# ============================================================

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):

    outcome = yield
    rep = outcome.get_result()

    setattr(item, "rep_" + rep.when, rep)

    # Only run after test execution
    if rep.when != "call":
        return

    page = item.funcargs.get("page", None)
    if not page:
        return

    file_name = os.path.splitext(item.fspath.basename)[0]
    test_name = item.name
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    status = "PASSED" if rep.passed else "FAILED"

    screenshot_path = None
    video_path = None

    # =====================================================
    # SCREENSHOT (Always)
    # =====================================================
    screenshot_path = os.path.join(
        "screenshots",
        f"{file_name}_{test_name}_{status}_{timestamp}.png"
    )

    try:
        page.screenshot(path=screenshot_path, full_page=True)

        # Validate file really created
        if os.path.exists(screenshot_path) and os.path.getsize(screenshot_path) > 0:
            print(f"📸 Screenshot saved: {screenshot_path}")
        else:
            print("⚠️ Screenshot file missing or empty")
            screenshot_path = None

    except Exception as e:
        print(f"⚠️ Screenshot failed: {e}")
        screenshot_path = None

    # =====================================================
    # VIDEO SAVE (FIXED)
    # =====================================================
    video_path = None

    try:
        video = page.video

        # IMPORTANT: close context first to finalize video
        page.context.close()

        if video:
            original_path = video.path()

            import time

            # wait until video file is ready
            for _ in range(10):
                if os.path.exists(original_path) and os.path.getsize(original_path) > 0:
                    break
                time.sleep(0.5)

            if os.path.exists(original_path):

                new_video_path = os.path.join(
                    "videos",
                    f"{file_name}_{test_name}_{status}_{timestamp}.webm"
                )

                os.rename(original_path, new_video_path)

                if os.path.exists(new_video_path) and os.path.getsize(new_video_path) > 0:
                    video_path = new_video_path
                    print(f"🎥 Video saved: {video_path}")
                else:
                    print("⚠️ Video file missing or empty after rename")

            else:
                print("⚠️ Original video file does not exist")

        else:
            print("⚠️ No video found")

    except Exception as e:
        print(f"⚠️ Video handling failed: {e}")
        video_path = None

    # =====================================================
    # DATABASE UPDATE
    # =====================================================
    test_run_id = getattr(item, "test_run_id", None)

    if test_run_id:

        total_api = getattr(item, "total_api", 0)
        validated_api = getattr(item, "validated_api", 0)
        duration = getattr(item, "duration", 0)

        error_message = None
        if not rep.passed:
            error_message = str(rep.longrepr)

        update_test_result(
            test_run_id,
            status,
            total_api,
            validated_api,
            duration,
            error_message,
            screenshot_path,
            video_path
        )
