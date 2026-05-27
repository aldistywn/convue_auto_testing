import os
import re
import json
import time
import html as html_lib
import urllib.request
import urllib.parse
import urllib.error
import http.cookiejar
import ssl
import threading
import hashlib
import uuid
import shutil
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from flask import Flask, render_template, request, jsonify, Response, stream_with_context, send_file, redirect, url_for

from utils.test_generator import (
    BASE_DIR,
    HYBRID_TEMPLATE,
    REPLAY_TEMPLATE,
    generate_test,
    build_cross_validation_code
)
from utils.snapshot_storage import SnapshotStorage
from utils.snapshot_to_testcase_generator import SnapshotToTestCaseConverter, SnapshotAnalyzer, GeneratedTestSuite, TestCaseGenerator
from utils.snapshot_storage import SnapshotMetadata
from utils.template_manager import TemplateManager, TestFlowBuilder
from utils.template_renderer import TemplateRenderer, TestCodeGenerator, TemplateRenderRequest
from utils.manual_step_converter import ManualStepConverter
from utils.snapshot_enricher import SnapshotEnricher

try:
    from playwright.sync_api import sync_playwright
    _PLAYWRIGHT_AVAILABLE = True
except ImportError:
    _PLAYWRIGHT_AVAILABLE = False

app = Flask(__name__, template_folder="web_templates", static_folder="static")


# Add CORS support for recorder proxy
@app.after_request
def add_cors_headers(response):
    """Add CORS headers to all responses to support external site recording"""
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Accept, Authorization, X-Requested-With"
    response.headers["Access-Control-Expose-Headers"] = "Content-Type, X-Convue-Proxy-Target"
    response.headers["Access-Control-Max-Age"] = "86400"
    return response


# Phase 4: Initialize snapshot storage and session management
SNAPSHOTS_DIR = os.path.join(BASE_DIR, "..", "snapshots")
GENERATED_TESTS_DIR = os.path.join(BASE_DIR, "..", "generated_tests")
os.makedirs(SNAPSHOTS_DIR, exist_ok=True)
os.makedirs(GENERATED_TESTS_DIR, exist_ok=True)

storage = SnapshotStorage(SNAPSHOTS_DIR)
active_sessions = {}  # {session_id: {...}}
generated_suites = {}  # {suite_id: {...}}
proxy_openers = {}  # {session_id: {"verified": opener, "insecure": opener}}

# Playwright-based recording sessions
playwright_sessions = {}  # {session_id: {"playwright": Playwright, "browser": Browser, "page": Page, "thread": Thread, "capture_queue": list}}
tooltip_cache = {}  # {"session_id:page_url": {icon_key: {tooltip: str, count: int}}, ...}

SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def rebalance_recommendation_priorities(scenarios):
    """Reassign scenario priorities to a 45/45/10-style distribution.

    This is applied at the API boundary so the returned recommendation list
    stays consistent even when the AI output or fallback heuristics are uneven.
    """
    if not scenarios:
        return scenarios

    total = len(scenarios)
    priority_mix = [("high", 0.45), ("medium", 0.45), ("low", 0.10)]
    priority_rank = {"high": 0, "medium": 1, "low": 2}

    raw_counts = [(name, total * weight) for name, weight in priority_mix]
    counts = {name: int(value) for name, value in raw_counts}
    remainder = total - sum(counts.values())
    fractional_parts = sorted(
        ((value - int(value), idx, name) for idx, (name, value) in enumerate(raw_counts)),
        key=lambda item: (-item[0], item[1]),
    )
    for _, _, name in fractional_parts[:remainder]:
        counts[name] += 1

    ordered = sorted(
        enumerate(scenarios),
        key=lambda item: (
            priority_rank.get((item[1].get("priority") or "medium").lower(), 99),
            item[0],
        ),
    )

    balanced = []
    cursor = 0
    for priority in ("high", "medium", "low"):
        for _ in range(counts.get(priority, 0)):
            if cursor >= len(ordered):
                break
            scenario = dict(ordered[cursor][1])
            scenario["priority"] = priority
            balanced.append(scenario)
            cursor += 1

    while cursor < len(ordered):
        scenario = dict(ordered[cursor][1])
        scenario["priority"] = scenario.get("priority") or "medium"
        balanced.append(scenario)
        cursor += 1

    return balanced

CV_TYPES = [
    ("cross_validate_ui_api", "Simple API path (nested object)"),
    ("cross_validate_from_list_1_array", "List array matching"),
    ("cross_validate_ui_api_multidata", "List with nested data object"),
]

TEST_CASE_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "test_case"))
LOG_BASE_URL = os.environ.get("LOG_BASE_URL", "http://localhost/ConVue")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")

# Optional
OPENROUTER_MODEL = os.environ.get("OPENROUTER_MODEL", "google/gemma-4-31b-it:free")

# Model alias mapping
MODEL_ALIASES = {
    "gemma4": "google/gemma-4-31b-it:free",
    "gemma-4": "google/gemma-4-31b-it:free",
    "gemma-4-31b-it": "google/gemma-4-31b-it:free",
    "gemma2": "google/gemma-2-27b-it",
    "gemma-2": "google/gemma-2-27b-it",
}

def _normalize_endpoint(endpoint):
    endpoint = endpoint.strip()
    if endpoint.startswith("/api/"):
        endpoint = endpoint[len("/api/"):]
    if endpoint.startswith("/"):
        endpoint = endpoint[1:]
    return endpoint


def _is_safe_name(value):
    return bool(SAFE_NAME_RE.match(value))


def _list_test_files():
    test_files = []
    for root, _, files in os.walk(TEST_CASE_DIR):
        for filename in files:
            if filename.endswith(".py"):
                abs_path = os.path.join(root, filename)
                rel_path = os.path.relpath(abs_path, TEST_CASE_DIR)
                test_files.append(rel_path)
    return sorted(test_files)


def _group_test_files(test_files):
    grouped = {}
    for rel_path in test_files:
        parts = rel_path.split(os.sep)
        group_name = parts[0] if len(parts) > 1 else "root"
        short_name = os.path.basename(rel_path)
        grouped.setdefault(group_name, []).append({
            "value": rel_path,
            "display": short_name
        })
    for group_name in grouped:
        grouped[group_name] = sorted(grouped[group_name], key=lambda item: item["display"])
    return dict(sorted(grouped.items()))


def _resolve_test_path(rel_path):
    abs_path = os.path.abspath(os.path.join(TEST_CASE_DIR, rel_path))
    if not abs_path.startswith(TEST_CASE_DIR + os.sep):
        return None
    if not os.path.isfile(abs_path):
        return None
    return abs_path


def _detect_cv_indent(content):
    if "def replay_and_validate" in content:
        return " " * 16
    if "def validate_rules" in content:
        return " " * 4
    return " " * 8


def _insert_cross_validation(content, cv_code, endpoint=None):
    """Insert CV code at proper insertion point. Wraps with endpoint check if specified."""
    def _reindent(lines, target_indent):
        indents = []
        for line in lines:
            stripped = line.lstrip()
            if stripped:
                indents.append(len(line) - len(stripped))
        base = min(indents) if indents else 0
        return [
            (target_indent + line[base:]) if line.strip() else ""
            for line in lines
        ]

    def _detect_endpoint_check():
        if not endpoint:
            return ""
        endpoint_normalized = _normalize_endpoint(endpoint)
        if not endpoint_normalized:
            return ""
        ep1 = re.search(r'END_POINT1\s*=\s*"([^"]*)"', content)
        ep2 = re.search(r'END_POINT2\s*=\s*"([^"]*)"', content)
        ep1_val = _normalize_endpoint(ep1.group(1)) if ep1 else ""
        ep2_val = _normalize_endpoint(ep2.group(1)) if ep2 else ""
        if endpoint_normalized == ep1_val:
            return "END_POINT1"
        if endpoint_normalized == ep2_val:
            return "END_POINT2"
        return ""

    def _detect_url_expr():
        if 'for req in requests' in content and 'req["url"]' in content:
            return 'req["url"]'
        if "response.url" in content:
            return "response.url"
        return ""

    endpoint_check = _detect_endpoint_check()
    url_expr = _detect_url_expr()

    def _build_insert_lines(base_indent):
        base_lines = _reindent(cv_code.splitlines(), base_indent)
        if endpoint_check and url_expr:
            wrapped = [f"{base_indent}if {endpoint_check} in {url_expr}:"]
            wrapped.extend(_reindent(cv_code.splitlines(), base_indent + " " * 4))
            return wrapped
        return base_lines

    lines = content.splitlines()
    for idx, line in enumerate(lines):
        if "# __CROSS_VALIDATION__" in line:
            target_indent = re.match(r"\s*", line).group(0)
            cv_lines = _build_insert_lines(target_indent)
            lines[idx:idx + 1] = cv_lines
            return "\n".join(lines) + ("\n" if content.endswith("\n") else "")

    for idx, line in enumerate(lines):
        if "if result:" in line:
            target_indent = re.match(r"\s*", line).group(0) + " " * 4
            cv_lines = _build_insert_lines(target_indent)
            lines[idx + 1:idx + 1] = cv_lines
            return "\n".join(lines) + ("\n" if content.endswith("\n") else "")
    for idx, line in enumerate(lines):
        if "response_json =" in line:
            target_indent = re.match(r"\s*", line).group(0)
            cv_lines = _build_insert_lines(target_indent)
            lines[idx + 1:idx + 1] = cv_lines
            return "\n".join(lines) + ("\n" if content.endswith("\n") else "")

    return None


def _ensure_cross_validation_import(content, function_name):
    pattern = re.compile(r"from utils\.cross_validation import \(([^)]*)\)")
    match = pattern.search(content)
    if match:
        existing = match.group(1).strip()
        parts = [p.strip() for p in existing.split(",") if p.strip()]
        if function_name in parts:
            return content
        parts.append(function_name)
        new_import = f"from utils.cross_validation import ({', '.join(sorted(set(parts)))})"
        return content[:match.start()] + new_import + content[match.end():]

    lines = content.splitlines()
    insert_idx = 0
    for idx, line in enumerate(lines):
        if line.startswith("import ") or line.startswith("from "):
            insert_idx = idx + 1
        else:
            break
    lines.insert(insert_idx, f"from utils.cross_validation import ({function_name})")
    return "\n".join(lines) + ("\n" if content.endswith("\n") else "")


def _fetch_url(url):
    with urllib.request.urlopen(url) as response:
        return response.read().decode("utf-8", errors="ignore")


def _snapshot_path(session_id, snapshot_id):
    session_dir = storage.sessions_dir / session_id
    for suffix in (".json", ".json.gz", ".jsonl"):
        candidate = session_dir / f"{snapshot_id}{suffix}"
        if candidate.exists():
            return candidate
    return None


def _find_session_for_snapshot(snapshot_id):
    for session_id, session_data in storage.session_index.items():
        if snapshot_id in session_data.get("snapshot_ids", []):
            return session_id
    return None


def _get_session_opener(session_id, insecure=False):
    opener_bucket = proxy_openers.setdefault(session_id, {})
    opener_key = "insecure" if insecure else "verified"
    opener = opener_bucket.get(opener_key)
    if opener:
        return opener

    cookie_jar = opener_bucket.get("cookie_jar")
    if cookie_jar is None:
        cookie_jar = http.cookiejar.CookieJar()
        opener_bucket["cookie_jar"] = cookie_jar

    ssl_context = ssl._create_unverified_context() if insecure else ssl.create_default_context()
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(cookie_jar),
        urllib.request.HTTPSHandler(context=ssl_context),
    )
    opener_bucket[opener_key] = opener
    return opener


def _is_ssl_cert_error(error):
    reason = getattr(error, "reason", None)
    if isinstance(reason, ssl.SSLCertVerificationError):
        return True
    return "CERTIFICATE_VERIFY_FAILED" in str(error)


def _is_safe_target_url(target_url):
    try:
        parsed = urllib.parse.urlparse(target_url)
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except Exception:
        return False


_CAPTURE_SCRIPT_ACTIVE = threading.Event()


def _get_playwright_capture_script(session_id, server_url="http://localhost:5001"):
    """Generate lightweight JS that triggers CDP-based captures for accurate Playwright locators."""
    return f"""
(function() {{
    const sessionId = {json.dumps(session_id)};
    const serverUrl = {json.dumps(server_url)};

    function triggerCapture(reason) {{
        fetch(serverUrl + '/api/recording/capture-trigger', {{
            method: 'POST',
            headers: {{ 'Content-Type': 'application/json' }},
            body: JSON.stringify({{ session_id: sessionId, reason: reason || 'auto' }})
        }}).catch(function(err) {{
            console.error('[ConVue] trigger error:', err);
        }});
    }}

    let captureTimer = null;
    function scheduleCapture(reason) {{
        clearTimeout(captureTimer);
        captureTimer = setTimeout(function() {{ triggerCapture(reason); }}, 600);
    }}

    function computeCssSelector(el) {{
        if (!el) return null;
        if (el.id) return '#' + el.id;
        if (el.getAttribute) {{
            var dt = el.getAttribute('data-testid');
            if (dt) return '[data-testid="' + dt + '"]';
            var al = el.getAttribute('aria-label');
            if (al) return '[aria-label="' + al.replace(/"/g, '\\"') + '"]';
            var t = el.getAttribute('title');
            if (t) return '[title="' + t.replace(/"/g, '\\"') + '"]';
        }}
        var parts = [];
        while (el && el.nodeType === 1 && el.tagName.toLowerCase() !== 'html') {{
            var tag = el.tagName.toLowerCase();
            var parent = el.parentElement;
            if (!parent) {{
                parts.unshift(tag);
                break;
            }}
            var idx = Array.prototype.indexOf.call(parent.children, el) + 1;
            parts.unshift(tag + ':nth-child(' + idx + ')');
            el = parent;
        }}
        return parts.join(' > ');
    }}

    window.__cv_interaction_log = [];

    function getElementText(el) {{
        if (el.getAttribute && el.getAttribute('title')) {{
            return el.getAttribute('title').trim();
        }}
        if (el.getAttribute && el.getAttribute('aria-label')) {{
            return el.getAttribute('aria-label').trim();
        }}
        if (el.getAttribute && el.getAttribute('alt')) {{
            return el.getAttribute('alt').trim();
        }}
        var t = (el.innerText || el.textContent || '').trim();
        if (t && t.length < 100) {{
            return t;
        }}
        if (el.className && typeof el.className === 'string') {{
            var c = el.className.trim();
            if (c) return c;
        }}
        var p = el.parentElement;
        var d = 0;
        while (p && d < 3) {{
            var al = p.getAttribute && p.getAttribute('aria-label');
            if (al) return al.trim();
            var tt = p.getAttribute && p.getAttribute('title');
            if (tt) return tt.trim();
            var pt = (p.innerText || p.textContent || '').trim();
            var tag = (p.tagName || '').toLowerCase();
            if (['button','a','label','summary','th'].indexOf(tag) >= 0) {{
                return pt || tag;
            }}
            if (p.className && typeof p.className === 'string') {{
                var c = p.className.trim();
                if (c) return c;
            }}
            if (pt && pt.length < 100) {{
                return pt;
            }}
            p = p.parentElement;
            d++;
        }}
        if (el.value) {{
            return el.value.trim().substring(0, 80);
        }}
        return '';
    }}

    function logInteraction(type, el) {{
        var text = '';
        if (type === 'submit') {{
            if (el.submitter) {{
                text = getElementText(el.submitter);
            }}
            if (!text) {{
                var btn = el.querySelector('button[type="submit"], input[type="submit"]');
                if (btn) text = getElementText(btn);
            }}
            if (!text) text = 'submit';
        }} else {{
            text = getElementText(el);
        }}
        if (type !== 'submit' && !text) return;
        var info = {{
            t: type,
            text: text.substring(0, 100),
            selector: computeCssSelector(el) || ''
        }};
        window.__cv_interaction_log.push(info);
    }}

    document.addEventListener('click', function(e) {{
        logInteraction('click', e.target);
        scheduleCapture('click');
    }}, true);
    document.addEventListener('change', function(e) {{
        logInteraction('change', e.target);
        scheduleCapture('change');
    }}, true);
    document.addEventListener('submit', function(e) {{
        logInteraction('submit', e.target);
        scheduleCapture('submit');
        setTimeout(function() {{ triggerCapture('post-submit'); }}, 2500);
    }}, true);

    window.addEventListener('load', function() {{
        setTimeout(function() {{ triggerCapture('load'); }}, 1000);
    }});

    if (document.readyState === 'complete') {{
        setTimeout(function() {{ triggerCapture('load'); }}, 1000);
    }}

    var modalTimer = null;
    function scheduleModalCapture(reason) {{
        clearTimeout(modalTimer);
        modalTimer = setTimeout(function() {{ triggerCapture(reason); }}, 800);
    }}

    var notifObserver = new MutationObserver(function(mutations) {{
        mutations.forEach(function(mutation) {{
            mutation.addedNodes.forEach(function(node) {{
                if (node.nodeType !== Node.ELEMENT_NODE) return;
                // Notifications
                if ((node.getAttribute && node.getAttribute('role') === 'alert') ||
                    (node.getAttribute && node.getAttribute('role') === 'status') ||
                    (node.classList && node.classList.contains('q-notification'))) {{
                    triggerCapture('notification');
                    return;
                }}
                if (node.querySelectorAll) {{
                    var alerts = node.querySelectorAll('[role="alert"], [role="status"], .q-notification');
                    if (alerts.length > 0) {{
                        triggerCapture('notification');
                    }}
                }}
                // Modals / dialogs / popups
                if (node.getAttribute && (
                    node.getAttribute('role') === 'dialog' ||
                    node.getAttribute('role') === 'alertdialog' ||
                    node.getAttribute('aria-modal') === 'true'
                )) {{
                    scheduleModalCapture('modal');
                    return;
                }}
                if (node.tagName && node.tagName.toLowerCase() === 'dialog') {{
                    scheduleModalCapture('dialog');
                    return;
                }}
                if (node.classList && (
                    node.classList.contains('q-dialog') ||
                    node.classList.contains('modal') ||
                    node.classList.contains('modal-backdrop') ||
                    node.classList.contains('modal-dialog') ||
                    node.classList.contains('v--modal-overlay')
                )) {{
                    scheduleModalCapture('modal');
                    return;
                }}
                if (node.querySelectorAll) {{
                    var dialogs = node.querySelectorAll(
                        '[role="dialog"], [role="alertdialog"], [aria-modal="true"], ' +
                        'dialog, .q-dialog, .modal-backdrop, .modal-dialog'
                    );
                    if (dialogs.length > 0) {{
                        scheduleModalCapture('modal');
                    }}
                }}
            }});
        }});
    }});
    if (document.documentElement) {{
        notifObserver.observe(document.documentElement, {{ childList: true, subtree: true }});
    }}
}})();
"""


INTERACTIVE_AX_ROLES = {"button", "link", "textbox", "combobox", "checkbox", "radio",
                        "menuitem", "tab", "switch", "slider", "spinbutton",
                        "alert", "status"}

SIDEBAR_SECTION_SELECTOR = ".q-item__section"
SIDEBAR_ICON_SELECTOR = ".q-icon, svg, i"
SIDEBAR_CANDIDATE_SELECTORS = [
    ".q-drawer .q-item",
    ".q-drawer [class*='q-item']",
    ".q-drawer a",
    ".q-drawer button",
    ".q-drawer [role='link']",
    ".q-drawer [role='button']",
    "[role='navigation'] a",
    "[role='navigation'] button",
    "nav a",
    "nav button",
    "[class*='sidebar'] a",
    "[class*='sidebar'] button",
    ".q-item__section",
]


def _page_tag_name(element):
    try:
        return str(element.evaluate("(node) => node.tagName") or "").upper()
    except Exception:
        return ""


def _capture_api_response_handler(session_id, response):
    """Capture API response metadata for endpoint extraction during Playwright session."""
    try:
        url = response.url
        # Filter for ConVue API endpoints (local dev and staging)
        is_convue_api = any(host in url for host in [
            "api.stagging.convue.com",
            "api.convue.com",
            "localhost",
            "127.0.0.1",
        ])
        if not is_convue_api:
            return

        # Extract path
        parsed_url = urllib.parse.urlparse(url)
        path = parsed_url.path

        # Only capture /api/ endpoints
        if "/api/" not in path:
            return
        
        # Skip recorder-internal endpoints (not part of ConVue API)
        if "/api/recording/" in path:
            return

        method = None
        status = None
        try:
            method = getattr(response.request, 'method', None)
        except Exception:
            method = None
        try:
            status = getattr(response, 'status', None)
        except Exception:
            status = None

        # Fallbacks
        method = method or 'GET'
        status = status or 0

        # Get the API path
        api_path = path[path.find("/api/"):]

        # Store in session endpoints map
        if session_id not in playwright_sessions:
            return

        endpoints = playwright_sessions[session_id].setdefault("captured_endpoints", {})
        key = f"{method}:{api_path}"

        if key not in endpoints:
            endpoints[key] = {
                "path": api_path,
                "method": method,
                "count": 0,
                "last_status": status,
                "last_seen": datetime.now().isoformat(),
            }

        endpoints[key]["count"] += 1
        endpoints[key]["last_status"] = status
        endpoints[key]["last_seen"] = datetime.now().isoformat()
    except Exception:
        pass


def _build_sidebar_section_selector(section_element):
    try:
        class_name = section_element.get_attribute("class") or ""
        if "q-item__section" not in class_name:
            return ""

        selector = section_element.evaluate("""(node) => {
            if (!(node.classList && node.classList.contains('q-item__section'))) {
                return '.q-item__section';
            }

            const parent = node.parentElement;
            const grandParent = parent && parent.parentElement;
            if (!parent || !grandParent) {
                return '.q-item__section';
            }

            const siblings = Array.from(grandParent.children);
            const parentIndex = siblings.indexOf(parent) + 1;
            if (parentIndex < 1) {
                return '.q-item__section';
            }

            return `${parent.tagName.toLowerCase()}:nth-child(${parentIndex}) > .q-item__section`;
        }""")

        return str(selector or ".q-item__section")
    except Exception:
        return ".q-item__section"


def _build_sidebar_icon_selector(section_selector, icon_element):
    try:
        icon_class = icon_element.get_attribute("class") or ""
        icon_tag = _page_tag_name(icon_element).lower()

        if "q-icon" in icon_class:
            icon_child = ".q-icon"
        elif icon_tag in {"svg", "i"}:
            icon_child = icon_tag
        else:
            return ""

        if not section_selector:
            section_selector = SIDEBAR_SECTION_SELECTOR

        return f"{section_selector} {icon_child}"
    except Exception:
        return ""


def _capture_sidebar_elements(page, last_click_selector=None):
    """Capture Quasar sidebar sections and icon nodes that are not in the AX tree."""
    sidebar_elements = []
    seen_selectors = set()

    try:
        sections = []
        for selector in SIDEBAR_CANDIDATE_SELECTORS:
            try:
                sections.extend(page.query_selector_all(selector))
            except Exception:
                continue
    except Exception:
        return sidebar_elements

    def _selector_matches(sel, click_sel):
        if not click_sel:
            return True
        try:
            return sel == click_sel or click_sel in sel or sel in click_sel
        except Exception:
            return False

    # If a last-click selector is available, resolve it from sessionStorage first so navigation doesn't clear it
    click_el = None
    if last_click_selector:
        try:
            click_el = page.query_selector(last_click_selector)
        except Exception:
            click_el = None

    if click_el:
        try:
            section_handle = click_el.evaluate_handle("""(el) => {
                const section = el.closest && el.closest('.q-item__section');
                if (section) return section;
                const wrapper = el.closest && el.closest('.q-item');
                if (wrapper) {
                    const nestedSection = wrapper.querySelector('.q-item__section');
                    if (nestedSection) return nestedSection;
                }
                return el;
            }""")
            sidebar_elements = []
            seen_selectors = set()
            target_section = section_handle.as_element() if section_handle else None
            if target_section:
                section_selector = _build_sidebar_section_selector(target_section)
                section_class = target_section.get_attribute("class") or ""
                section_text = (target_section.text_content() or "").strip()
                section_name = target_section.get_attribute("aria-label") or target_section.get_attribute("title") or section_text
                sidebar_elements.append({
                    "tag_name": "DIV",
                    "selector": section_selector or last_click_selector,
                    "text_content": section_name or section_text,
                    "role": target_section.get_attribute("role") or "",
                    "accessible_name": section_name or section_text,
                    "attributes": {
                        key: value for key, value in {
                            "class": section_class,
                            "role": target_section.get_attribute("role"),
                            "aria-label": target_section.get_attribute("aria-label"),
                            "data-testid": target_section.get_attribute("data-testid"),
                        }.items() if value
                    },
                    "pw": {
                        "css": f"locator({json.dumps(section_selector or last_click_selector)}).first"
                    },
                })

                try:
                    icon = target_section.query_selector(SIDEBAR_ICON_SELECTOR)
                except Exception:
                    icon = None
                if icon and icon.is_visible():
                    icon_selector = _build_sidebar_icon_selector(section_selector or last_click_selector, icon)
                    if icon_selector:
                        icon_class = icon.get_attribute("class") or ""
                        icon_name = icon.get_attribute("aria-label") or icon.get_attribute("title") or section_name or section_text or ""
                        sidebar_elements.append({
                            "tag_name": _page_tag_name(icon) or "I",
                            "selector": icon_selector,
                            "text_content": icon_name,
                            "role": icon.get_attribute("role") or "",
                            "accessible_name": icon_name,
                            "attributes": {
                                key: value for key, value in {
                                    "class": icon_class,
                                    "role": icon.get_attribute("role"),
                                    "aria-label": icon.get_attribute("aria-label"),
                                    "title": icon.get_attribute("title"),
                                    "data-testid": icon.get_attribute("data-testid"),
                                }.items() if value
                            },
                            "pw": {
                                "css": f"locator({json.dumps(icon_selector)}).first"
                            },
                        })
            return sidebar_elements
        except Exception:
            pass

    def _is_active_sidebar_element(node):
        try:
            return bool(node.evaluate("""(el) => {
                const chain = [el, el.parentElement, el.closest && el.closest('a,button,li,div')];
                for (const item of chain) {
                    if (!item) continue;
                    const className = (item.className || '').toString();
                    const ariaCurrent = item.getAttribute && item.getAttribute('aria-current');
                    const ariaSelected = item.getAttribute && item.getAttribute('aria-selected');
                    if (
                        className.includes('q-router-link--active') ||
                        className.includes('q-item--active') ||
                        className.includes('active') ||
                        ariaCurrent === 'page' ||
                        ariaSelected === 'true'
                    ) {
                        return true;
                    }
                }
                return false;
            }"""))
        except Exception:
            return False

    def _matches_click_target(candidate_el):
        if not last_click_selector:
            return True
        if click_el is None:
            return False
        try:
            return bool(candidate_el.evaluate("(node, clickNode) => node === clickNode || node.contains(clickNode) || clickNode.contains(node)", click_el))
        except Exception:
            return False

    for section in sections:
        try:
            if not section.is_visible():
                continue

            section_selector = _build_sidebar_section_selector(section)
            section_class = section.get_attribute("class") or ""
            section_text = (section.text_content() or "").strip()
            section_name = section.get_attribute("aria-label") or section.get_attribute("title") or section_text
            # Prefer the exact clicked node when available; otherwise keep only the active sidebar item.
            record_section = False
            if click_el:
                record_section = _matches_click_target(section)
            else:
                record_section = _is_active_sidebar_element(section)

            if section_selector and section_selector not in seen_selectors and record_section:
                seen_selectors.add(section_selector)
                sidebar_elements.append({
                    "tag_name": "DIV",
                    "selector": section_selector,
                    "text_content": section_name or section_text,
                    "role": section.get_attribute("role") or "",
                    "accessible_name": section_name or section_text,
                    "attributes": {
                        key: value for key, value in {
                            "class": section_class,
                            "role": section.get_attribute("role"),
                            "aria-label": section.get_attribute("aria-label"),
                            "data-testid": section.get_attribute("data-testid"),
                        }.items() if value
                    },
                    "pw": {
                        "css": f"locator({json.dumps(section_selector)}).first"
                    },
                })

            try:
                icon = section.query_selector(SIDEBAR_ICON_SELECTOR)
            except Exception:
                icon = None

            if not icon or not icon.is_visible():
                continue

            icon_selector = _build_sidebar_icon_selector(section_selector, icon)
            if not icon_selector or icon_selector in seen_selectors:
                continue

            # Prefer the exact clicked node when available; otherwise keep only icons inside the active sidebar item.
            record_icon = False
            if click_el:
                record_icon = _matches_click_target(icon)
            else:
                record_icon = _is_active_sidebar_element(section)

            if not record_icon:
                continue

            seen_selectors.add(icon_selector)
            icon_class = icon.get_attribute("class") or ""
            icon_text = (icon.text_content() or "").strip()
            icon_name = icon.get_attribute("aria-label") or icon.get_attribute("title") or section_name or section_text or icon_text

            sidebar_elements.append({
                "tag_name": _page_tag_name(icon) or "I",
                "selector": icon_selector,
                "text_content": icon_name,
                "role": icon.get_attribute("role") or "",
                "accessible_name": icon_name,
                "attributes": {
                    key: value for key, value in {
                        "class": icon_class,
                        "role": icon.get_attribute("role"),
                        "aria-label": icon.get_attribute("aria-label"),
                        "title": icon.get_attribute("title"),
                        "data-testid": icon.get_attribute("data-testid"),
                    }.items() if value
                },
                "pw": {
                    "css": f"locator({json.dumps(icon_selector)}).first"
                },
            })
        except Exception:
            continue

    return sidebar_elements


def _cdp_capture_snapshot(page, session_id, reason="cdp"):
    """Capture snapshot using CDP accessibility tree for accurate Playwright locators."""
    try:
        cdp = page.context.new_cdp_session(page)
    except Exception:
        return None

    try:
        ax_tree = cdp.send("Accessibility.getFullAXTree")
    except Exception:
        return None

    page_info = page.evaluate("""() => ({
        url: document.URL,
        title: document.title || 'Untitled Page',
        forms: document.querySelectorAll('form').length,
        inputs: document.querySelectorAll('input').length,
        buttons: document.querySelectorAll('button').length,
        links: document.querySelectorAll('a').length,
    })""")

    elements = []
    seen_ax_backend = set()  # backend DOM node IDs already processed by AX tree
    seen_ax_selectors = set()  # CSS selectors seen by AX tree (for JS supplement dedup)

    for ax_node in ax_tree.get("nodes", []):
        role = ax_node.get("role", {}).get("value", "")
        name = ax_node.get("name", {}).get("value", "")
        backend_id = ax_node.get("backendDOMNodeId", "")

        # Sanitize name from AX tree: strip icon fonts, non-breaking spaces, extra whitespace
        if name:
            name = re.sub(r'[\ue000-\uf8ff\u00a0\u200b\ufeff]', '', name)
            name = re.sub(r'\s+', ' ', name).strip()

        if role not in INTERACTIVE_AX_ROLES:
            continue
        if not backend_id:
            continue

        dom = cdp.send("DOM.describeNode", {"backendNodeId": backend_id})
        dom_node = dom.get("node", {})
        attrs_list = dom_node.get("attributes", [])
        attrs = {attrs_list[i]: attrs_list[i + 1] for i in range(0, len(attrs_list), 2)}
        tag = dom_node.get("nodeName", "").lower()
        text = attrs.get("text", "") or dom_node.get("nodeValue", "") or ""
        if not text and role in ("alert", "status"):
            try:
                outer = cdp.send("DOM.getOuterHTML", {"backendNodeId": backend_id})
                html_text = outer.get("outerHTML", "")
                inner = re.sub(r'<[^>]+>', ' ', html_text).strip()
                inner = re.sub(r'\s+', ' ', inner)
                if inner:
                    text = inner[:120]
            except Exception:
                pass

        # Sanitize text: strip icon fonts, non-breaking spaces, extra whitespace
        if text:
            text = re.sub(r'[\ue000-\uf8ff\u00a0\u200b\ufeff]', '', text)
            text = re.sub(r'&nbsp;', ' ', text)
            text = re.sub(r'\s+', ' ', text).strip()

        # For icon-only buttons with no accessible name, extract icon class from child elements
        icon_class = ""
        fa_icon_selector = ""
        icon_name = ""
        if not name and not text and tag in ("button", "a") and role in ("button", "link", ""):
            try:
                outer = cdp.send("DOM.getOuterHTML", {"backendNodeId": backend_id})
                outer_html = outer.get("outerHTML", "")
                icon_cls_match = re.search(r'<i[^>]*class="([^"]*?(?:fa-[a-z-]+|material-icons)[^"]*)"', outer_html, re.IGNORECASE)
                if icon_cls_match:
                    icon_class = icon_cls_match.group(1).strip()
                    # Skip Font Awesome style prefixes (fa-solid, fa-regular, etc.), take actual icon name
                    fa_styles = {"fa-solid", "fa-regular", "fa-light", "fa-thin", "fa-duotone", "fa-brands"}
                    fa_names = [c for c in icon_class.split() if c.startswith('fa-') and c not in fa_styles]
                    if fa_names:
                        icon_name = fa_names[0].replace('fa-', '').replace('-', ' ')
                        fa_icon_selector = fa_names[0]  # e.g. "fa-copy"
                    else:
                        # Material icon: check for text content
                        icon_text_match = re.search(r'<i[^>]*>([^<]+)</i>', outer_html)
                        icon_name = icon_text_match.group(1).strip() if icon_text_match else ""
                    if icon_name and not name:
                        name = icon_name
                        text = icon_name
            except Exception:
                pass

        elem_id = attrs.get("id", "")
        elem_text = name or text or attrs.get("placeholder", "")

        sel = ""
        if elem_id:
            sel = f"#{elem_id}"
        elif attrs.get("data-testid"):
            sel = f"[data-testid=\"{attrs['data-testid']}\"]"
        elif attrs.get("type"):
            sel = f"{tag}[type=\"{attrs['type']}\"]"
        elif attrs.get("name"):
            sel = f"{tag}[name=\"{attrs['name']}\"]"
        elif attrs.get("class"):
            cls = attrs["class"].strip()
            first_cls = cls.split()[0] if cls.split() else ""
            if first_cls and first_cls.replace("-", "_").replace("_", "").isalnum():
                sel = f"{tag}.{first_cls}"
            else:
                sel = tag
        else:
            sel = tag

        # Make selector more specific with text content for interactive elements.
        # Exclude BUTTON to avoid text-based button selectors.
        if sel and sel.count(':') == 0 and elem_text and tag in ('a', 'label', 'span', 'div', 'input'):
            safe_text = elem_text.strip().replace("'", "\\'")
            if len(safe_text) > 1:
                sel = f"{sel}:has-text('{safe_text[:50]}')"

        # For Font Awesome icon-only buttons, override with working icon-class selector
        if fa_icon_selector and tag in ('button', 'a'):
            sel = f"button.btn-action:has(i.{fa_icon_selector})"

        # Generate pw (Playwright locator) for this element
        pw = {}
        if fa_icon_selector:
            pw = {"css": f"page.locator('{sel}')"}
        elif icon_name and not fa_icon_selector and tag in ('button',) and role == "button":
            mat_sel = f'button.btn-action:has-text("{icon_name}")'
            sel = mat_sel
            pw = {"css": f"page.locator('{sel}')"}
        elif role and elem_text:
            clean_text = elem_text.strip().replace("'", "\\'")[:80]
            pw = {"role": f"getByRole('{role}', {{ name: '{clean_text}' }})"}

        elements.append({
            "tag_name": tag.upper(),
            "selector": sel,
            "text_content": name or text or attrs.get("placeholder", ""),
            "role": role,
            "accessible_name": name,
            "attributes": {k: v for k, v in attrs.items() if k in (
                "type", "placeholder", "aria-label", "data-testid", "href", "name", "id")},
            "pw": pw,
        })

    # Supplement with JS DOM query to capture off-screen elements missed by AX tree
    try:
        dom_elements = page.evaluate("""() => {
            const selectors = [
                'button', 'a', 'input', 'textarea', 'select',
                '[role="button"]', '[role="link"]', '[role="menuitem"]',
                '[role="tab"]', '[role="checkbox"]', '[role="radio"]',
                '[role="combobox"]', '[role="textbox"]', '[role="option"]',
                '[role="switch"]', '[role="slider"]', '[role="listbox"]',
                '.q-item', '.q-item__section', '.q-btn', '.q-field',
                'label[for]', '[onclick]', '[contenteditable]'
            ];
            const items = [];
            const found = new Set();
            selectors.forEach(sel => {
                document.querySelectorAll(sel).forEach(el => {
                    let selector = (function(elem) {
                        if (elem.id) return '#' + elem.id;
                        const testid = elem.getAttribute('data-testid');
                        if (testid) return '[data-testid=\"' + testid + '\"]';
                        const tag = elem.tagName.toLowerCase();
                        const cls = elem.getAttribute('class');
                        if (cls) {
                            const first = cls.trim().split(/\\s+/)[0];
                            if (first && /^[\\w-]+$/.test(first))
                                return tag + '.' + first;
                        }
                        return tag;
                    })(el);
                    let text = (el.textContent || '').trim().substring(0, 120);
                    const tag = el.tagName.toLowerCase();
                    let faIconClass = '';
                    // For icon-only buttons, extract icon class for differentiation
                    if (!text && (tag === 'button' || el.getAttribute('role') === 'button')) {
                        const iconEl = el.querySelector('i, span.material-icons, span.q-icon');
                        if (iconEl) {
                            const iconCls = iconEl.getAttribute('class') || '';
                            // Skip Font Awesome style prefixes, take actual icon name
                            const faPrefixes = ['fa-solid', 'fa-regular', 'fa-light', 'fa-thin', 'fa-duotone', 'fa-brands'];
                            const faNames = iconCls.split(/\\s+/).filter(c => c.startsWith('fa-') && !faPrefixes.includes(c));
                            const iconText = iconEl.textContent.trim();
                            if (faNames.length > 0) {
                                text = faNames[0].replace('fa-', '').replace(/-/g, ' ');
                                faIconClass = faNames[0];
                            } else if (iconText) {
                                text = iconText;
                            }
                        }
                    }
                    if (faIconClass) {
                        selector = 'button.btn-action:has(i.' + faIconClass + ')';
                    } else if (text && !selector.includes(':has-text') && !selector.startsWith('#') && !selector.startsWith('[data-testid') && ['a','label','span','div'].includes(tag)) {
                        selector += ':has-text(\'' + text.substring(0, 50).replace(/'/g, "\\\\'") + '\')';
                    }
                    if (!found.has(selector)) {
                        found.add(selector);
                        items.push({
                            selector: selector,
                            tag: tag,
                            text: text,
                            role: el.getAttribute('role') || '',
                            aria_label: el.getAttribute('aria-label') || '',
                            placeholder: el.getAttribute('placeholder') || '',
                            testid: el.getAttribute('data-testid') || '',
                            id: el.getAttribute('id') || '',
                            name: el.getAttribute('name') || '',
                            type: el.getAttribute('type') || '',
                            href: el.getAttribute('href') || '',
                            class: el.getAttribute('class') || '',
                        });
                    }
                });
            });
            return items;
        }""")
        seen_dom_selectors = set()
        for el in dom_elements:
            sel = el.get("selector", "")
            if sel and sel not in seen_ax_selectors and sel not in seen_dom_selectors:
                seen_dom_selectors.add(sel)
                tag = el.get("tag", "")
                role = el.get("role", "") or ""
                text = el.get("text", "") or el.get("aria_label", "") or ""
                pw = {}
                if el.get("testid"):
                    pw["test_id"] = f"getByTestId('{el['testid']}')"
                elif role and text:
                    pw["role"] = f"getByRole('{role}', {{ name: '{text.replace(chr(39), chr(92)+chr(39))}' }})"
                elif role:
                    pw["role"] = f"getByRole('{role}')"
                elif sel:
                    pw["css"] = f"page.locator('{sel}')"
                attrs = {}
                for k in ("type", "placeholder", "aria-label", "data-testid", "href", "name", "id"):
                    v = el.get(k)
                    if v:
                        attrs[k] = v
                elements.append({
                    "tag_name": tag.upper(),
                    "selector": sel,
                    "text_content": text,
                    "role": role,
                    "accessible_name": el.get("aria_label", "") or text,
                    "attributes": attrs,
                    "pw": pw,
                })
    except Exception:
        pass

    # Capture tooltip text from QTooltips by auto-hovering icon buttons (cached per page URL)
    try:
        cache_key = f"{session_id}:{page_info.get('url', '')}"
        if cache_key in tooltip_cache:
            tooltip_map = tooltip_cache[cache_key]
        else:
            tooltip_map = page.evaluate("""() => {
                const map = {};
                const stylePrefixes = ['fa','fa-solid','fa-regular','fa-light','fa-thin','fa-duotone','fa-brands'];
                document.querySelectorAll('button.btn-action').forEach(btn => {
                    const icon = btn.querySelector('i.q-icon');
                    if (!icon) return;
                    const iconCls = icon.getAttribute('class') || '';
                    const parts = iconCls.split(/\\s+/).filter(c => c.startsWith('fa-'));
                    const iconName = parts.filter(p => !stylePrefixes.includes(p))[0] || '';
                    const matIconText = icon.textContent.trim();
                    const key = iconName || (matIconText || iconCls);
                    if (!map[key]) {
                        map[key] = { count: 0 };
                    }
                    map[key].count++;
                });
                return map;
            }""")
            if tooltip_map:
                import time as _time
                for icon_key, info in tooltip_map.items():
                    try:
                        loc = page.locator(f"button.btn-action:has(i.{icon_key.replace('-', '\\-')})").first
                        if loc.count() == 0:
                            loc = page.locator(f"button.btn-action").filter(has_text=icon_key).first
                            if loc.count() == 0:
                                continue
                        loc.scroll_into_view_if_needed()
                        _time.sleep(0.1)
                        loc.hover()
                        _time.sleep(0.6)
                        tip_text = page.evaluate("""() => {
                            const tips = document.querySelectorAll('.q-tooltip--style');
                            for (const t of tips) {
                                if (t.style.visibility === 'visible') {
                                    return (t.textContent || '').trim();
                                }
                            }
                            return '';
                        }""")
                        if tip_text:
                            info["tooltip"] = tip_text
                    except Exception:
                        pass
            found = any(v.get("tooltip") for v in tooltip_map.values()) if tooltip_map else False
            if found:
                tooltip_cache[cache_key] = tooltip_map
        if tooltip_map:
            for e in elements:
                e_text = e.get("text_content", "").strip().lower()
                if not e_text or e.get("tooltip_text"):
                    continue
                for icon_key, info in tooltip_map.items():
                    tip = info.get("tooltip", "")
                    if not tip:
                        continue
                    icon_name = icon_key.replace('fa-', '').replace('-', ' ').strip()
                    if icon_name and icon_name == e_text:
                        e["tooltip_text"] = tip
                        break
    except Exception:
        pass

    # Capture row context for icon buttons to disambiguate by row (e.g. "delete button for Aldi")
    try:
        row_context_data = page.evaluate("""() => {
            const result = [];
            const buttons = document.querySelectorAll('button.btn-action');
            const stylePrefixes = ['fa','fa-solid','fa-regular','fa-light','fa-thin','fa-duotone','fa-brands'];
            buttons.forEach(btn => {
                const tr = btn.closest('tr');
                if (!tr) return;
                const cells = Array.from(tr.querySelectorAll('td')).map(td => td.textContent.trim()).filter(Boolean);
                let text = (btn.textContent || '').trim();
                if (!text) {
                    const icon = btn.querySelector('i');
                    if (icon) {
                        const iconCls = icon.getAttribute('class') || '';
                        const faNames = iconCls.split(/\\\\s+/).filter(c => c.startsWith('fa-') && !stylePrefixes.includes(c));
                        const iconTxt = (icon.textContent || '').trim();
                        if (faNames.length > 0) {
                            text = faNames[0].replace('fa-', '').replace(/-/g, ' ');
                        } else if (iconTxt) {
                            text = iconTxt;
                        }
                    }
                }
                if (text) {
                    result.push({text: text.toLowerCase(), cells: cells.slice(1, 6)});
                }
            });
            return result;
        }""")
        if row_context_data:
            text_counters = {}
            for e in elements:
                e_text = e.get("text_content", "").strip().lower()
                if not e_text:
                    continue
                text_counters[e_text] = text_counters.get(e_text, 0)
                nth = text_counters[e_text]
                matches = [r for r in row_context_data if r.get("text", "") == e_text]
                if matches and nth < len(matches):
                    e["row_context"] = matches[nth].get("cells", [])
                text_counters[e_text] += 1
    except Exception:
        import traceback as _tb
        _tb.print_exc()

    # Read last click selector from the page (set by injected capture script) and filter sidebar captures
    last_click_selector = None
    try:
        last_click_selector = page.evaluate("""() => {
            try {
                const stored = sessionStorage.getItem('__cv_last_click');
                if (stored) {
                    const parsed = JSON.parse(stored);
                    return parsed && parsed.selector ? parsed.selector : null;
                }
            } catch (e) {}
            return (window.__cv_last_click && window.__cv_last_click.selector) ? window.__cv_last_click.selector : null;
        }""")
    except Exception:
        last_click_selector = None

    for sidebar_element in _capture_sidebar_elements(page, last_click_selector=last_click_selector):
        selector = sidebar_element.get("selector", "")
        if selector and selector not in seen_ax_selectors:
            seen_ax_selectors.add(selector)
            elements.append(sidebar_element)

    # Capture interactive elements inside visible dialogs/popups (Quasar QDialog, etc.)
    try:
        _capture_dialog_elements(page, elements, seen_ax_selectors)
    except Exception:
        pass

    # Read and clear interaction log from the page (tracked by injected capture script)
    interaction_log = []
    try:
        interaction_log = page.evaluate("""() => {
            var log = window.__cv_interaction_log || [];
            window.__cv_interaction_log = [];
            return log;
        }""")
        if not isinstance(interaction_log, list):
            interaction_log = []
    except Exception:
        interaction_log = []

    snapshot = {
        "url": page_info["url"],
        "title": page_info["title"],
        "timestamp": datetime.now().isoformat(),
        "element_count": len(elements),
        "elements": elements,
        "page_structure": {
            "forms": page_info["forms"],
            "inputs": page_info["inputs"],
            "buttons": page_info["buttons"],
            "links": page_info["links"],
        },
        "capture_reason": reason,
        "interaction_log": interaction_log,
    }

    screenshot_bytes = page.screenshot(type="png", full_page=False)

    return snapshot, screenshot_bytes


def _capture_dialog_elements(page, elements, seen_selectors):
    """Capture interactive elements inside visible dialogs/popups (Quasar QDialog, etc.)."""
    for dialog_selector in (".q-dialog", ".q-menu", ".q-popup"):
        dialogs = page.query_selector_all(dialog_selector)
        for dialog in dialogs:
            try:
                if not dialog.evaluate("(d) => d.getClientRects().length > 0"):
                    continue
            except Exception:
                continue
            # Query interactive children inside this visible dialog
            child_selectors = [
                "button", "a", "input", "textarea", "select",
                ".q-checkbox", ".q-radio", "[role='checkbox']", "[role='radio']",
                ".q-btn", "[role='button']",
                "[role='tab']", "[role='switch']", "[role='slider']",
            ]
            for child_sel in child_selectors:
                children = dialog.query_selector_all(child_sel)
                for child in children:
                    try:
                        tag = (child.evaluate("(n) => n.tagName") or "").upper()
                        text = (child.text_content() or "").strip()
                        role = child.get_attribute("role") or ""
                        aria_label = child.get_attribute("aria-label") or ""

                        attrs = {}
                        for k in ("type", "name", "id", "class", "placeholder", "data-testid"):
                            v = child.get_attribute(k)
                            if v:
                                attrs[k] = v

                        testid = attrs.get("data-testid", "")
                        elem_id = attrs.get("id", "")
                        cls = attrs.get("class", "")

                        sel = ""
                        if testid:
                            sel = f'[data-testid="{testid}"]'
                        elif elem_id:
                            sel = f"#{elem_id}"
                        elif cls:
                            first_cls = cls.split()[0]
                            if first_cls and first_cls.replace("-", "_").replace("_", "").isalnum():
                                sel = f"{tag.lower()}.{first_cls}"
                            else:
                                sel = tag.lower()
                        else:
                            sel = tag.lower()

                        if text and not sel.startswith("#") and not sel.startswith("[data-test") and tag.lower() in ('a', 'label', 'span', 'div', 'button', 'input'):
                            safe_text = text.replace("'", "\\'")[:50]
                            if len(safe_text) > 1:
                                sel = f"{sel}:has-text('{safe_text}')"

                        if sel in seen_selectors:
                            continue
                        seen_selectors.add(sel)

                        pw = {}
                        if role and (aria_label or text):
                            clean = (aria_label or text).replace("'", "\\'")[:80]
                            pw = {"role": f"getByRole('{role}', {{ name: '{clean}' }})"}
                        elif testid:
                            pw = {"test_id": f"getByTestId('{testid}')"}
                        elif role:
                            pw = {"role": f"getByRole('{role}')"}
                        else:
                            pw = {"css": f"page.locator('{sel}')"}

                        elements.append({
                            "tag_name": tag,
                            "selector": sel,
                            "text_content": text,
                            "role": role,
                            "accessible_name": aria_label or text,
                            "attributes": {k: v for k, v in attrs.items() if k in (
                                "type", "placeholder", "aria-label", "data-testid", "href", "name", "id")},
                            "pw": pw,
                            "in_dialog": True,
                        })
                    except Exception:
                        pass


def _start_playwright_session(session_id, url, headless=False):
    """Start a Playwright headed browser and navigate to URL with capture script injected."""
    if not _PLAYWRIGHT_AVAILABLE:
        return False, "Playwright is not installed"

    def _run(sid, target_url):
        try:
            pw = sync_playwright().start()
            browser = pw.chromium.launch(headless=headless, args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
            ])
            context = browser.new_context(
                no_viewport=True,
                ignore_https_errors=True,
                java_script_enabled=True,
            )
            page = context.new_page()
            capture_script = _get_playwright_capture_script(sid)
            page.add_init_script(capture_script)

            page.on("close", lambda: _CAPTURE_SCRIPT_ACTIVE.clear())
            page.on("response", lambda response: _capture_api_response_handler(sid, response))

            cmd_event = threading.Event()
            data = playwright_sessions.get(sid, {})
            data["playwright"] = pw
            data["browser"] = browser
            data["page"] = page
            data["context"] = context
            data["capture_queue"] = []
            data["cmd_event"] = cmd_event
            data["modal_last_trigger"] = 0.0
            playwright_sessions[sid] = data

            page.goto(target_url, wait_until="domcontentloaded", timeout=60000)

            # Ensure screenshots directory for this session
            screenshots_dir = os.path.join(BASE_DIR, "..", "snapshots", "sessions", sid, "screenshots")
            os.makedirs(screenshots_dir, exist_ok=True)

            # Command loop: process capture/stop/screenshot commands from the queue on this thread
            while True:
                cmd_event.wait(timeout=2)
                cmd_event.clear()
                queue = data.get("capture_queue", [])
                while queue:
                    cmd = queue.pop(0)
                    if cmd == "stop":
                        return
                    elif cmd == "capture" or (isinstance(cmd, dict) and cmd.get("cmd") == "capture_cdp"):
                        try:
                            if not page.is_closed():
                                reason = cmd.get("reason", "cdp") if isinstance(cmd, dict) else "cdp"
                                result = _cdp_capture_snapshot(page, sid, reason=reason)
                                if result:
                                    snapshot_data, screenshot_bytes = result
                                    payload = json.dumps({
                                        "session_id": sid,
                                        "url": snapshot_data["url"],
                                        "snapshot": snapshot_data,
                                    }).encode()
                                    req = urllib.request.Request(
                                        f"http://127.0.0.1:5001/api/recording/capture",
                                        data=payload,
                                        headers={"Content-Type": "application/json"},
                                    )
                                    resp = urllib.request.urlopen(req)
                                    resp_data = json.loads(resp.read())
                                    shot_id = resp_data.get("snapshot_id", "")
                                    if shot_id and screenshot_bytes:
                                        shot_path = os.path.join(screenshots_dir, f"{shot_id}.png")
                                        with open(shot_path, "wb") as f:
                                            f.write(screenshot_bytes)
                        except Exception:
                            pass
                    elif isinstance(cmd, dict) and cmd.get("cmd") == "screenshot":
                        try:
                            if not page.is_closed():
                                shot_id = cmd.get("snapshot_id", "unknown")
                                shot_bytes = page.screenshot(type="png", full_page=False)
                                shot_path = os.path.join(screenshots_dir, f"{shot_id}.png")
                                with open(shot_path, "wb") as f:
                                    f.write(shot_bytes)
                        except Exception:
                            pass

                # Modal detection polling: check for visible q-dialog every ~2s
                try:
                    if not page.is_closed():
                        now = time.time()
                        if now - data["modal_last_trigger"] >= 3.0:
                            modal_visible = page.evaluate("""() => {
                                const d = document.querySelector('.q-dialog');
                                return d && d.getClientRects().length > 0;
                            }""")
                            if modal_visible:
                                data["modal_last_trigger"] = now
                                data["capture_queue"].append({"cmd": "capture_cdp", "reason": "modal"})
                                cmd_event.set()
                except Exception:
                    pass
        except Exception as e:
            import traceback
            traceback.print_exc()
            if sid in active_sessions:
                active_sessions[sid]["status"] = "error"
                active_sessions[sid]["error"] = str(e)

    thread = threading.Thread(target=_run, args=(session_id, url), daemon=True)
    thread.start()

    data = playwright_sessions.get(session_id, {})
    data["thread"] = thread
    playwright_sessions[session_id] = data

    return True, "Playwright session started"


def _stop_playwright_session(session_id):
    """Stop and cleanup a Playwright session."""
    pw_data = playwright_sessions.pop(session_id, None)
    if pw_data:
        try:
            pw_data["capture_queue"].append("stop")
            pw_data["cmd_event"].set()
        except Exception:
            pass
        try:
            if pw_data.get("page") and not pw_data["page"].is_closed():
                pw_data["page"].close()
        except Exception:
            pass
        try:
            if pw_data.get("context"):
                pw_data["context"].close()
        except Exception:
            pass
        try:
            if pw_data.get("browser"):
                pw_data["browser"].close()
        except Exception:
            pass
        try:
            if pw_data.get("playwright"):
                pw_data["playwright"].stop()
        except Exception:
            pass
        _CAPTURE_SCRIPT_ACTIVE.clear()
        return True
    return False


def _build_proxy_url(session_id, target_url):
    return f"/api/recording/proxy?session_id={urllib.parse.quote(session_id)}&target_url={urllib.parse.quote(target_url, safe='')}"


def _rewrite_html_resource_urls(html, target_url, session_id):
    """Rewrite asset/form/link URLs in HTML so they load through the recorder proxy."""
    url_attrs = ("src", "href", "action", "poster")

    def _should_skip(raw_url):
        if not raw_url:
            return True
        lowered = raw_url.lower()
        return (
            lowered.startswith("#")
            or lowered.startswith("data:")
            or lowered.startswith("blob:")
            or lowered.startswith("javascript:")
            or lowered.startswith("mailto:")
            or lowered.startswith("tel:")
            or lowered.startswith("/api/recording/proxy?")
        )

    def _rewrite_attr_value(attr_name, raw_url, quote):
        raw_url = raw_url.strip()

        if _should_skip(raw_url):
            return None

        absolute_url = urllib.parse.urljoin(target_url, raw_url)
        parsed = urllib.parse.urlparse(absolute_url)
        if parsed.scheme not in {"http", "https"}:
            return None

        proxied_url = _build_proxy_url(session_id, absolute_url)
        return f'{attr_name}={quote}{html_lib.escape(proxied_url, quote=True)}{quote}'

    def _replace_quoted_attr(match):
        rewritten = _rewrite_attr_value(match.group(1), match.group(3), match.group(2))
        return rewritten if rewritten is not None else match.group(0)

    def _replace_unquoted_attr(match):
        rewritten = _rewrite_attr_value(match.group(1), match.group(2), '"')
        return rewritten if rewritten is not None else match.group(0)

    quoted_pattern = re.compile(r'\b(' + "|".join(url_attrs) + r')=(["\'])(.*?)\2', re.IGNORECASE)
    unquoted_pattern = re.compile(r'\b(' + "|".join(url_attrs) + r')=([^"\'\s>]+)', re.IGNORECASE)
    html = quoted_pattern.sub(_replace_quoted_attr, html)
    html = unquoted_pattern.sub(_replace_unquoted_attr, html)
    return html


_JS_REDIRECT_RE = re.compile(
    r'''(?:
        (?:window|document|top|self|parent)?\.?location(?:\.href)?\s*=\s*['"]([^'"]+)['"]
        |
        (?:window|document|top|self|parent)?\.?location\s*\.\s*(?:assign|replace)\s*\(\s*['"]([^'"]+)['"]\s*\)
    )''',
    re.IGNORECASE | re.VERBOSE
)
_META_REFRESH_RE = re.compile(
    r'<meta[\s\S]*?http-equiv[\s=]+["\']?refresh["\']?[\s\S]*?content\s*=\s*["\']\d*;?\s*url\s*=\s*["\']?([^"\' >]+)["\']?',
    re.IGNORECASE
)


def _detect_js_redirect(html, current_url):
    """Detect a JS redirect (location.href = url, location.assign/replace) in HTML and return the resolved URL."""
    match = _JS_REDIRECT_RE.search(html)
    if not match:
        return None
    raw_url = (match.group(1) or match.group(2) or '').strip()
    if not raw_url:
        return None
    resolved = urllib.parse.urljoin(current_url, raw_url)
    return resolved


def _detect_meta_refresh(html, current_url):
    """Detect a <meta http-equiv=refresh content='0; url=...'> redirect."""
    match = _META_REFRESH_RE.search(html)
    if not match:
        return None
    raw_url = match.group(1).strip()
    resolved = urllib.parse.urljoin(current_url, raw_url)
    return resolved


def _inject_proxy_bridge(html, target_url, session_id):
    html = _rewrite_html_resource_urls(html, target_url, session_id)

    # Strip CSP meta tags that block inline bridge script
    # Handle multi-line, any quoting (quoted + unquoted HTML5 attrs), case-insensitive
    csp_meta = re.compile(
        r'<meta[\s\S]*?Content-Security-Policy[\s\S]*?>',
        re.IGNORECASE
    )
    html = csp_meta.sub('', html)
    x_csp_meta = re.compile(
        r'<meta[\s\S]*?X-Content-Security-Policy[\s\S]*?>',
        re.IGNORECASE
    )
    html = x_csp_meta.sub('', html)
    bridge_script = f"""
<script>
try {{
(function() {{
    const sessionId = {json.dumps(session_id)};
    const proxiedUrl = {json.dumps(target_url)};
    const appOrigin = new URL(proxiedUrl).origin;
    const proxyPrefix = '/api/recording/proxy?session_id=' + encodeURIComponent(sessionId) + '&target_url=';

    // Fix the URL path for SPA routing — SPAs read window.location to determine the route
    try {{
        var _tu = new URL(proxiedUrl);
        var _newPath = _tu.pathname + _tu.search + _tu.hash;
        if (_newPath !== window.location.pathname + window.location.search + window.location.hash) {{
            history.replaceState(null, '', _newPath);
        }}
    }} catch(e) {{}}

    function sendLog(level, message, extra) {{
        window.parent.postMessage({{
            type: 'recorder:log',
            sessionId,
            level,
            message,
            extra: extra || null,
            timestamp: new Date().toISOString()
        }}, '*');
    }}

    function toAbsoluteUrl(url) {{
        try {{
            return new URL(url, proxiedUrl).toString();
        }} catch (error) {{
            return '';
        }}
    }}

    function toProxyUrl(url) {{
        const absoluteUrl = toAbsoluteUrl(url);
        if (!absoluteUrl) return '';
        return proxyPrefix + encodeURIComponent(absoluteUrl);
    }}

    function shouldProxyRuntimeUrl(url) {{
        if (!url) return false;
        if (typeof url !== 'string') return true;
        if (url.startsWith('data:') || url.startsWith('blob:') || url.startsWith('javascript:') || url.startsWith('mailto:') || url.startsWith('tel:')) {{
            return false;
        }}
        return true;
    }}

    function makeSelector(element) {{
        if (!element || !element.tagName) return 'unknown';
        if (element.dataset && element.dataset.testid) return `[data-testid="${{element.dataset.testid}}"]`;
        if (element.id) return `#${{element.id}}`;
        const role = element.getAttribute('role');
        const ariaLabel = element.getAttribute('aria-label');
        if (role && ariaLabel) return `[role="${{role}}"][aria-label="${{ariaLabel}}"]`;
        if (element.tagName === 'A' && element.textContent) {{
            const text = element.textContent.trim().replace(/'/g, "\\\\'");
            if (text) return `${{element.tagName.toLowerCase()}}:has-text('${{text.slice(0, 40)}}')`;
        }}
        const type = element.getAttribute('type');
        const name = element.getAttribute('name');
        if (type) return `${{element.tagName.toLowerCase()}}[type="${{type}}"]`;
        if (name) return `${{element.tagName.toLowerCase()}}[name="${{name}}"]`;
        return element.tagName.toLowerCase();
    }}

    function isVisible(element) {{
        const rect = element.getBoundingClientRect();
        const style = window.getComputedStyle(element);
        return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
    }}

    function captureSnapshot(reason) {{
        const selectorList = [
            'button', 'a', 'input', 'textarea', 'select',
            '[role="button"]', '[role="link"]', '[role="menuitem"]',
            '[role="tab"]', '[role="checkbox"]', '[role="radio"]', 'label'
        ];
        const unique = new Set();
        const elements = [];
        let totalFound = 0;
        let hiddenFound = 0;

        selectorList.forEach((selector) => {{
            document.querySelectorAll(selector).forEach((element, index) => {{
                if (unique.has(element)) return;
                unique.add(element);
                totalFound++;
                if (!isVisible(element)) {{ hiddenFound++; return; }}
                const rect = element.getBoundingClientRect();
                const attributes = {{
                    type: element.getAttribute('type'),
                    name: element.getAttribute('name'),
                    id: element.getAttribute('id'),
                    class: element.getAttribute('class'),
                    placeholder: element.getAttribute('placeholder'),
                    value: element.value || element.getAttribute('value'),
                    href: element.getAttribute('href'),
                    'data-testid': element.getAttribute('data-testid')
                }};

                Object.keys(attributes).forEach((key) => {{
                    if (attributes[key] == null || attributes[key] === '') delete attributes[key];
                }});

                elements.push({{
                    selector: makeSelector(element),
                    role: element.getAttribute('role'),
                    accessible_name: element.getAttribute('aria-label') || element.labels?.[0]?.textContent?.trim() || element.textContent?.trim() || '',
                    tag_name: element.tagName,
                    text_content: (element.textContent || '').trim().slice(0, 100),
                    attributes,
                    is_visible: true,
                    is_enabled: !element.disabled,
                    bounding_box: {{
                        x: rect.x,
                        y: rect.y,
                        width: rect.width,
                        height: rect.height
                    }},
                    parent_selector: element.parentElement ? makeSelector(element.parentElement) : null,
                    index_in_parent: index
                }});
            }});
        }});

        const snapshot = {{
            url: proxiedUrl,
            title: document.title || 'Untitled Page',
            timestamp: new Date().toISOString(),
            viewport_size: {{
                width: window.innerWidth,
                height: window.innerHeight
            }},
            element_count: elements.length,
            elements,
            page_structure: {{
                headings: document.querySelectorAll('h1, h2, h3, h4, h5, h6').length,
                forms: document.querySelectorAll('form').length,
                inputs: document.querySelectorAll('input').length,
                buttons: document.querySelectorAll('button').length,
                links: document.querySelectorAll('a').length,
                images: document.querySelectorAll('img').length,
                tables: document.querySelectorAll('table').length,
                body_classes: document.body?.className || '',
                body_id: document.body?.id || ''
            }},
            capture_reason: reason || 'manual',
            _debug: {{
                total_matching_elements: totalFound,
                hidden_elements_skipped: hiddenFound,
                body_child_count: document.body?.children?.length || 0,
                body_html_length: document.body?.innerHTML?.length || 0,
                qapp_child_count: document.getElementById('q-app')?.children?.length || 0,
                qapp_html_length: (document.getElementById('q-app')?.innerHTML?.length || 0),
                hostname: window.location.hostname,
                origin: window.location.origin,
                base_uri: document.baseURI,
                scripts_total: document.querySelectorAll('script').length,
                scripts_with_src: document.querySelectorAll('script[src]').length,
            }}
        }};
        sendLog('debug', `Capture(${{reason}}): found=${{totalFound}} visible=${{elements.length}} hidden=${{hiddenFound}} body=${{snapshot._debug.body_child_count}}children`, {{ }});

        window.parent.postMessage({{
            type: 'recorder:snapshot',
            sessionId,
            reason: reason || 'manual',
            snapshot
        }}, '*');
    }}

    function rewriteLinksAndForms() {{
        document.querySelectorAll('a[href]').forEach((anchor) => {{
            const rawHref = anchor.getAttribute('href');
            if (!rawHref || rawHref.startsWith('#') || rawHref.startsWith('javascript:') || rawHref.startsWith('mailto:') || rawHref.startsWith('tel:')) {{
                return;
            }}
            const proxyUrl = toProxyUrl(rawHref);
            if (!proxyUrl) return;
            anchor.setAttribute('href', proxyUrl);
        }});

        document.querySelectorAll('form').forEach((form) => {{
            const rawAction = form.getAttribute('action') || proxiedUrl;
            const proxyAction = toProxyUrl(rawAction);
            if (!proxyAction) return;
            form.setAttribute('action', proxyAction);
        }});
    }}

    function rewriteElementUrlAttribute(element, attrName) {{
        if (!element || !element.getAttribute) return;
        const rawValue = element.getAttribute(attrName);
        if (!shouldProxyRuntimeUrl(rawValue)) return;
        if (rawValue.indexOf('/api/recording/proxy?') !== -1) return;
        const proxyUrl = toProxyUrl(rawValue);
        if (!proxyUrl) return;
        element[attrName] = proxyUrl;
    }}

    function rewriteDynamicAsset(element) {{
        if (!element || !element.tagName) return;
        const tagName = element.tagName.toUpperCase();
        if (tagName === 'SCRIPT') {{
            rewriteElementUrlAttribute(element, 'src');
        }} else if (tagName === 'LINK' || tagName === 'A') {{
            rewriteElementUrlAttribute(element, 'href');
        }} else if (tagName === 'IMG' || tagName === 'IFRAME' || tagName === 'SOURCE' || tagName === 'VIDEO' || tagName === 'AUDIO') {{
            rewriteElementUrlAttribute(element, 'src');
            rewriteElementUrlAttribute(element, 'poster');
        }} else if (tagName === 'FORM') {{
            rewriteElementUrlAttribute(element, 'action');
        }}
    }}

    const originalCreateElement = document.createElement.bind(document);
    document.createElement = function(tagName, options) {{
        const element = originalCreateElement(tagName, options);
        const originalSetAttribute = element.setAttribute ? element.setAttribute.bind(element) : null;

        if (originalSetAttribute) {{
            element.setAttribute = function(name, value) {{
                let nextValue = value;
                if (typeof name === 'string' && shouldProxyRuntimeUrl(value) && value.indexOf('/api/recording/proxy?') === -1) {{
                    const lowered = name.toLowerCase();
                    if (['src', 'href', 'action', 'poster'].includes(lowered)) {{
                        nextValue = toProxyUrl(value) || value;
                    }}
                }}
                return originalSetAttribute(name, nextValue);
            }};
        }}

        return element;
    }};

    const originalAppendChild = Node.prototype.appendChild;
    Node.prototype.appendChild = function(node) {{
        if (node && node.nodeType === Node.ELEMENT_NODE) {{
            rewriteDynamicAsset(node);
            if (node.querySelectorAll) {{
                node.querySelectorAll('script,link,img,iframe,source,video,audio,form,a').forEach(rewriteDynamicAsset);
            }}
        }}
        return originalAppendChild.call(this, node);
    }};

    const originalInsertBefore = Node.prototype.insertBefore;
    Node.prototype.insertBefore = function(newNode, referenceNode) {{
        if (newNode && newNode.nodeType === Node.ELEMENT_NODE) {{
            rewriteDynamicAsset(newNode);
            if (newNode.querySelectorAll) {{
                newNode.querySelectorAll('script,link,img,iframe,source,video,audio,form,a').forEach(rewriteDynamicAsset);
            }}
        }}
        return originalInsertBefore.call(this, newNode, referenceNode);
    }};

    const observer = new MutationObserver((mutations) => {{
        mutations.forEach((mutation) => {{
            mutation.addedNodes.forEach((node) => {{
                if (node.nodeType !== Node.ELEMENT_NODE) return;
                rewriteDynamicAsset(node);
                if (node.querySelectorAll) {{
                    node.querySelectorAll('script,link,img,iframe,source,video,audio,form,a').forEach(rewriteDynamicAsset);
                }}
            }});
        }});
    }});

    const originalFetch = window.fetch ? window.fetch.bind(window) : null;
    if (originalFetch) {{
        window.fetch = function(input, init) {{
            let url = '';
            if (typeof input === 'string') {{
                url = input;
            }} else if (input && typeof input.url === 'string') {{
                url = input.url;
            }}

            if (!shouldProxyRuntimeUrl(url)) {{
                return originalFetch(input, init);
            }}

            const proxyUrl = toProxyUrl(url);
            if (!proxyUrl) {{
                return originalFetch(input, init);
            }}

            if (typeof input === 'string') {{
                return originalFetch(proxyUrl, init);
            }}

            const requestInit = init ? {{ ...init }} : {{}};
            if (!requestInit.method && input.method) requestInit.method = input.method;
            if (!requestInit.headers && input.headers) requestInit.headers = input.headers;
            if (!requestInit.body && input.method && !['GET', 'HEAD'].includes(input.method.toUpperCase())) {{
                requestInit.body = input.body;
            }}
            return originalFetch(proxyUrl, requestInit);
        }};
    }}

    const originalXHROpen = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function(method, url) {{
        if (shouldProxyRuntimeUrl(url)) {{
            const proxyUrl = toProxyUrl(url);
            if (proxyUrl) {{
                arguments[1] = proxyUrl;
            }}
        }}
        return originalXHROpen.apply(this, arguments);
    }};

    // Note: window.location.href = url CANNOT be intercepted because the Location object's
    // href property is non-configurable in modern browsers. JS redirects are handled
    // server-side by the proxy (see _follow_js_redirect in ui_server.py).

    const originalPushState = history.pushState.bind(history);
    const originalReplaceState = history.replaceState.bind(history);
    history.pushState = function(state, title, url) {{
        if (url) {{
            const absoluteUrl = toAbsoluteUrl(url);
            if (absoluteUrl) {{
                window.parent.postMessage({{
                    type: 'recorder:status',
                    sessionId,
                    status: 'navigated',
                    url: absoluteUrl,
                    title: document.title || 'Untitled Page'
                }}, '*');
            }}
        }}
        return originalPushState(state, title, url);
    }};
    history.replaceState = function(state, title, url) {{
        return originalReplaceState(state, title, url);
    }};

    let captureTimer = null;
    function scheduleCapture(reason) {{
        window.clearTimeout(captureTimer);
        captureTimer = window.setTimeout(() => captureSnapshot(reason), 250);
    }}

    function scheduleDelayedCapture(reason, delayMs) {{
        window.setTimeout(() => captureSnapshot(reason), delayMs);
    }}

    window.addEventListener('message', (event) => {{
        if (event.data && event.data.type === 'recorder:capture-now') {{
            captureSnapshot(event.data.reason || 'manual');
        }}
    }});

    document.addEventListener('click', () => scheduleCapture('click'), true);
    document.addEventListener('change', () => scheduleCapture('change'), true);
    document.addEventListener('input', () => scheduleCapture('input'), true);
    document.addEventListener('submit', () => scheduleCapture('submit'), true);
    window.addEventListener('error', (event) => {{
        sendLog('error', event.message || 'Unhandled script error', {{
            filename: event.filename || '',
            line: event.lineno || 0,
            column: event.colno || 0
        }});
    }});
    window.addEventListener('unhandledrejection', (event) => {{
        sendLog('error', 'Unhandled promise rejection', {{
            reason: String(event.reason || 'unknown')
        }});
    }});
    window.addEventListener('load', () => {{
        rewriteLinksAndForms();
        rewriteDynamicAsset(document.documentElement);
        if (document.documentElement) {{
            observer.observe(document.documentElement, {{ childList: true, subtree: true }});
        }}
        window.parent.postMessage({{
            type: 'recorder:status',
            sessionId,
            status: 'ready',
            url: proxiedUrl,
            title: document.title || 'Untitled Page'
        }}, '*');
        scheduleCapture('load');
        scheduleDelayedCapture('spa-render-3s', 3000);
        scheduleDelayedCapture('spa-render-8s', 8000);
    }});
}})();
}} catch(err) {{
    console.error('[ConVue Bridge Error]', err);
    window.parent.postMessage({{
        type: 'recorder:error',
        message: 'Bridge script error: ' + err.message
    }}, '*');
}}
</script>
"""

    # Strip existing <base> tags so our proxy base takes effect
    html = re.sub(r'<base\b[^>]*>', '', html, flags=re.IGNORECASE)
    base_tag = f'<base href="{html_lib.escape(target_url, quote=True)}">'
    head_close = re.search(r"</head\s*>", html, flags=re.IGNORECASE)
    if head_close:
        html = html[:head_close.start()] + base_tag + bridge_script + html[head_close.start():]
    else:
        html = base_tag + bridge_script + html

    return html


def _proxy_fetch(session_id, target_url, method="GET", body=None, headers=None):
    def _build_request():
        req = urllib.request.Request(target_url, data=body, method=method.upper())
        for key, value in (headers or {}).items():
            if value:
                req.add_header(key, value)
        return req

    try:
        return _get_session_opener(session_id, insecure=False).open(_build_request(), timeout=20)
    except urllib.error.URLError as error:
        if not _is_ssl_cert_error(error):
            raise

        if session_id in active_sessions:
            active_sessions[session_id]["ssl_warning"] = (
                "Target certificate could not be verified. Recorder retried without SSL verification."
            )
        return _get_session_opener(session_id, insecure=True).open(_build_request(), timeout=20)


def _enrich_snapshot_elements(session_id: str, snapshot_id: str, elements: list, page_url: str):
    """Background thread: enrich snapshot elements with AI roles/effects."""
    print(f"[Enrichment] Starting enrichment for {snapshot_id} ({len(elements)} elements) url={page_url}", flush=True)
    try:
        enricher = SnapshotEnricher(
            api_key=OPENROUTER_API_KEY,
            model=MODEL_ALIASES.get(OPENROUTER_MODEL, OPENROUTER_MODEL or "google/gemma-4-31b-it:free")
        )
        timeline = active_sessions.get(session_id, {}).get("timeline", [])
        last_timeline = []
        if timeline:
            last_timeline = timeline[-1].get("log", []) if isinstance(timeline[-1], dict) else []

        enriched = enricher.enrich_elements(elements, timeline=last_timeline, url=page_url)
        if enriched:
            enrichment = storage.load_enrichment(session_id) or {}
            enrichment.setdefault("element_roles", {})[snapshot_id] = enriched
            storage.save_enrichment(session_id, enrichment)
            print(f"[Enrichment] Saved {len(enriched)} enriched elements for {snapshot_id}", flush=True)
        else:
            print(f"[Enrichment] AI returned empty enrichment for {snapshot_id}", flush=True)
    except Exception as e:
        print(f"[Enrichment] Error enriching snapshot {snapshot_id}: {e}", flush=True)


def _build_session_flow(session_id: str, snap_list: list = None, snapshots_data: list = None, timeline: list = None):
    """Background thread: build flow graph from all session snapshots.
    
    Args:
        session_id: Session identifier
        snap_list: Optional pre-loaded snapshot metadata list (avoids disk race)
        snapshots_data: Optional pre-loaded snapshot data list
        timeline: Pre-filtered timeline entries for remaining snapshots
    """
    print(f"[Flow] Starting flow analysis for session {session_id}", flush=True)
    try:
        if snap_list is None:
            # Fallback: load from active_sessions or storage
            session = active_sessions.get(session_id)
            if not session:
                if session_id not in storage.session_index:
                    print(f"[Flow] Session {session_id} not found", flush=True)
                    return
                session = storage.session_index.get(session_id, {})
            snap_list = session.get("snapshots", [])
            if not snap_list and session_id in storage.session_index:
                stored = storage.session_index.get(session_id, {})
                snap_ids = stored.get("snapshot_ids", [])
                for sid in snap_ids:
                    entry = storage.load_snapshot(sid, session_id=session_id)
                    if entry:
                        meta = entry.get("metadata", {})
                        snap_list.append({
                            "snapshot_id": sid,
                            "url": meta.get("url", ""),
                            "title": meta.get("title", ""),
                            "element_count": meta.get("element_count", 0),
                        })
        if not snap_list:
            print(f"[Flow] No snapshots for session {session_id}", flush=True)
            return
        if snapshots_data is None:
            snapshots_data = []
            for s in snap_list:
                sid = s.get("snapshot_id", "")
                if sid:
                    entry = storage.load_snapshot(sid, session_id=session_id)
                    if entry:
                        snapshots_data.append(entry)
        enricher = SnapshotEnricher(
            api_key=OPENROUTER_API_KEY,
            model=MODEL_ALIASES.get(OPENROUTER_MODEL, OPENROUTER_MODEL or "google/gemma-4-31b-it:free")
        )
        # Use passed timeline (pre-filtered from stop endpoint), else fallback to active_sessions
        if not timeline:
            timeline = active_sessions.get(session_id, {}).get("timeline", [])
        if not timeline:
            existing = storage.load_enrichment(session_id) or {}
            timeline = existing.get("timeline", [])
        flow = enricher.build_flow(session_id, snap_list, snapshots_data, timeline=timeline)
        if flow:
            enrichment = storage.load_enrichment(session_id) or {}
            enrichment["flow"] = flow
            storage.save_enrichment(session_id, enrichment)
            flow_count = len(flow.get("flows", []))
            print(f"[Flow] Saved {flow_count} flows for session {session_id}", flush=True)
        else:
            print(f"[Flow] AI returned no flow data for session {session_id}", flush=True)
    except Exception as e:
        print(f"[Flow] Error building flow for session {session_id}: {e}", flush=True)


def _collect_session_summaries():
    session_ids = set(storage.session_index.keys()) | set(active_sessions.keys())
    sessions_list = []

    for session_id in sorted(session_ids):
        stored = storage.session_index.get(session_id, {})
        active = active_sessions.get(session_id, {})
        pw_active = session_id in playwright_sessions and playwright_sessions[session_id].get("page") and not playwright_sessions[session_id]["page"].is_closed()
        enrichment_exists = storage.load_enrichment(session_id) is not None
        sessions_list.append({
            "session_id": session_id,
            "name": active.get("name") or stored.get("name") or "Unnamed Recording",
            "url": active.get("url", ""),
            "status": active.get("status") or "completed",
            "snapshots": stored.get("total_snapshots", len(active.get("snapshots", []))),
            "created": active.get("start_time") or stored.get("created_at"),
            "description": active.get("description", ""),
            "ssl_warning": active.get("ssl_warning", ""),
            "recorder_type": active.get("recorder_type", "proxy"),
            "playwright_active": pw_active,
            "enrichment_ready": enrichment_exists,
        })

    sessions_list.sort(key=lambda item: item.get("created") or "", reverse=True)
    return sessions_list


def _load_generated_suites():
    suites = {}
    generated_dir = Path(GENERATED_TESTS_DIR)
    if not generated_dir.exists():
        return suites

    for suite_file in generated_dir.glob("*_suite.json"):
        try:
            with open(suite_file, "r", encoding="utf-8") as f:
                suite_data = json.load(f)
            suite_id = suite_data.get("suite_id")
            if suite_id:
                suites[suite_id] = suite_data
        except (OSError, json.JSONDecodeError):
            continue
    return suites


generated_suites.update(_load_generated_suites())


def _suite_output_dir(session_id, suite_id):
    suite_dir = Path(GENERATED_TESTS_DIR) / session_id / suite_id
    suite_dir.mkdir(parents=True, exist_ok=True)
    return suite_dir


def _suite_summary(suite_data):
    agent = suite_data.get("agent_stats") or {}
    return {
        "suite_id": suite_data.get("suite_id"),
        "name": suite_data.get("name"),
        "created": suite_data.get("created_at"),
        "url": suite_data.get("url", ""),
        "page_title": suite_data.get("page_title", ""),
        "test_count": len(suite_data.get("test_cases", [])),
        "status": "Ready",
        "agent_refined": agent.get("cases_refined", 0) if agent.get("total_cases", 0) > 0 else None,
        "agent_quality_improvement": round(agent.get("quality_improvement", 0) * 100, 1) if agent.get("total_cases", 0) > 0 else None,
    }


def _suite_detail(suite_data):
    tests = []
    for idx, test_case in enumerate(suite_data.get("test_cases", [])):
        tests.append({
            "id": test_case.get("id", f"{suite_data.get('suite_id')}_test_{idx + 1}"),
            "name": test_case.get("name", f"Test {idx + 1}"),
            "description": test_case.get("description", ""),
            "status": test_case.get("status", "pending"),
            "priority": test_case.get("priority", "medium"),
            "test_type": test_case.get("test_type", "functional"),
            "steps": test_case.get("steps", []),
            "code": test_case.get("code", ""),
        })

    return {
        "suite_id": suite_data.get("suite_id"),
        "name": suite_data.get("name"),
        "created": suite_data.get("created_at"),
        "url": suite_data.get("url", ""),
        "tests": tests,
        "agent_stats": suite_data.get("agent_stats"),
    }


def _parse_dashboard_runs(content):
    text = html_lib.unescape(content)
    runs = []
    
    pattern = re.compile(
        r"<td>([A-Za-z0-9_]+)</td>\s*<td[^>]*>.*?(PASSED|FAILED).*?</td>\s*<td>([^<]+)</td>\s*<td[^>]*>.*?id=(\d+)",
        re.DOTALL
    )
    
    for match in pattern.finditer(text):
        name, status, timestamp, run_id = match.groups()
        timestamp = timestamp.strip()
        runs.append({
            "id": run_id,
            "label": f"{name} {status} {timestamp}",
            "name": name,
            "status": status,
            "timestamp": timestamp
        })
    
    return runs


def _extract_json_block(text, start_index):
    brace_start = text.find("{", start_index)
    if brace_start == -1:
        return None, None
    depth = 0
    for idx in range(brace_start, len(text)):
        if text[idx] == "{":
            depth += 1
        elif text[idx] == "}":
            depth -= 1
            if depth == 0:
                return text[brace_start:idx + 1], idx + 1
    return None, None


def _parse_test_detail(content):
    text = html_lib.unescape(content)
    pattern = re.compile(r"\[API RESPONSE BODY\]\s*-\s*([^\n]+)")
    responses = []

    for match in pattern.finditer(text):
        endpoint = match.group(1).strip()
        # Remove any HTML tags from the end
        endpoint = re.sub(r"<[^>]+>.*$", "", endpoint).strip()
        json_str, next_idx = _extract_json_block(text, match.end())
        if not json_str:
            continue
        try:
            payload = json.loads(json_str)
        except json.JSONDecodeError:
            continue
        responses.append({"endpoint": endpoint, "json": payload})

    return responses


def _extract_api_paths(data, prefix=""):
    paths = set()
    if isinstance(data, dict):
        for key, value in data.items():
            new_prefix = f"{prefix}.{key}" if prefix else key
            paths.update(_extract_api_paths(value, new_prefix))
    elif isinstance(data, list):
        new_prefix = f"{prefix}[]" if prefix else "[]"
        if not data:
            return paths
        paths.update(_extract_api_paths(data[0], new_prefix))
    else:
        if prefix:
            paths.add(prefix)
    return paths


def _parse_filters(raw_filters):
    filters = {}
    if not raw_filters:
        return filters
    
    raw_filters = raw_filters.strip()
    
    # Try JSON format first: "key": "value"
    if raw_filters.startswith('"') or raw_filters.startswith('{'):
        try:
            if not raw_filters.startswith('{'):
                raw_filters = '{' + raw_filters + '}'
            data = json.loads(raw_filters)
            if isinstance(data, dict):
                filters = {k: str(v) for k, v in data.items()}
                return filters
        except (json.JSONDecodeError, ValueError):
            pass
    
    # Fall back to key=value format
    for item in raw_filters.split(","):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            continue
        key, value = item.split("=", 1)
        filters[key.strip()] = value.strip()
    return filters


@app.route("/", methods=["GET"])
def index():
    """Redirect root to dashboard"""
    return redirect(url_for("dashboard"))


@app.route("/test-generator", methods=["GET", "POST"])
def test_generator():
    data = {
        "file_name": "",
        "endpoint1": "",
        "endpoint2": "",
        "folder": "",
        "framework": "replay",
        "perform_ui": ""
    }
    message = None
    error = None

    if request.method == "POST":
        data["file_name"] = request.form.get("file_name", "").strip()
        data["endpoint1"] = request.form.get("endpoint1", "").strip()
        data["endpoint2"] = request.form.get("endpoint2", "").strip()
        data["folder"] = request.form.get("folder", "").strip()
        data["framework"] = request.form.get("framework", "replay").strip()
        data["perform_ui"] = request.form.get("perform_ui", "").rstrip()
        
        if not data["file_name"] or not data["endpoint1"] or not data["folder"] or not data["perform_ui"]:
            error = "File name, endpoint 1, folder, and perform_ui are required."
        elif not _is_safe_name(data["file_name"]):
            error = "File name must use letters, numbers, underscore, or dash only."
        elif not _is_safe_name(data["folder"]):
            error = "Folder must use letters, numbers, underscore, or dash only."
        else:
            endpoint1 = _normalize_endpoint(data["endpoint1"])
            endpoint2 = _normalize_endpoint(data["endpoint2"]) if data["endpoint2"] else ""
            template_path = HYBRID_TEMPLATE if data["framework"] == "hybrid" else REPLAY_TEMPLATE
            output_path = generate_test(
                data["file_name"],
                endpoint1,
                endpoint2,
                data["perform_ui"],
                data["folder"],
                template_path
            )

            message = f"Test generated: {output_path}"

    return render_template(
        "test_generator.html",
        error=error,
        message=message,
        **data
    )


@app.route("/cross-validation", methods=["GET", "POST"])
def cross_validation():
    test_files = _list_test_files()
    grouped_test_files = _group_test_files(test_files)
    test_runs = []
    endpoints = []
    api_fields = []
    data = {
        "test_file": "",
        "test_run_id": "",
        "endpoint": "",
    }
    cv_rows = [{"api_field": "", "ui_locator": "", "filters": ""}]
    message = None
    error = None

    try:
        dashboard = _fetch_url(f"{LOG_BASE_URL}/dashboard.php")
        test_runs = _parse_dashboard_runs(dashboard)
    except Exception:
        test_runs = []

    if request.method == "POST":
        data["test_file"] = request.form.get("test_file", "").strip()
        data["test_run_id"] = request.form.get("test_run_id", "").strip()
        data["endpoint"] = request.form.get("endpoint", "").strip()
        api_fields_input = request.form.getlist("api_field[]")
        ui_locators_input = request.form.getlist("ui_locator[]")
        filters_input = request.form.getlist("filters[]")
        row_count = max(len(api_fields_input), len(ui_locators_input), len(filters_input), 1)
        cv_rows = []
        for idx in range(row_count):
            api_field_value = api_fields_input[idx].strip() if idx < len(api_fields_input) else ""
            ui_locator_value = ui_locators_input[idx].strip() if idx < len(ui_locators_input) else ""
            filters_value = filters_input[idx].strip() if idx < len(filters_input) else ""
            cv_rows.append({
                "api_field": api_field_value,
                "ui_locator": ui_locator_value,
                "filters": filters_value,
            })
        action = request.form.get("action", "apply").strip()

        if data["test_run_id"]:
            try:
                detail = _fetch_url(f"{LOG_BASE_URL}/test_detail.php?id={data['test_run_id']}")
                responses = _parse_test_detail(detail)
                endpoints = sorted({item["endpoint"] for item in responses})
                if data["endpoint"]:
                    selected = next((item for item in responses if item["endpoint"] == data["endpoint"]), None)
                    if selected:
                        api_fields = sorted(_extract_api_paths(selected["json"]))
            except Exception:
                endpoints = []
                api_fields = []

        if action == "apply":
            if data["test_file"] not in test_files:
                error = "Please select a valid test file."
            elif not data["test_run_id"] or not data["endpoint"]:
                error = "Test run and endpoint are required."
            else:
                abs_path = _resolve_test_path(data["test_file"])
                if not abs_path:
                    error = "Selected test file could not be opened."
                else:
                    valid_rows = [
                        row for row in cv_rows
                        if row["api_field"] and row["ui_locator"]
                    ]
                    incomplete_rows = [
                        row for row in cv_rows
                        if row["api_field"] or row["ui_locator"] or row["filters"]
                    ]
                    if not valid_rows:
                        error = "Add at least one cross-validation row with API field and UI locator."
                    elif len(valid_rows) != len(incomplete_rows):
                        error = "Each filled row must include API field and UI locator."
                    else:
                        with open(abs_path, "r") as f:
                            content = f.read()

                        content = _ensure_cross_validation_import(content, "cross_validate_by_path")
                        updated = content
                        cv_chunks = []
                        for row in valid_rows:
                            cv_filters = _parse_filters(row["filters"])
                            cv_config = {
                                "enabled": True,
                                "type": "cross_validate_by_path",
                                "ui_locator": row["ui_locator"],
                                "api_path": row["api_field"],
                                "filters": cv_filters
                            }
                            cv_code = build_cross_validation_code(cv_config, indent="")
                            if not cv_code:
                                error = "Cross-validation fields are incomplete."
                                break
                            cv_chunks.append(cv_code)

                        if not error:
                            combined_cv_code = "\n\n".join(cv_chunks)
                            updated = _insert_cross_validation(updated, combined_cv_code, endpoint=data["endpoint"])
                            if not updated:
                                error = "Unable to find insertion point for cross-validation."
                        if not error:
                            with open(abs_path, "w") as f:
                                f.write(updated)
                            message = f"Cross-validation added: {abs_path}"

    return render_template(
        "cross_validation.html",
        error=error,
        message=message,
        test_files=test_files,
        grouped_test_files=grouped_test_files,
        test_runs=test_runs,
        endpoints=endpoints,
        api_fields=api_fields,
        cv_rows=cv_rows,
        LOG_BASE_URL=LOG_BASE_URL,
        **data
    )
@app.route("/api/test-runs", methods=["GET"])
def api_test_runs():
    try:
        dashboard = _fetch_url(f"{LOG_BASE_URL}/dashboard.php")
        runs = _parse_dashboard_runs(dashboard)
        return jsonify({"success": True, "runs": runs})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/test-endpoints", methods=["GET"])
def api_test_endpoints():
    test_run_id = request.args.get("test_run_id", "").strip()
    if not test_run_id:
        return jsonify({"success": False, "error": "test_run_id required"}), 400
    
    try:
        detail = _fetch_url(f"{LOG_BASE_URL}/test_detail.php?id={test_run_id}")
        responses = _parse_test_detail(detail)
        endpoints = sorted({item["endpoint"] for item in responses})
        return jsonify({"success": True, "endpoints": endpoints})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/api-fields", methods=["GET"])
def api_api_fields():
    test_run_id = request.args.get("test_run_id", "").strip()
    endpoint = request.args.get("endpoint", "").strip()
    if not test_run_id or not endpoint:
        return jsonify({"success": False, "error": "test_run_id and endpoint required"}), 400
    
    try:
        detail = _fetch_url(f"{LOG_BASE_URL}/test_detail.php?id={test_run_id}")
        responses = _parse_test_detail(detail)
        selected = next((item for item in responses if item["endpoint"] == endpoint), None)
        if not selected:
            return jsonify({"success": False, "error": "endpoint not found"}), 404
        
        fields = sorted(_extract_api_paths(selected["json"]))
        return jsonify({"success": True, "fields": fields})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/test-runner", methods=["GET"])
def test_runner():
    return render_template("test_runner.html")


@app.route("/api/test-files", methods=["GET"])
def api_test_files():
    try:
        test_files = _list_test_files()
        grouped = _group_test_files(test_files)
        return jsonify({
            "success": True,
            "test_files": test_files,
            "grouped_tests": grouped
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/run-tests", methods=["POST"])
def api_run_tests():
    import subprocess
    import time
    
    data = request.get_json() or {}
    test_list = data.get("tests", [])
    
    if not test_list:
        return jsonify({"success": False, "error": "No tests selected"}), 400

    def _event(payload):
        return json.dumps(payload, ensure_ascii=False) + "\n"

    @stream_with_context
    def generate():
        passed = 0
        failed = 0

        for test_rel in test_list:
            abs_path = _resolve_test_path(test_rel)
            if not abs_path:
                yield _event({"type": "line", "line": f"⚠️  Skipping invalid test: {test_rel}"})
                continue

            yield _event({"type": "line", "line": f"▶ Running: {test_rel}"})

            timed_out = False
            process = subprocess.Popen(
                ["python3", "-u", "-m", "pytest", abs_path, "-v", "--tb=short"],
                cwd=os.path.dirname(BASE_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env={**os.environ, "PYTHONUNBUFFERED": "1"},
            )

            start_time = time.time()
            try:
                while True:
                    if time.time() - start_time > 300:
                        timed_out = True
                        process.kill()
                        process.wait()
                        yield _event({"type": "line", "line": "❌ Test execution timeout (5 minutes)"})
                        failed += 1
                        yield _event({"type": "line", "line": f"❌ FAILED: {test_rel}"})
                        break

                    output_line = process.stdout.readline()
                    if output_line:
                        yield _event({"type": "line", "line": output_line.rstrip("\n")})
                        continue

                    if process.poll() is not None:
                        break

                    time.sleep(0.05)
            finally:
                if process.stdout:
                    process.stdout.close()

            if timed_out:
                continue

            if process.returncode == 0:
                passed += 1
                yield _event({"type": "line", "line": f"✅ PASSED: {test_rel}"})
            else:
                failed += 1
                yield _event({"type": "line", "line": f"❌ FAILED: {test_rel}"})

        yield _event({
            "type": "result",
            "result": {
                "status": "PASSED" if failed == 0 else "FAILED",
                "passed": passed,
                "failed": failed,
            }
        })

    return Response(
        generate(),
        mimetype="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

# ============================================================================
# PHASE 4: RECORDING ENDPOINTS
# ============================================================================

@app.route("/api/recording/start", methods=["POST"])
def api_recording_start():
    """Start a new recording session — launches Playwright headed browser for SPA recording."""
    try:
        data = request.get_json() or {}
        url = data.get("url", "").strip()
        name = data.get("name", "Unnamed Recording").strip()
        description = data.get("description", "").strip()
        use_headless = data.get("headless", False)

        if not url:
            return jsonify({"success": False, "error": "URL is required"}), 400

        session_id = str(uuid.uuid4())[:8]

        storage.create_session(session_id, name)

        active_sessions[session_id] = {
            "url": url,
            "name": name,
            "description": description,
            "start_time": datetime.now().isoformat(),
            "snapshots": [],
            "status": "recording",
            "last_capture_at": None,
            "recorder_type": "playwright",
            "timeline": [],
        }

        playwright_ok = False
        pw_message = ""
        if _PLAYWRIGHT_AVAILABLE:
            playwright_ok, pw_message = _start_playwright_session(
                session_id, url, headless=bool(use_headless)
            )

        return jsonify({
            "success": True,
            "session_id": session_id,
            "status": "recording",
            "recorder_type": "playwright" if playwright_ok else "proxy",
            "playwright_available": playwright_ok,
            "playwright_message": pw_message,
            "timestamp": datetime.now().isoformat()
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/recording/proxy", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def api_recording_proxy():
    """Serve a target page through a same-origin proxy so the recorder can inspect DOM state."""
    try:
        session_id = request.args.get("session_id", "").strip()
        target_url = request.args.get("target_url", "").strip()

        if not session_id or session_id not in active_sessions:
            return "Invalid session ID", 400
        if not target_url or not _is_safe_target_url(target_url):
            return "Invalid target URL", 400

        raw_body = request.get_data() if request.method == "POST" else None
        proxy_headers = {
            "User-Agent": request.headers.get("User-Agent", "ConVue Recorder Proxy"),
            "Content-Type": request.headers.get("Content-Type"),
            "Accept": request.headers.get("Accept", "*/*"),
        }

        # Follow JS redirects server-side (up to 5 hops)
        _MAX_JS_REDIRECTS = 5
        _redirect_count = 0
        _current_target = target_url

        while _redirect_count < _MAX_JS_REDIRECTS:
            upstream = _proxy_fetch(
                session_id,
                _current_target,
                method=request.method,
                body=raw_body,
                headers=proxy_headers,
            )
            content_type = upstream.headers.get("Content-Type", "text/html; charset=utf-8")
            body = upstream.read()
            resolved_url = upstream.geturl()

            if "text/html" not in content_type:
                # Capture API endpoint from proxy-forwarded requests
                try:
                    parsed_upstream = urllib.parse.urlparse(resolved_url)
                    upstream_path = parsed_upstream.path
                    if "/api/" in upstream_path:
                        api_path = upstream_path[upstream_path.find("/api/"):]
                        method = request.method or "GET"
                        status_code = upstream.status or 0
                        if session_id in playwright_sessions:
                            endpoints = playwright_sessions[session_id].setdefault("captured_endpoints", {})
                            key = f"{method}:{api_path}"
                            if key not in endpoints:
                                endpoints[key] = {
                                    "path": api_path,
                                    "method": method,
                                    "count": 0,
                                    "last_status": status_code,
                                    "last_seen": datetime.now().isoformat(),
                                }
                            endpoints[key]["count"] += 1
                            endpoints[key]["last_status"] = status_code
                            endpoints[key]["last_seen"] = datetime.now().isoformat()
                except Exception:
                    pass
                resp = Response(body, status=upstream.status, content_type=content_type)
                resp.headers["X-Convue-Proxy-Target"] = resolved_url
                resp.headers["Access-Control-Allow-Origin"] = "*"
                resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
                resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Accept, Authorization"
                resp.headers["Access-Control-Max-Age"] = "86400"
                resp.headers["X-Frame-Options"] = "ALLOWALL"
                resp.headers["X-Content-Type-Options"] = "nosniff"
                return resp

            html = body.decode("utf-8", errors="ignore")

            # Check for JavaScript redirect
            js_redirect = _detect_js_redirect(html, _current_target)
            # Check for meta refresh redirect
            meta_redirect = _detect_meta_refresh(html, _current_target)
            redirect_to = js_redirect or meta_redirect

            if redirect_to is None or redirect_to == _current_target:
                break

            _current_target = redirect_to
            _redirect_count += 1

        html = body.decode("utf-8", errors="ignore")
        proxied_html = _inject_proxy_bridge(html, resolved_url, session_id)
        resp = Response(proxied_html, status=upstream.status, mimetype="text/html")
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Accept, Authorization"
        resp.headers["Access-Control-Max-Age"] = "86400"
        resp.headers["X-Frame-Options"] = "ALLOWALL"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="ignore")
        resp = Response(error_body or f"Upstream error: {e.code}", status=e.code, content_type=e.headers.get("Content-Type", "text/plain"))
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp
    except Exception as e:
        resp = Response(f"Proxy error: {e}", status=500, content_type="text/plain")
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp


@app.route("/api/recording/capture", methods=["POST"])
def api_recording_capture():
    """Capture and persist a snapshot for an active session"""
    try:
        data = request.get_json() or {}
        session_id = data.get("session_id", "").strip()
        snapshot = data.get("snapshot")
        url = data.get("url", "").strip()

        if not session_id or session_id not in active_sessions:
            return jsonify({"success": False, "error": "Invalid session ID"}), 400
        if not isinstance(snapshot, dict):
            return jsonify({"success": False, "error": "snapshot object is required"}), 400

        snapshot_id = f"snap_{uuid.uuid4().hex[:10]}"
        timestamp = snapshot.get("timestamp") or datetime.now().isoformat()
        element_count = len(snapshot.get("elements", []))
        page_url = url or snapshot.get("url") or active_sessions[session_id].get("url", "")

        # Store interaction log as timeline immediately (before dedup — preserve all clicks)
        interaction_log = snapshot.get("interaction_log", [])
        if interaction_log:
            session = active_sessions.get(session_id)
            if session:
                timeline = session.setdefault("timeline", [])
                entry = next((e for e in timeline if e.get("snapshot_id") == snapshot_id), None)
                if entry:
                    entry["log"] = interaction_log
                else:
                    timeline.append({"snapshot_id": snapshot_id, "url": page_url, "log": interaction_log})

        # Content-based dedup: skip if same page state already captured
        elements = snapshot.get("elements", [])
        content_fingerprint = "|".join(
            f"{e.get('tag_name','')}:{e.get('selector','')}:{(e.get('text_content','') or '')[:30]}"
            for e in elements[:20]
        )
        content_hash = hashlib.md5(content_fingerprint.encode()).hexdigest()
        content_hashes = active_sessions[session_id].setdefault("content_hashes", set())
        if content_hash in content_hashes and element_count > 0:
            return jsonify({"success": True, "snapshot_id": None, "status": "duplicate", "dedup": True})
        content_hashes.add(content_hash)

        # URL-based dedup: prefer snapshot with most elements per URL (skip loading/transitional states)
        url_max_elements = active_sessions[session_id].setdefault("url_max_elements", {})
        prev_max = url_max_elements.get(page_url, 0)
        if page_url in url_max_elements and element_count <= prev_max:
            return jsonify({"success": True, "snapshot_id": None, "status": "duplicate", "dedup": "url"})
        if element_count > prev_max:
            url_max_elements[page_url] = element_count

        page_hash = uuid.uuid5(uuid.NAMESPACE_URL, f"{page_url}|{timestamp}|{element_count}").hex[:16]
        page_number = len(active_sessions[session_id]["snapshots"]) + 1

        metadata = SnapshotMetadata(
            snapshot_id=snapshot_id,
            url=page_url,
            timestamp=timestamp,
            page_number=page_number,
            element_count=element_count,
            page_hash=page_hash,
            session_id=session_id,
        )

        # Attach captured endpoints from active Playwright session + proxy captures
        captured_endpoints = []
        if session_id in playwright_sessions:
            endpoints_map = playwright_sessions[session_id].get("captured_endpoints", {})
            endpoints_list = list(endpoints_map.values())
            endpoints_list.sort(key=lambda e: (-e.get("count", 0), -int(e.get("last_status", 0))))
            captured_endpoints = endpoints_list[:50]  # Increased from 10 to 50
        # Attach captured_endpoints only if we actually captured any
        if captured_endpoints:
            try:
                metadata.captured_endpoints = captured_endpoints
            except Exception:
                pass

            try:
                if isinstance(snapshot, dict):
                    snapshot_meta = snapshot.setdefault('metadata', {})
                    # Only set if not already present
                    if not snapshot_meta.get('captured_endpoints'):
                        snapshot_meta['captured_endpoints'] = captured_endpoints
            except Exception:
                pass

        storage.save_snapshot(snapshot, metadata, session_id=session_id, format="json")

        snapshot_title = (snapshot.get("title") or snapshot.get("page_title") or "").strip()
        active_sessions[session_id]["snapshots"].append({
            "snapshot_id": snapshot_id,
            "timestamp": timestamp,
            "url": page_url,
            "element_count": element_count,
            "page_number": page_number,
            "title": snapshot_title,
        })
        active_sessions[session_id]["last_capture_at"] = timestamp

        # Request screenshot from the Playwright thread
        pw_data = playwright_sessions.get(session_id)
        if pw_data and pw_data.get("capture_queue") is not None:
            try:
                pw_data["capture_queue"].append({"cmd": "screenshot", "snapshot_id": snapshot_id})
                pw_data["cmd_event"].set()
            except Exception:
                pass

        # Enrichment moved to stop endpoint — runs after merge for accurate element count
        print(f"[Enrichment] Deferred to stop-time for {snapshot_id} ({len(elements)} elements)", flush=True)

        return jsonify({
            "success": True,
            "snapshot_id": snapshot_id,
            "status": "saved",
            "session_id": session_id,
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/recording/capture-trigger", methods=["POST"])
def api_recording_capture_trigger():
    """Lightweight trigger endpoint: pushes CDP capture to the Playwright command queue."""
    data = request.get_json() or {}
    session_id = data.get("session_id", "").strip()
    reason = data.get("reason", "auto")
    if not session_id:
        return jsonify({"success": False, "error": "session_id required"}), 400
    pw_data = playwright_sessions.get(session_id)
    if pw_data and pw_data.get("capture_queue") is not None:
        try:
            pw_data["capture_queue"].append({"cmd": "capture_cdp", "reason": reason})
            pw_data["cmd_event"].set()
            return jsonify({"success": True, "triggered": True, "reason": reason})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500
    return jsonify({"success": False, "error": "No active Playwright session"}), 400


@app.route("/api/snapshots/<session_id>/<snapshot_id>/screenshot")
def api_snapshot_screenshot(session_id, snapshot_id):
    """Serve a snapshot screenshot if available."""
    screenshot_dir = os.path.join(BASE_DIR, "..", "snapshots", "sessions", session_id, "screenshots")
    screenshot_path = os.path.join(screenshot_dir, f"{snapshot_id}.png")
    if os.path.exists(screenshot_path):
        return send_file(screenshot_path, mimetype="image/png")
    return jsonify({"success": False, "error": "Screenshot not found"}), 404


@app.route("/api/recording/capture-request", methods=["POST"])
def api_recording_capture_request():
    """Request a manual capture from the Playwright page (injects via page.evaluate)."""
    try:
        data = request.get_json() or {}
        session_id = data.get("session_id", "").strip()

        if not session_id:
            return jsonify({"success": False, "error": "session_id required"}), 400

        pw_data = playwright_sessions.get(session_id)
        if pw_data and pw_data.get("page") and not pw_data["page"].is_closed():
            try:
                pw_data["capture_queue"].append("capture")
                pw_data["cmd_event"].set()
                return jsonify({"success": True, "triggered": True})
            except Exception as eval_err:
                return jsonify({"success": False, "error": f"Capture request failed: {eval_err}"}), 500
        else:
            return jsonify({"success": False, "error": "No active Playwright session", "proxy_fallback": True}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/recording/status/<session_id>", methods=["GET"])
def api_recording_status(session_id):
    """Get status of a recording session, including Playwright browser state."""
    try:
        if session_id not in active_sessions:
            return jsonify({"success": False, "error": "Session not found"}), 404

        session = active_sessions[session_id]
        pw = playwright_sessions.get(session_id, {})
        pw_running = bool(pw and pw.get("page") and not pw["page"].is_closed())

        return jsonify({
            "success": True,
            "session_id": session_id,
            "status": session.get("status"),
            "recorder_type": session.get("recorder_type", "proxy"),
            "playwright_running": pw_running,
            "snapshot_count": len(session.get("snapshots", [])),
            "url": session.get("url", ""),
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/recording/stop", methods=["POST"])
def api_recording_stop():
    """Stop recording session — closes Playwright browser if active."""
    try:
        data = request.get_json() or {}
        session_id = data.get("session_id", "").strip()
        
        if not session_id or session_id not in active_sessions:
            return jsonify({"success": False, "error": "Invalid session ID"}), 400
        
        session = active_sessions[session_id]
        snapshot_count = len(session["snapshots"])
        
        # Stop Playwright session if active
        pw_stopped = _stop_playwright_session(session_id)
        
        session["status"] = "completed"
        session["end_time"] = datetime.now().isoformat()
        proxy_openers.pop(session_id, None)

        # Merge same-URL snapshots: combine elements (dedup by selector) into primary, delete rest
        url_groups = defaultdict(list)
        for snap in session.get("snapshots", []):
            url_groups[snap["url"]].append(snap)

        pruned_count = 0
        for url, snaps in url_groups.items():
            if len(snaps) <= 1:
                continue

            snaps.sort(key=lambda s: s["element_count"], reverse=True)
            primary = snaps[0]

            primary_entry = storage.load_snapshot(primary["snapshot_id"], session_id=session_id)
            if not primary_entry:
                continue
            primary_snap = primary_entry.get("snapshot", {})
            merged_elements = list(primary_snap.get("elements", []))
            seen_selectors = {e.get("selector", "") for e in merged_elements if e.get("selector")}

            for surplus in snaps[1:]:
                sid = surplus["snapshot_id"]
                surplus_entry = storage.load_snapshot(sid, session_id=session_id)
                if surplus_entry and surplus_entry.get("snapshot"):
                    for elem in surplus_entry["snapshot"].get("elements", []):
                        sel = elem.get("selector", "")
                        if sel and sel not in seen_selectors:
                            seen_selectors.add(sel)
                            merged_elements.append(elem)

                # Delete surplus snapshot file
                snap_path = _snapshot_path(session_id, sid)
                if snap_path:
                    snap_path.unlink()
                # Delete screenshot
                screenshot = os.path.join(BASE_DIR, "..", "snapshots", "sessions", session_id, "screenshots", f"{sid}.png")
                if os.path.exists(screenshot):
                    os.unlink(screenshot)
                # Remove from active session list
                session["snapshots"] = [s for s in session.get("snapshots", []) if s["snapshot_id"] != sid]
                # Remove from storage index
                session_data = storage.session_index.get(session_id)
                if session_data and sid in session_data.get("snapshot_ids", []):
                    session_data["snapshot_ids"] = [s for s in session_data["snapshot_ids"] if s != sid]
                pruned_count += 1

            # Save merged primary snapshot back to disk
            primary_snap["elements"] = merged_elements
            primary_snap["element_count"] = len(merged_elements)
            primary_entry["metadata"]["element_count"] = len(merged_elements)
            primary_path = _snapshot_path(session_id, primary["snapshot_id"])
            if primary_path:
                with open(primary_path, "w") as f:
                    json.dump(primary_entry, f, indent=2)

        if pruned_count > 0:
            session_data = storage.session_index.get(session_id)
            if session_data:
                session_data["total_snapshots"] = len(session_data["snapshot_ids"])
                session_data["updated_at"] = datetime.now().isoformat()
                storage._save_index()

        # Enrich all remaining snapshots after merge (one API call per snapshot)
        enrich_threads = []
        if OPENROUTER_API_KEY and session.get("snapshots"):
            for snap in session.get("snapshots", []):
                sid = snap.get("snapshot_id", "")
                url = snap.get("url", "")
                entry = storage.load_snapshot(sid, session_id=session_id)
                if entry and entry.get("snapshot"):
                    elements = entry["snapshot"].get("elements", [])
                    if elements:
                        print(f"[Enrichment] Post-merge enrichment for {sid} ({len(elements)} elements)", flush=True)
                        t = threading.Thread(
                            target=_enrich_snapshot_elements,
                            args=(session_id, sid, elements, url),
                            daemon=True
                        )
                        t.start()
                        enrich_threads.append(t)

        # Flow analysis AFTER all enrichment threads complete (coordinator thread)
        if OPENROUTER_API_KEY and session.get("snapshots"):
            snap_list = list(session.get("snapshots", []))
            snapshots_data = []
            for s in snap_list:
                sid = s.get("snapshot_id", "")
                if sid:
                    entry = storage.load_snapshot(sid, session_id=session_id)
                    if entry:
                        snapshots_data.append(entry)
            full_timeline = active_sessions.get(session_id, {}).get("timeline", [])

            def _flow_coordinator():
                """Wait for all enrichment threads, then run flow analysis."""
                for et in enrich_threads:
                    et.join(timeout=120)
                print(f"[Flow] All enrichment done, launching flow analysis for {session_id} ({len(snap_list)} snapshots, {len(full_timeline)} timeline entries)", flush=True)
                _build_session_flow(session_id, snap_list, snapshots_data, full_timeline)

            t = threading.Thread(target=_flow_coordinator, daemon=True)
            t.start()

        return jsonify({
            "success": True,
            "session_id": session_id,
            "snapshot_count": len(session.get("snapshots", [])),
            "pruned_count": pruned_count,
            "status": "completed",
            "end_time": session["end_time"],
            "playwright_stopped": pw_stopped,
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/sessions/<session_id>/timeline", methods=["POST"])
def api_session_timeline(session_id):
    """Store interaction log (timeline) for a snapshot within a session."""
    try:
        data = request.get_json() or {}
        snapshot_id = data.get("snapshot_id", "").strip()
        log = data.get("log", [])
        url = data.get("url", "")

        if not session_id or session_id not in active_sessions:
            return jsonify({"success": False, "error": "Invalid session ID"}), 400

        if not isinstance(log, list):
            return jsonify({"success": False, "error": "log must be a list"}), 400

        session = active_sessions[session_id]
        timeline = session.setdefault("timeline", [])

        # Replace existing entry for same snapshot_id or append
        entry = next((e for e in timeline if e.get("snapshot_id") == snapshot_id), None)
        if entry:
            entry["log"] = log
            if url:
                entry["url"] = url
        else:
            timeline.append({"snapshot_id": snapshot_id, "url": url or "", "log": log})

        return jsonify({"success": True, "session_id": session_id, "log_entries": len(log)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/sessions/<session_id>/enrichment", methods=["GET"])
def api_session_enrichment(session_id):
    """Return enrichment data (element roles + flow graph) for a session."""
    try:
        enrichment = storage.load_enrichment(session_id)
        if enrichment:
            return jsonify({"success": True, "enrichment": enrichment})
        return jsonify({"success": True, "enrichment": None})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/sessions/<session_id>/analyze-flow", methods=["POST"])
def api_session_analyze_flow(session_id):
    """Manually trigger flow analysis for a session (fallback)."""
    try:
        if session_id not in storage.session_index and session_id not in active_sessions:
            return jsonify({"success": False, "error": "Session not found"}), 404
        if OPENROUTER_API_KEY:
            t = threading.Thread(
                target=_build_session_flow,
                args=(session_id,),
                daemon=True
            )
            t.start()
            return jsonify({"success": True, "message": "Flow analysis started"})
        return jsonify({"success": False, "error": "No API key configured"}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/recording/sessions", methods=["GET"])
def api_recording_sessions():
    """List all recording sessions"""
    try:
        sessions_list = _collect_session_summaries()
        return jsonify({
            "success": True,
            "sessions": sessions_list,
            "total": len(sessions_list)
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/sessions/<session_id>/starting-page", methods=["GET", "POST"])
def api_session_starting_page(session_id):
    """Get or set the starting page for a session"""
    try:
        if session_id not in storage.session_index:
            return jsonify({"success": False, "error": "Invalid session ID"}), 400

        if request.method == "POST":
            data = request.get_json() or {}
            snapshot_id = data.get("snapshot_id")

            if snapshot_id is None:
                # Clear starting page
                active_sessions.setdefault(session_id, {})["starting_snapshot_id"] = None
                active_sessions[session_id]["starting_page_url"] = None
                return jsonify({"success": True, "starting_snapshot_id": None, "starting_page_url": None})

            # Validate snapshot exists
            snap_data = storage.load_snapshot(snapshot_id, session_id=session_id)
            if not snap_data:
                return jsonify({"success": False, "error": "Snapshot not found"}), 404

            snap_url = snap_data.get("snapshot", {}).get("url", "") or snap_data.get("metadata", {}).get("url", "")
            active_sessions.setdefault(session_id, {})["starting_snapshot_id"] = snapshot_id
            active_sessions[session_id]["starting_page_url"] = snap_url

            return jsonify({
                "success": True,
                "starting_snapshot_id": snapshot_id,
                "starting_page_url": snap_url
            })

        # GET: return current starting page info
        session_data = active_sessions.get(session_id, {})
        return jsonify({
            "success": True,
            "starting_snapshot_id": session_data.get("starting_snapshot_id"),
            "starting_page_url": session_data.get("starting_page_url")
        })

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/sessions/<session_id>", methods=["DELETE"])
def api_session_delete(session_id):
    """Delete a recording session and all its snapshots"""
    try:
        if session_id not in storage.session_index:
            return jsonify({"success": False, "error": "Session not found"}), 404

        # Remove from active_sessions
        if session_id in active_sessions:
            del active_sessions[session_id]

        # Delete via storage (removes files + index entry)
        success = storage.delete_session(session_id, archive=False)
        if not success:
            return jsonify({"success": False, "error": "Failed to delete session"}), 500

        return jsonify({"success": True, "message": f"Session '{session_id}' deleted"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ============================================================================
# PHASE 4: SNAPSHOT MANAGEMENT ENDPOINTS
# ============================================================================

@app.route("/api/snapshots/<session_id>", methods=["GET"])
def api_snapshots_get(session_id):
    """Get snapshots from a session"""
    try:
        if not session_id or session_id not in storage.session_index:
            return jsonify({"success": False, "error": "Invalid session ID"}), 400
        
        snapshots = storage.list_snapshots(session_id)
        
        snapshots_list = []
        if snapshots:
            for snap in snapshots:
                snapshot_entry = storage.load_snapshot(snap.get("snapshot_id"), session_id=session_id)
                elements = []
                if snapshot_entry and isinstance(snapshot_entry.get("snapshot"), dict):
                    elements = snapshot_entry["snapshot"].get("elements", [])
                snapshots_list.append({
                    "snapshot_id": snap.get("snapshot_id"),
                    "url": snap.get("url"),
                    "timestamp": snap.get("timestamp"),
                    "elements_count": snap.get("element_count", len(elements)),
                    "elements": elements,
                    "title": snapshot_entry.get("snapshot", {}).get("title", "") if snapshot_entry else "",
                })
        
        return jsonify({
            "success": True,
            "session_id": session_id,
            "snapshots": snapshots_list,
            "total": len(snapshots_list)
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/snapshot/<snapshot_id>", methods=["GET"])
def api_snapshot_get(snapshot_id):
    """Get a specific snapshot"""
    try:
        session_id = request.args.get("session_id", "").strip() or _find_session_for_snapshot(snapshot_id)
        snapshot = storage.load_snapshot(snapshot_id, session_id=session_id)
        
        if not snapshot:
            return jsonify({"success": False, "error": "Snapshot not found"}), 404
        
        return jsonify({
            "success": True,
            "snapshot": snapshot
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/snapshot/<snapshot_id>", methods=["DELETE"])
def api_snapshot_delete(snapshot_id):
    """Delete a specific snapshot"""
    try:
        session_id = request.args.get("session_id", "").strip() or _find_session_for_snapshot(snapshot_id)
        if not session_id:
            return jsonify({"success": False, "error": "Snapshot not found"}), 404

        snapshot_path = _snapshot_path(session_id, snapshot_id)
        if not snapshot_path:
            return jsonify({"success": False, "error": "Snapshot not found"}), 404

        snapshot_path.unlink()

        session_data = storage.session_index.get(session_id)
        if session_data and snapshot_id in session_data.get("snapshot_ids", []):
            session_data["snapshot_ids"] = [sid for sid in session_data["snapshot_ids"] if sid != snapshot_id]
            session_data["total_snapshots"] = len(session_data["snapshot_ids"])
            session_data["updated_at"] = datetime.now().isoformat()
            storage._save_index()

        if session_id in active_sessions:
            active_sessions[session_id]["snapshots"] = [
                snap for snap in active_sessions[session_id].get("snapshots", [])
                if snap.get("snapshot_id") != snapshot_id
            ]

        return jsonify({"success": True, "snapshot_id": snapshot_id, "session_id": session_id})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ============================================================================
# PHASE 4: HEALTH CHECK
# ============================================================================

@app.route("/api/health", methods=["GET"])
def api_health():
    """Health check endpoint"""
    try:
        storage_info = storage.get_storage_info()
        session_summaries = _collect_session_summaries()
        active_recordings = [s for s in session_summaries if s.get("status") == "recording"]
        return jsonify({
            "success": True,
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "active_sessions": len(active_recordings),
            "total_sessions": len(session_summaries),
            "total_snapshots": storage_info.get("total_snapshots", 0),
            "generated_suites": len(generated_suites),
            "storage": storage_info,
            "capabilities": {
                "proxy_recorder": True,
                "playwright_recorder": _PLAYWRIGHT_AVAILABLE,
                "snapshot_generation": True,
                "suite_export": True,
                "ssl_fallback": True,
            },
            "active_playwright_sessions": len(playwright_sessions),
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e), "status": "unhealthy"}), 500


@app.route("/api/templates", methods=["GET"])
def api_templates():
    """Get list of available templates"""
    try:
        templates = TemplateManager.list_templates()
        return jsonify({
            "success": True,
            "templates": templates,
            "count": len(templates)
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/templates/<template_id>", methods=["GET"])
def api_template_detail(template_id):
    """Get template details and content"""
    try:
        template = TemplateManager.get_template(template_id)
        if not template:
            return jsonify({"success": False, "error": "Template not found"}), 404
        
        content = TemplateManager.get_template_content(template_id)
        
        return jsonify({
            "success": True,
            "template": template.to_dict(),
            "content": content,
            "preview": content[:500] + "..." if content and len(content) > 500 else content
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/templates/render", methods=["POST"])
def api_templates_render():
    """Render a template with variables"""
    try:
        data = request.get_json() or {}
        template_id = data.get("template_id", "").strip()
        variables = data.get("variables", {})
        
        if not template_id:
            return jsonify({"success": False, "error": "template_id is required"}), 400
        
        # Validate template
        template = TemplateManager.get_template(template_id)
        if not template:
            return jsonify({"success": False, "error": "Template not found"}), 404
        
        # Validate variables
        is_valid, errors = TemplateManager.validate_template_variables(template_id, variables)
        if not is_valid:
            return jsonify({
                "success": False,
                "error": "Missing required variables",
                "missing": errors
            }), 400
        
        # Render template
        rendered = TemplateManager.render_template(template_id, variables)
        
        return jsonify({
            "success": True,
            "template_id": template_id,
            "rendered": rendered,
            "file_extension": template.file_extension
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/sessions/<session_id>/recommendations", methods=["GET"])
def api_session_recommendations(session_id):
    """Generate recommended test scenarios from session snapshots
    
    Analyzes all snapshots in the session and returns suggestions
    with priority labels for the user to select via checkboxes.
    """
    try:
        snapshot_ids = request.args.get("snapshot_ids", "")
        if snapshot_ids:
            ids_to_load = [s.strip() for s in snapshot_ids.split(",") if s.strip()]
        else:
            session_data = active_sessions.get(session_id, {})
            ids_to_load = session_data.get("snapshot_ids", [])
            if not ids_to_load:
                snaps_dir = Path(SNAPSHOTS_DIR) / session_id
                if snaps_dir.exists():
                    ids_to_load = sorted(
                        f.stem.replace("snap_", "") for f in snaps_dir.glob("snap_*.json")
                    )

        snapshots = []
        for sid in ids_to_load:
            entry = storage.load_snapshot(sid, session_id=session_id)
            if entry and "snapshot" in entry:
                snapshots.append(entry["snapshot"])

        if not snapshots:
            return jsonify({"success": False, "error": "No snapshots found"}), 404

        # Merge elements from all snapshots (same logic as generate endpoint)
        merged_elements = []
        seen_keys = set()
        for snap in snapshots:
            snap_url = snap.get("url", "")
            for el in snap.get("elements", []):
                sel = el.get("selector", "")
                row_ctx = el.get("row_context", [])
                key = snap_url + '|' + sel + '|' + '|'.join(str(c) for c in row_ctx) if row_ctx else snap_url + '|' + sel
                if key not in seen_keys:
                    seen_keys.add(key)
                    el["_snapshot_url"] = snap_url
                    merged_elements.append(el)
        primary = dict(snapshots[-1])
        primary["elements"] = merged_elements

        # Use AI to generate recommendations when API key is available
        generator = TestCaseGenerator(
            gemma_api_key=OPENROUTER_API_KEY,
            model=MODEL_ALIASES.get(OPENROUTER_MODEL, OPENROUTER_MODEL or "google/gemma-4-31b-it:free")
        )
        page_structure = primary.get("page_structure", {})
        # Get starting page URL from session if set
        starting_page_url = active_sessions.get(session_id, {}).get("starting_page_url")
        # Load enrichment data (element roles + flow graph)
        enrichment = storage.load_enrichment(session_id)
        ai_scenarios = generator._ai_generate_recommendations(
            merged_elements,
            url=starting_page_url or snapshots[-1].get("url", ""),
            page_structure=page_structure,
            starting_page_url=starting_page_url,
            enrichment=enrichment
        )

        if ai_scenarios:
            scenarios = ai_scenarios
        else:
            # Fallback to hardcoded analysis
            analyzer = SnapshotAnalyzer(primary)
            scenarios = analyzer.generate_scenarios(url=starting_page_url or snapshots[-1].get("url", ""))

        scenarios = rebalance_recommendation_priorities(scenarios)

        recommendations = []
        for i, sc in enumerate(scenarios):
            recommendations.append({
                "index": i,
                "name": sc.get("name", f"Scenario {i+1}"),
                "description": sc.get("description", ""),
                "type": sc.get("type", "functional"),
                "priority": sc.get("priority", "medium"),
            })

        return jsonify({
            "success": True,
            "session_id": session_id,
            "snapshot_count": len(snapshots),
            "element_count": len(merged_elements),
            "recommendations": recommendations,
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/generate/test-cases", methods=["POST"])
def api_generate_test_cases():
     """Generate test cases from stored snapshots with template support and agentic refinement"""
     try:
         data = request.get_json() or {}
         session_id = data.get("session_id", "").strip()
         snapshot_ids = data.get("snapshot_ids") or []
         template_id = data.get("template_id", "playwright_standard").strip()
         enable_agent = data.get("enable_agent", True)  # NEW: Agent enabled by default

         if not session_id or session_id not in storage.session_index:
             return jsonify({"success": False, "error": "Invalid session ID"}), 400
         if not isinstance(snapshot_ids, list) or not snapshot_ids:
             return jsonify({"success": False, "error": "snapshot_ids must be a non-empty list"}), 400

         # Validate template
         template = TemplateManager.get_template(template_id)
         if not template:
             return jsonify({"success": False, "error": f"Template not found: {template_id}"}), 400

         scenario = data.get("scenario", "").strip()
         scenario_name = data.get("scenario_name", "").strip()
         api_key = data.get("api_key") or OPENROUTER_API_KEY
         model_raw = data.get("model") or OPENROUTER_MODEL or "google/gemma-4-31b-it:free"
         model = MODEL_ALIASES.get(model_raw, model_raw)

         # Read starting page URL (halaman induk) from session
         starting_page_url = active_sessions.get(session_id, {}).get("starting_page_url")

         # Load enrichment data (element roles + flow graph)
         enrichment = storage.load_enrichment(session_id)

         converter = SnapshotToTestCaseConverter(gemma_api_key=api_key if api_key else None, model=model, enable_agent=enable_agent)
         snapshots = []
         urls = []
         loaded_snapshot_ids = []

         for snapshot_id in snapshot_ids:
             snapshot_entry = storage.load_snapshot(snapshot_id, session_id=session_id)
             if not snapshot_entry or "snapshot" not in snapshot_entry:
                 continue
             snapshots.append(snapshot_entry["snapshot"])
             urls.append(snapshot_entry.get("metadata", {}).get("url", ""))
             loaded_snapshot_ids.append(snapshot_id)

         if not snapshots:
             return jsonify({"success": False, "error": "No valid snapshots found"}), 404

         # Merge elements from ALL snapshots so AI sees elements across multi-page flows.
         # Keep elements per-page by including URL in dedup key to avoid collapsing
         # identical selectors from different pages.
         merged_elements = []
         seen_keys = set()
         for i, snap in enumerate(snapshots):
             snap_url = urls[i] if i < len(urls) else ""
             for el in snap.get("elements", []):
                 sel = el.get("selector", "")
                 row_ctx = el.get("row_context", [])
                 key = snap_url + '|' + sel + '|' + '|'.join(str(c) for c in row_ctx) if row_ctx else snap_url + '|' + sel
                 if key not in seen_keys:
                     seen_keys.add(key)
                     el["_snapshot_url"] = snap_url
                     merged_elements.append(el)

         # If a starting page is set, use its snapshot as primary (instead of last snapshot)
         # so the AI generates steps from the starting page context
         if starting_page_url:
             start_idx = next((i for i, u in enumerate(urls) if u == starting_page_url), -1)
             if start_idx >= 0:
                 primary_snapshot = dict(snapshots[start_idx])
                 primary_url = starting_page_url
                 print(f"[Generate] Using starting page snapshot idx={start_idx} url={starting_page_url} as primary", flush=True)
             else:
                 primary_snapshot = dict(snapshots[-1])
                 primary_url = urls[-1] if urls else active_sessions.get(session_id, {}).get("url", "")
                 print(f"[Generate] Starting page {starting_page_url} not in selected snapshots, using last as primary", flush=True)
         else:
             primary_snapshot = dict(snapshots[-1])
             primary_url = urls[-1] if urls else active_sessions.get(session_id, {}).get("url", "")
         primary_snapshot["elements"] = merged_elements
         primary_snapshot["total_elements"] = len(merged_elements)
         print(f"[Merge] Merged {len(merged_elements)} elements from {len(snapshots)} snapshots, start URL: {primary_url}", flush=True)

         # NEW: Handle selected_scenarios (from recommendation checkboxes)
         selected_scenarios = data.get("selected_scenarios")
         if selected_scenarios and isinstance(selected_scenarios, list) and len(selected_scenarios) > 0:
             # Build suite with one test case per selected scenario
             gem = converter.generator
             analyzer = SnapshotAnalyzer(primary_snapshot)
             suite_name = selected_scenarios[0].get("name", "Recommended Test Suite")
             url_str = str(primary_url)
             suite_id = f"suite_{hashlib.md5(str(url_str + str(selected_scenarios)).encode()).hexdigest()[:8]}"

             suite = GeneratedTestSuite(
                 suite_id=suite_id,
                 name=suite_name,
                 url=primary_url,
                 total_elements=len(merged_elements)
             )

             # Rate-limit: cap at 20 scenarios to avoid RPM limit
             MAX_BATCH = 20
             total_scenarios = len(selected_scenarios)
             if total_scenarios > MAX_BATCH:
                 selected_scenarios = selected_scenarios[:MAX_BATCH]
                 print(f"[Generate] Capped to {MAX_BATCH} scenarios (user selected {total_scenarios})", flush=True)

             progress_info = {
                 'total': len(selected_scenarios),
                 'completed': 0,
                 'failed': 0,
                 'skipped': 0,
                 'per_scenario': []
             }

             for i, sc in enumerate(selected_scenarios):
                 sc_desc = sc.get("description", "").strip()
                 sc_name = sc.get("name", "")
                 if not sc_desc:
                     progress_info['skipped'] += 1
                     continue

                 print(f"[Generate] Scenario {i+1}/{len(selected_scenarios)}: {sc_name}", flush=True)

                 scenario_dict = gem._build_custom_scenario(sc_desc, analyzer, primary_url, sc_name)
                 test_case = gem._generate_test_case(scenario_dict, analyzer, use_mock=False, enable_agent=enable_agent, starting_page_url=starting_page_url, enrichment=enrichment)

                 if test_case:
                     suite.test_cases.append(test_case)
                     progress_info['completed'] += 1
                     progress_info['per_scenario'].append({'name': sc_name, 'status': 'success'})
                 else:
                     progress_info['failed'] += 1
                     progress_info['per_scenario'].append({'name': sc_name, 'status': 'failed'})

                 # Delay between scenarios to respect RPM limits
                 if i < len(selected_scenarios) - 1:
                      time.sleep(5)

             if enable_agent and gem.agent:
                 suite.agent_stats = gem.agent.get_statistics()
             else:
                 suite.agent_stats = {
                     'total_cases': 0, 'cases_refined': 0,
                     'avg_initial_quality': 0.0, 'avg_final_quality': 0.0,
                     'quality_improvement': 0.0, 'per_case_details': []
                 }
         else:
             # Existing flow: single scenario string
             suite = converter.convert_snapshot(primary_snapshot, primary_url, scenario=scenario, scenario_name=scenario_name, starting_page_url=starting_page_url, enrichment=enrichment)

         suite_data = suite.to_dict()
         suite_data["session_id"] = session_id
         suite_data["snapshot_ids"] = loaded_snapshot_ids
         suite_data["status"] = "Ready"
         suite_data["generation_model"] = model
         suite_data["api_key_configured"] = bool(api_key)
         suite_data["template_id"] = template_id
         suite_data["template_name"] = template.name
         if selected_scenarios and isinstance(selected_scenarios, list) and len(selected_scenarios) > 0:
             suite_data["generation_progress"] = progress_info

         for idx, test_case in enumerate(suite_data.get("test_cases", [])):
             test_case["id"] = f"{suite_data['suite_id']}_test_{idx + 1}"
             test_case["status"] = "pending"
             test_case["url"] = test_case.get("url") or suite_data.get("url", "")

             # Build starting page goto step for templates
             start_goto_code = ""
             if starting_page_url:
                 start_goto_code = f"""page.goto("{starting_page_url}")
    page.wait_for_load_state('networkidle')
"""

             # Use appropriate generator based on template type
             if template_id == "playwright_direct":
                 test_case["code"] = converter.generator.generate_python_direct_template(
                     suite.test_cases[idx], starting_page_url=starting_page_url
                 )
             elif template.format_type in ["playwright", "hybrid"]:
                 try:
                     perform_ui_steps = converter.generator.generate_python_perform_ui_steps(
                         suite.test_cases[idx], indent=0
                     )
                     render_request = TemplateRenderRequest(
                         template_id=template_id,
                         snapshot=primary_snapshot,
                         test_name=test_case.get("name", f"test_{idx+1}"),
                         url=test_case.get("url", primary_url),
                         test_flow=None,
                      additional_variables={
                              "PERFORM_UI": perform_ui_steps,
                              "STARTING_PAGE_GOTO": start_goto_code,
                              "END_POINT1": data.get("endpoint1", ""),
                              "END_POINT2": data.get("endpoint2", "")
                          }
                     )
                     test_case["code"] = TemplateRenderer.render(render_request)
                 except Exception as render_err:
                     test_case["code"] = converter.generator.generate_convue_template(
                         suite.test_cases[idx]
                     )
             else:
                 test_case["code"] = converter.generator.generate_convue_template(
                     suite.test_cases[idx]
                 )

         # If suite with same name exists, replace it (dedup by name)
         existing_id = None
         for sid, existing in generated_suites.items():
             if existing.get("name") == suite_data.get("name") and sid != suite_data["suite_id"]:
                 existing_id = sid
                 break
         if existing_id:
             existing_session = generated_suites[existing_id].get("session_id", session_id)
             old_dir = _suite_output_dir(existing_session, existing_id)
             if old_dir.exists():
                 import shutil
                 shutil.rmtree(old_dir)
             old_root = Path(GENERATED_TESTS_DIR) / f"{existing_id}_suite.json"
             if old_root.exists():
                 old_root.unlink()
             del generated_suites[existing_id]
             suite_data["suite_id"] = existing_id

         output_dir = _suite_output_dir(session_id, suite_data["suite_id"])
         with open(output_dir / f"{suite_data['suite_id']}_suite.json", "w", encoding="utf-8") as f:
             json.dump(suite_data, f, indent=2)

         file_extension = template.file_extension
         for idx, test_case in enumerate(suite_data.get("test_cases", [])):
             with open(output_dir / f"{suite_data['suite_id']}_test_{idx + 1}.{file_extension}", "w", encoding="utf-8") as f:
                 f.write(test_case["code"])

         with open(Path(GENERATED_TESTS_DIR) / f"{suite_data['suite_id']}_suite.json", "w", encoding="utf-8") as f:
             json.dump(suite_data, f, indent=2)

         generated_suites[suite_data["suite_id"]] = suite_data

         # Include agent statistics if agent was used
         agent_stats = None
         if enable_agent and converter.generator.agent:
             agent_stats = converter.generator.agent.get_statistics()
         suite_data["agent_stats"] = agent_stats

         return jsonify({
             "success": True,
             "suite_id": suite_data["suite_id"],
             "suite": _suite_detail(suite_data),
             "test_cases": suite_data.get("test_cases", []),
             "template_used": template.to_dict(),
             "agent_stats": agent_stats
         })
     except Exception as e:
         return jsonify({"success": False, "error": str(e)}), 500




@app.route("/api/generated-tests", methods=["GET"])
def api_generated_tests():
    """List generated test suites"""
    try:
        suites = [_suite_summary(suite_data) for suite_data in generated_suites.values()]
        suites.sort(key=lambda item: item.get("created") or "", reverse=True)
        return jsonify({"success": True, "suites": suites})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/generated-tests/<suite_id>", methods=["GET", "DELETE"])
def api_generated_test_detail(suite_id):
    """Get or delete generated suite details"""
    try:
        suite_data = generated_suites.get(suite_id)
        if not suite_data:
            return jsonify({"success": False, "error": "Suite not found"}), 404

        if request.method == "DELETE":
            # Delete from disk
            session_id = suite_data.get("session_id", "")
            suite_dir = _suite_output_dir(session_id, suite_id)
            if suite_dir.exists():
                import shutil
                shutil.rmtree(suite_dir)
                print(f"[Delete] Removed suite directory: {suite_dir}", flush=True)
            # Also try flat file (legacy location)
            flat_file = Path(GENERATED_TESTS_DIR) / f"{suite_id}_suite.json"
            if flat_file.exists():
                flat_file.unlink()
                print(f"[Delete] Removed flat suite file: {flat_file}", flush=True)
            # Remove from in-memory dict
            del generated_suites[suite_id]
            return jsonify({"success": True, "message": f"Suite '{suite_data.get('name', suite_id)}' deleted"})

        # GET: return suite detail
        return jsonify({"success": True, **_suite_detail(suite_data)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/generated-tests/export", methods=["POST"])
def api_generated_tests_export():
    """Export a generated test suite as a zip archive or to test runner folder"""
    try:
        data = request.get_json() or {}
        suite_id = data.get("suite_id", "").strip()
        export_format = data.get("format", "zip").strip()

        suite_data = generated_suites.get(suite_id)
        if not suite_data:
            return jsonify({"success": False, "error": "Suite not found"}), 404

        if export_format == "folder":
            target_dir = Path(os.path.join(BASE_DIR, "..", "test_case", "AUTO_GENERATE_CASE"))
            target_dir.mkdir(parents=True, exist_ok=True)
            written = []
            for idx, test_case in enumerate(suite_data.get("test_cases", [])):
                code = test_case.get("code", "")
                name = test_case.get("name", f"test_{idx + 1}")
                safe_name = re.sub(r'[^a-zA-Z0-9_]+', '_', name).strip('_').lower() or f"test_{idx + 1}"
                file_name = f"{safe_name}.py"
                file_path = target_dir / file_name
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(code)
                written.append(file_name)
            return jsonify({
                "success": True,
                "suite_id": suite_id,
                "written": written,
                "count": len(written),
                "path": str(target_dir),
            })

        session_id = suite_data.get("session_id", "session")
        suite_dir = _suite_output_dir(session_id, suite_id)
        zip_path = suite_dir / f"{suite_id}.zip"

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
            suite_json = suite_dir / f"{suite_id}_suite.json"
            if suite_json.exists():
                zipf.write(suite_json, arcname=suite_json.name)
            for js_file in sorted(suite_dir.glob(f"{suite_id}_test_*.js")):
                zipf.write(js_file, arcname=js_file.name)

        return send_file(
            zip_path,
            mimetype="application/zip",
            as_attachment=True,
            download_name=f"{suite_id}.zip",
        )
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/generate/manual-test", methods=["POST"])
def api_generate_manual_test():
    """Generate test cases from manually written scenario steps."""
    try:
        data = request.get_json() or {}
        steps_data = data.get("steps", [])
        text_input = data.get("text", "").strip()
        test_name = data.get("name", "Manual Test").strip()
        url = data.get("url", "").strip()
        template_id = data.get("template_id", "playwright_standard").strip()

        if not steps_data and text_input:
            steps_data = ManualStepConverter.convert_text_to_steps(text_input)

        if not steps_data:
            return jsonify({"success": False, "error": "No steps provided. Add at least one step or paste scenario text."}), 400

        suite = ManualStepConverter.convert_steps(
            steps=steps_data,
            test_name=test_name,
            url=url,
            template_id=template_id,
        )

        perform_ui_code = suite["perform_ui_code"]

        if template_id in ("playwright_standard", "playwright_hybrid"):
            template_content = TemplateManager.get_template_content(template_id)
            if template_content:
                variables = {
                    "FILE_NAME": test_name.replace(" ", "_"),
                    "TEST_NAME": test_name,
                    "URL": url or "https://example.com",
                    "PERFORM_UI": perform_ui_code,
                    "END_POINT1": "",
                    "END_POINT2": "",
                }
                full_code = TemplateRenderer._render_with_variables(template_content, variables)
                suite["test_cases"][0]["code"] = full_code
            else:
                suite["test_cases"][0]["code"] = perform_ui_code
        else:
            suite["test_cases"][0]["code"] = perform_ui_code

        suite_dir = Path(GENERATED_TESTS_DIR) / "manual" / suite["suite_id"]
        suite_dir.mkdir(parents=True, exist_ok=True)

        with open(suite_dir / f"{suite['suite_id']}_suite.json", "w", encoding="utf-8") as f:
            json.dump(suite, f, indent=2)

        ext = "py"
        if template_id == "javascript_mocha" or template_id == "javascript_jest":
            ext = "js"
        with open(suite_dir / f"{suite['suite_id']}_test_1.{ext}", "w", encoding="utf-8") as f:
            f.write(suite["test_cases"][0]["code"])

        with open(Path(GENERATED_TESTS_DIR) / f"{suite['suite_id']}_suite.json", "w", encoding="utf-8") as f:
            json.dump(suite, f, indent=2)

        generated_suites[suite["suite_id"]] = suite

        return jsonify({
            "success": True,
            "suite_id": suite["suite_id"],
            "name": test_name,
            "test_cases": suite["test_cases"],
            "perform_ui_code": perform_ui_code,
            "message": f"Manual test '{test_name}' generated successfully with {len(steps_data)} steps.",
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/docs/<path:doc_name>", methods=["GET"])
def serve_docs(doc_name):
    """Serve local markdown/text documentation files."""
    try:
        docs_root = Path(os.path.join(BASE_DIR, "..")).resolve()
        file_path = (docs_root / doc_name).resolve()
        if docs_root not in file_path.parents and file_path != docs_root:
            return "Invalid path", 400
        if file_path.suffix.lower() not in {".md", ".txt"} or not file_path.is_file():
            return "Document not found", 404
        return send_file(file_path, mimetype="text/plain")
    except Exception:
        return "Document not found", 404


# ============================================================================
# Phase 4b: Template Routes
# ============================================================================

@app.route("/dashboard", methods=["GET"])
def dashboard():
    """Dashboard home page"""
    return render_template("index.html")


@app.route("/recorder", methods=["GET"])
def recorder_page():
    """Recording interface"""
    return render_template("recorder.html")


@app.route("/snapshots", methods=["GET"])
def snapshots_page():
    """Snapshot manager"""
    return render_template("snapshots.html")


@app.route("/generator", methods=["GET"])
def generator_page():
    """Test generator UI"""
    return render_template("generator.html")


@app.route("/tests", methods=["GET"])
def tests_page():
    """Test browser and manager"""
    return render_template("tests.html")


@app.route("/api/debug/fetch", methods=["GET"])
def api_debug_fetch():
    """Debug: fetch a URL through the proxy and show raw info (no bridge injection)"""
    target_url = request.args.get("url", "").strip()
    if not target_url:
        return jsonify({"error": "url parameter required"}), 400
    if not _is_safe_target_url(target_url):
        return jsonify({"error": "invalid URL"}), 400

    # Create a temp session for this fetch
    debug_session = str(uuid.uuid4())[:8]
    storage.create_session(debug_session, f"debug_{debug_session}")
    active_sessions[debug_session] = {"url": target_url, "status": "debug"}

    try:
        upstream = _proxy_fetch(debug_session, target_url)
        content_type = upstream.headers.get("Content-Type", "")
        body = upstream.read()
        status = upstream.status
        resolved_url = upstream.geturl()

        result = {
            "url": resolved_url,
            "status": status,
            "content_type": content_type,
            "content_length": len(body),
            "headers": dict(upstream.headers.items()),
        }

        if "text/html" in content_type:
            html = body.decode("utf-8", errors="ignore")
            # Check for CSP meta tags before/after stripping
            csp_count_before = len(re.findall(r'Content-Security-Policy', html, re.IGNORECASE))
            csp_stripped = re.sub(
                r'<meta[\s\S]*?Content-Security-Policy[\s\S]*?>', '', html, flags=re.IGNORECASE
            )
            csp_count_after = len(re.findall(r'Content-Security-Policy', csp_stripped, re.IGNORECASE))
            result["csp_meta_before"] = csp_count_before
            result["csp_meta_after"] = csp_count_after
            result["html_preview"] = html[:2000]
        else:
            result["body_preview"] = body[:500].decode("utf-8", errors="ignore")
            result["csp_meta_before"] = 0
            result["csp_meta_after"] = 0

        # Cleanup
        active_sessions.pop(debug_session, None)
        storage.delete_session(debug_session, archive=False)

        return jsonify({"success": True, "debug": result})
    except Exception as e:
        active_sessions.pop(debug_session, None)
        storage.delete_session(debug_session, archive=False)
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/playwright-test-page")
def _playwright_test_page():
    return """<!DOCTYPE html>
<html><head><title>Test Page</title></head><body>
<h1>Playwright Test Page</h1>
<button id="login-btn" role="button" aria-label="Login">Login</button>
<input type="email" placeholder="Enter email" />
<input type="password" placeholder="Enter password" />
<select><option>Option 1</option></select>
<a href="#">Forgot Password?</a>
</body></html>"""


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "1") == "1", port=5001)
