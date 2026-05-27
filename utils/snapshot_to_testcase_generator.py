"""
Snapshot to Test Case Generator using Gemma 4 Model

Converts page snapshots into AI-generated test cases using the Gemma 4 model.
Parses snapshots, analyzes UI patterns, and generates ConVue-compatible test cases.
"""

import json
import re
import time
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import hashlib

from .logging_config import logger, LogCollector




@dataclass
class TestStep:
    """Single test step"""
    action: str  # "click", "fill", "verify", "navigate", etc.
    target: str  # element selector or identifier
    value: Optional[str] = None  # value to enter for fill actions
    expected: Optional[str] = None  # expected result for verify actions
    description: str = ""  # human-readable description

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "target": self.target,
            "value": self.value,
            "expected": self.expected,
            "description": self.description
        }


@dataclass
class TestCase:
    """Generated test case"""
    name: str
    description: str
    steps: List[TestStep] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    priority: str = "medium"  # low, medium, high
    url: str = ""
    test_type: str = "functional"  # functional, regression, smoke, etc.

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "steps": [step.to_dict() for step in self.steps],
            "tags": self.tags,
            "priority": self.priority,
            "url": self.url,
            "test_type": self.test_type
        }


@dataclass
class GeneratedTestSuite:
    """Suite of generated test cases"""
    suite_id: str
    name: str
    test_cases: List[TestCase] = field(default_factory=list)
    created_at: str = ""
    url: str = ""
    page_title: str = ""
    generation_model: str = "gemma-4"
    total_elements: int = 0
    captured_endpoints: List[Dict[str, Any]] = field(default_factory=list)

    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "suite_id": self.suite_id,
            "name": self.name,
            "test_cases": [tc.to_dict() for tc in self.test_cases],
            "created_at": self.created_at,
            "url": self.url,
            "page_title": self.page_title,
            "generation_model": self.generation_model,
            "total_elements": self.total_elements,
            "total_test_cases": len(self.test_cases),
            "captured_endpoints": self.captured_endpoints
        }


class SnapshotAnalyzer:
    """Analyzes snapshots to extract test scenarios"""

    def __init__(self, snapshot: Dict[str, Any]):
        """Initialize analyzer with snapshot data
        
        Args:
            snapshot: Snapshot data with elements and metadata
        """
        self.snapshot = snapshot
        self.elements = snapshot.get("elements", [])
        self.page_structure = snapshot.get("page_structure", {})
        self._enrich_sidebar_icons_tooltips()

    def _enrich_sidebar_icons_tooltips(self) -> None:
        FA_STYLES = {"fa", "fa-solid", "fa-regular", "fa-light", "fa-thin", "fa-duotone", "fa-brands", "fa-kit"}
        ICON_LABEL_MAP = {
            "fa-gear": "Settings", "fa-cog": "Settings",
            "fa-user": "Users", "fa-users": "Users",
            "fa-home": "Dashboard", "fa-tachometer": "Dashboard",
            "fa-bell": "Notifications", "fa-envelope": "Messages",
            "fa-sign-out": "Logout", "fa-sign-in": "Login",
            "ti-layout-tab": "Manage Projects",
            "ti-users": "Manage Users",
            "ti-calendar": "Manage Holidays",
            "ti-settings": "Settings",
        }
        # Collect A.q-item nav links in the sidebar (those with "q-item" in selector)
        a_labels = {}
        for idx, e in enumerate(self.elements):
            if (e.get("tag_name") or "").upper() != "A":
                continue
            sel = e.get("selector", "")
            if "q-item" not in sel:
                continue
            text = (e.get("text_content") or "").strip()
            if text:
                a_labels[idx] = text
        a_sorted = sorted(a_labels.keys())
        nth_to_label = {}
        for pos, idx in enumerate(a_sorted, 1):
            nth_to_label[pos] = a_labels[idx]

        # Collect DIV.q-item section headers
        div_labels = {}
        for idx, e in enumerate(self.elements):
            if (e.get("tag_name") or "").upper() != "DIV":
                continue
            sel = e.get("selector", "")
            if "q-item" not in sel or "q-item__section" in sel:
                continue
            text = (e.get("text_content") or "").strip()
            if text:
                div_labels[idx] = text
        div_sorted = sorted(div_labels.keys())
        div_nth_to_label = {}
        for pos, idx in enumerate(div_sorted, 1):
            div_nth_to_label[pos] = div_labels[idx]

        # For each sidebar I element, match by nth-child and set tooltip_text
        for e in self.elements:
            if e.get("tag_name") != "I":
                continue
            sel = e.get("selector", "")
            if "q-item__section" not in sel:
                continue
            if e.get("tooltip_text"):
                continue
            m = re.match(r'^(\w+):nth-child\((\d+)\)', sel)
            if m:
                parent_tag = m.group(1).lower()
                nth = int(m.group(2))
                if parent_tag == "a":
                    label = nth_to_label.get(nth, "")
                    if label:
                        e["tooltip_text"] = label
                        continue
                elif parent_tag == "div":
                    label = div_nth_to_label.get(nth, "")
                    if label:
                        e["tooltip_text"] = label
                        continue
            # Fallback: derive label from icon class
            cls = (e.get("attributes") or {}).get("class", "")
            for icn, lbl in ICON_LABEL_MAP.items():
                if icn in cls:
                    e["tooltip_text"] = lbl
                    break

    def extract_forms(self) -> List[Dict[str, Any]]:
        """Extract form elements and structure
        
        Returns:
            List of form data dictionaries
        """
        forms = []
        form_elements = [e for e in self.elements if e.get("tag_name") in ["FORM", "INPUT", "SELECT", "TEXTAREA"]]
        
        for elem in form_elements:
            forms.append({
                "selector": elem.get("selector"),
                "type": elem.get("attributes", {}).get("type", "text"),
                "placeholder": elem.get("attributes", {}).get("placeholder", ""),
                "required": elem.get("attributes", {}).get("required", False),
                "role": elem.get("role")
            })
        
        return forms

    def _pw_locator_str(self, elem: Dict[str, Any]) -> str:
        """Get the best Playwright locator string from an element's pw field."""
        pw = elem.get("pw", {})
        if not pw:
            return elem.get("selector", "")
        key = list(pw.keys())[0]
        return pw[key]

    def extract_buttons(self) -> List[Dict[str, Any]]:
        """Extract button elements
        
        Returns:
            List of button data
        """
        buttons = []
        seen = set()
        button_elements = [e for e in self.elements if e.get("tag_name") in ["BUTTON", "A", "INPUT"] 
                          and e.get("role") in ["button", "link", None]]
        
        for elem in button_elements:
            loc = self._pw_locator_str(elem)
            row_ctx = elem.get("row_context", [])
            dedup_key = loc if not row_ctx else loc + '|row:' + '|'.join(str(c) for c in row_ctx)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)
            if elem.get("tag_name") == "INPUT" and elem.get("attributes", {}).get("type") not in ["text", "email", "password"]:
                buttons.append({
                    "selector": loc,
                    "text": elem.get("text_content", ""),
                    "action": elem.get("attributes", {}).get("type", "button"),
                    "role": elem.get("role")
                })
            elif elem.get("tag_name") in ["BUTTON", "A"]:
                buttons.append({
                    "selector": loc,
                    "text": elem.get("text_content", ""),
                    "role": elem.get("role")
                })
        
        return buttons

    def extract_inputs(self) -> List[Dict[str, Any]]:
        """Extract input fields
        
        Returns:
            List of input field data
        """
        inputs = []
        seen = set()
        input_elements = [e for e in self.elements if e.get("tag_name") == "INPUT" 
                         and e.get("attributes", {}).get("type") in ["text", "email", "password", "number", "tel"]]
        
        for elem in input_elements:
            loc = self._pw_locator_str(elem)
            if loc in seen:
                continue
            seen.add(loc)
            inputs.append({
                "selector": loc,
                "type": elem.get("attributes", {}).get("type"),
                "placeholder": elem.get("attributes", {}).get("placeholder", ""),
                "label": elem.get("accessible_name", ""),
                "required": "required" in elem.get("attributes", {})
            })
        
        return inputs

    def extract_links(self) -> List[Dict[str, Any]]:
        """Extract navigation links
        
        Returns:
            List of link data
        """
        links = []
        link_elements = [e for e in self.elements if e.get("tag_name") == "A"]
        
        for elem in link_elements:
            links.append({
                "selector": self._pw_locator_str(elem) or elem.get("selector"),
                "text": elem.get("text_content", ""),
                "href": elem.get("attributes", {}).get("href", ""),
                "target": elem.get("attributes", {}).get("target", "_self")
            })
        
        return links

    def extract_sidebar(self) -> List[Dict[str, Any]]:
        items = []
        seen = set()
        FA_STYLES = {"fa", "fa-solid", "fa-regular", "fa-light", "fa-thin", "fa-duotone", "fa-brands", "fa-kit"}

        # Collect icon elements inside .q-item__section — these have reliable pw locators
        sidebar_icons = []
        for e in self.elements:
            if e.get("tag_name") != "I":
                continue
            sel = e.get("selector", "")
            if "q-item__section" not in sel:
                continue
            pw = e.get("pw", {})
            pw_val = list(pw.values())[0] if pw else ""
            icon_sel = pw_val or sel
            # Extract icon class
            cls = (e.get("attributes") or {}).get("class", "")
            parts = cls.split()
            fa_names = [c for c in parts if c.startswith("fa-") and c not in FA_STYLES]
            ti_names = [c for c in parts if c.startswith("ti-")]
            icon_cls = (fa_names[0] if fa_names else (ti_names[0] if ti_names else ""))
            # Determine parent tag from selector: "a:nth-child(2) > .q-item__section i" → parent_tag="a"
            m = re.match(r'^(\w+):nth-child\((\d+)\)', sel)
            parent_tag = m.group(1) if m else ""
            parent_nth = int(m.group(2)) if m else 0
            sidebar_icons.append({
                "elem": e,
                "icon_cls": icon_cls,
                "parent_tag": parent_tag,
                "parent_nth": parent_nth,
                "pw_val": pw_val,
                "sel": sel,
            })

        # Collect nav link elements (A.q-item with href) for label + href matching
        nav_links = []
        for e in self.elements:
            tag = (e.get("tag_name") or "").upper()
            sel = (e.get("selector") or "")
            href = (e.get("attributes") or {}).get("href", "")
            if tag == "A" and href and "q-item" in sel:
                nav_links.append(e)

        # Determine nth-child for each nav link among same-tag sidebar elements
        def _nth_of(elem):
            tag = (elem.get("tag_name") or "").lower()
            try:
                idx = next(i for i, e in enumerate(self.elements) if e is elem)
            except StopIteration:
                return 0
            return 1 + sum(1 for e3 in self.elements[:idx]
                           if (e3.get("tag_name") or "").lower() == tag
                           and "q-item" in (e3.get("selector") or ""))

        # Build icon-to-nav-link mapping by nth-child
        icon_parent_map = {}  # (parent_tag, parent_nth) -> sidebar_icons entry
        for ic in sidebar_icons:
            if ic["parent_tag"]:
                icon_parent_map[(ic["parent_tag"], ic["parent_nth"])] = ic

        # Create sidebar items from nav links, using icon pw locators when available
        for e in nav_links:
            text = (e.get("text_content") or "").strip()
            if not text:
                continue
            label_lower = text.lower()
            if label_lower in seen:
                continue
            seen.add(label_lower)
            href = (e.get("attributes") or {}).get("href", "")
            nth = _nth_of(e)
            ic = icon_parent_map.get(("a", nth))
            icon_cls = ic["icon_cls"] if ic else ""
            tag_sel = ic["pw_val"] or ic["sel"] if ic else e.get("selector", "")
            items.append({
                "selector": tag_sel,
                "label": text,
                "icon": icon_cls,
                "href": href,
                "tag_sel": tag_sel,
            })

        # Add section headers (DIV.q-item with fa- icon) not covered by nav links
        for e in self.elements:
            tag = (e.get("tag_name") or "").upper()
            sel = (e.get("selector") or "")
            if tag != "DIV" or "q-item" not in sel or "q-item__section" in sel:
                continue
            text = (e.get("text_content") or "").strip()
            nth = _nth_of(e)
            ic = icon_parent_map.get(("div", nth))
            icon_cls = ic["icon_cls"] if ic else ""
            label = text or (icon_cls.replace("fa-", "").replace("ti-", "").replace("-", " ").title() if icon_cls else "")
            if not label:
                continue
            if label.lower() in seen:
                continue
            seen.add(label.lower())
            tag_sel = ic["pw_val"] or ic["sel"] if ic else sel
            items.append({
                "selector": tag_sel,
                "label": label,
                "icon": icon_cls,
                "href": "",
                "tag_sel": tag_sel,
            })

        items.sort(key=lambda x: (1 if x["href"] else 0, x["label"]))
        return items

    def _extract_icon_class(self, elem) -> str:
        """Extract icon class (fa-* or ti-*) from an element's attributes or child elements."""
        FA_STYLES = {"fa", "fa-solid", "fa-regular", "fa-light", "fa-thin", "fa-duotone", "fa-brands", "fa-kit"}
        cls = (elem.get("attributes") or {}).get("class", "")
        parts = cls.split()
        fa_names = [c for c in parts if c.startswith("fa-") and c not in FA_STYLES]
        if fa_names:
            return fa_names[0]
        ti_names = [c for c in parts if c.startswith("ti-")]
        if ti_names:
            return ti_names[0]
        # Check child icon elements
        sel = elem.get("selector", "")
        icon_elem = next((e2 for e2 in self.elements 
                        if e2.get("tag_name") == "I" and sel in (e2.get("selector", ""))), None)
        if icon_elem:
            cls2 = (icon_elem.get("attributes") or {}).get("class", "")
            fa2 = [c for c in cls2.split() if c.startswith("fa-") and c not in FA_STYLES]
            if fa2: return fa2[0]
            ti2 = [c for c in cls2.split() if c.startswith("ti-")]
            if ti2: return ti2[0]
        return ""

    def analyze_page_structure(self) -> Dict[str, Any]:
        """Analyze overall page structure
        
        Returns:
            Dictionary with page structure analysis
        """
        return {
            "headings": self.page_structure.get("headings", 0),
            "forms": self.page_structure.get("forms", 0),
            "inputs": len(self.extract_inputs()),
            "buttons": len(self.extract_buttons()),
            "links": len(self.extract_links()),
            "total_elements": len(self.elements)
        }

    def generate_scenarios(self, url: str = "") -> List[Dict[str, Any]]:
        """Generate test scenarios from page analysis — diverse scenarios beyond basic 3.
        
        Args:
            url: The page URL to include in scenarios
            
        Returns:
            List of potential test scenarios
        """
        scenarios = []
        inputs = self.extract_inputs()
        buttons = self.extract_buttons()
        links = self.extract_links()
        forms = self.extract_forms()
        structure = self.analyze_page_structure()

        # 1. Form Submission — basic positive flow
        if inputs and buttons:
            scenarios.append({
                "name": "Form Submission",
                "description": "Test filling out and submitting a form",
                "type": "functional",
                "priority": "high",
                "elements": inputs + buttons,
                "url": url
            })

        # 2. Form Validation — negative/edge cases
        if inputs and buttons:
            scenarios.append({
                "name": "Form Validation",
                "description": "Test form validation with empty fields and invalid data",
                "type": "negative",
                "priority": "high",
                "elements": inputs + buttons,
                "url": url
            })

        # 3. Input Field Interaction — fill + clear + verify
        if inputs:
            scenarios.append({
                "name": "Input Field Interaction",
                "description": "Test filling input fields and verifying placeholder labels",
                "type": "ui",
                "priority": "medium",
                "elements": inputs[:3],
                "url": url
            })

        # 4. Navigation — click single link
        if links:
            scenarios.append({
                "name": "Navigation",
                "description": "Test clicking navigation links",
                "type": "functional",
                "priority": "medium",
                "elements": links[:1],
                "url": url
            })

        # 5. Link Chain — click multiple links in sequence
        if len(links) >= 2:
            scenarios.append({
                "name": "Link Interaction Chain",
                "description": "Test clicking multiple links sequentially",
                "type": "functional",
                "priority": "medium",
                "elements": links[:3],
                "url": url
            })

        # 6. Element Visibility — smoke test key elements
        if self.elements:
            scenarios.append({
                "name": "Element Visibility",
                "description": "Test that all key elements are visible on page",
                "type": "smoke",
                "priority": "high",
                "elements": self.elements[:5],
                "url": url
            })

        # 7. Button State Interaction — all clickable buttons/links
        all_buttons = buttons + [{
            "selector": l.get("selector", ""),
            "text": l.get("text", "link"),
            "action": "click"
        } for l in links]
        if len(all_buttons) >= 2:
            scenarios.append({
                "name": "Button & Link Interaction",
                "description": "Test clicking various buttons and links on page",
                "type": "functional",
                "priority": "medium",
                "elements": all_buttons[:4],
                "url": url
            })

        # 8. Page State — verify page structure elements
        if structure.get("headings", 0) > 0:
            heading_els = [e for e in self.elements if e.get("tag_name") in ("H1", "H2", "H3", "H4")]
            if heading_els:
                scenarios.append({
                    "name": "Page Structure Verification",
                    "description": "Verify page headings and structure are correct",
                    "type": "smoke",
                    "priority": "low",
                    "elements": heading_els[:5],
                    "url": url
                })

        # 9. Select/Dropdown Interaction
        select_els = [e for e in self.elements if e.get("tag_name") == "SELECT"]
        if select_els:
            scenarios.append({
                "name": "Dropdown Selection",
                "description": "Test selecting options from dropdown menus",
                "type": "functional",
                "priority": "medium",
                "elements": select_els[:3],
                "url": url
            })

        # 10. Sidebar Navigation — if sidebar menu items are detected
        sidebar_items = self.extract_sidebar()
        if sidebar_items:
            scenarios.append({
                "name": "Sidebar Navigation",
                "description": "Test navigating through sidebar menu items",
                "type": "functional",
                "priority": "high",
                "elements": sidebar_items,
                "url": url,
                "sidebar_items": sidebar_items,
            })

        return scenarios


class TestCaseGenerator:
    """Generates test cases from snapshots"""

    def __init__(self, gemma_api_key: Optional[str] = None, model: str = "google/gemma-4-31b-it:free", enable_agent: bool = True):
        """Initialize test case generator
        
        Args:
            gemma_api_key: API key for Gemma 4 (optional for mock mode)
            model: OpenRouter model identifier
            enable_agent: Use agentic loop for test generation refinement (default True)
        """
        self.gemma_api_key = gemma_api_key
        self.model = model
        self.api_endpoint = "https://openrouter.ai/api/v1/chat/completions"
        self.enable_agent = enable_agent
        self.agent = None  # Will be lazy-initialized when needed

    def _extract_edit_fields(self, text: str) -> list:
        fields = []
        for part in re.split(r'[,;]|lalu\s*|kemudian\s*|dan\s*', text):
            part = part.strip().lower()
            m = re.search(r'^(?:ganti|ubah)\s+(.+?)(?:\s+menjadi\s+.*)?$', part)
            if m:
                field = m.group(1).strip()
                if field:
                    fields.append(field)
        return fields

    @staticmethod
    def _extract_locator_selector(target: str) -> str:
        """Extract CSS selector from locator(...) or page.locator(...)."""
        if not target:
            return ""
        m = re.match(r"(?:page\.)?locator\((['\"])(.*?)\1\)(?:\.first|\.nth\(\d+\))?$", target)
        if m:
            return m.group(2)
        return ""

    @staticmethod
    def _pw_to_display(pw_str: str) -> str:
        """Convert pw value to → locator: display format.
        
        getByRole('link', { name: 'Manage Projects' })
          → page.get_by_role('link', name='Manage Projects')
        
        CSS selectors like button.btn-action:has(i.fa-copy)
          → returned as-is
        """
        if not pw_str:
            return ""
        if pw_str.startswith("getByRole"):
            result = pw_str.replace("getByRole", "get_by_role", 1)
            # Convert { name: 'Foo' } → name='Foo'
            result = re.sub(r"\{(\s*(\w+)\s*):\s*'([^']*)'\s*\}", r"\2='\3'", result)
            return f"page.{result}"
        method_map = {
            'getByText': 'get_by_text',
            'getByPlaceholder': 'get_by_placeholder',
            'getByLabel': 'get_by_label',
            'getByTestId': 'get_by_test_id',
            'getByAltText': 'get_by_alt_text',
            'getByTitle': 'get_by_title',
        }
        for js, py in method_map.items():
            if pw_str.startswith(js):
                result = pw_str.replace(js, py, 1)
                return f"page.{result}"
        role_display = TestCaseGenerator._css_has_text_to_role(pw_str)
        if role_display:
            return role_display
        return pw_str

    @staticmethod
    def _css_has_text_to_role(target: str) -> str:
        """Convert simple CSS text selectors back to role locators when possible."""
        if not target:
            return ""

        normalized = target.strip()
        suffix = ""

        wrapper_match = re.match(r"^(?:page\.)?locator\((['\"])(.*?)\1\)(.*)$", normalized)
        if wrapper_match:
            normalized = wrapper_match.group(2).strip()
            suffix = wrapper_match.group(3) or ""

        role_map = {
            "button": "button",
            "a": "link",
            "link": "link",
        }

        for css_tag, role_name in role_map.items():
            pattern = rf"^{css_tag}(?:\.[\w-]+)*:has-text\((['\"])(.*?)\1\)$"
            text_match = re.match(pattern, normalized)
            if text_match:
                text_value = text_match.group(2).replace("\\", "\\\\").replace("'", "\\'")
                return f"page.get_by_role('{role_name}', name='{text_value}'){suffix}"

        return ""

    @staticmethod
    def _fix_ai_target(target: str) -> str:
        """Post-process AI-generated target to fix common mistakes."""
        if not target:
            return target
        # Fix JS-style filter({ hasText: 'Value' }) → filter(has_text='Value')
        target = re.sub(
            r"\.filter\(\{\s*hasText\s*:\s*'([^']*)'\s*\}\)",
            lambda m: f".filter(has_text='{m.group(1).capitalize()}')",
            target
        )
        # Fix double-quoted has_text="Value" → has_text='Value' for consistency
        target = re.sub(
            r"\.filter\(has_text=\"([^\"]+)\"\)",
            lambda m: f".filter(has_text='{m.group(1).capitalize()}')",
            target
        )
        # Fix nested single quotes in :has-text('...') inside .locator('...')
        target = re.sub(r":has-text\('([^']*)'\)", r':has-text("\1")', target)
        role_target = TestCaseGenerator._css_has_text_to_role(target)
        if role_target:
            target = role_target
        # Fix AI wrapping getByRole in page.locator('...') 
        # e.g. page.locator('getByRole("link", { name: "Manage Projects" })') 
        #   → page.get_by_role('link', name='Manage Projects')
        if "getByRole" in target and "page.locator('getByRole" in target:
            m = re.search(r"page\.locator\('(.+)'\)", target)
            if m:
                inner = m.group(1)
                inner_norm = inner.replace('"', "'")
                converted = TestCaseGenerator._pw_to_display(inner_norm)
                if converted.startswith("page."):
                    target = target.replace(f"page.locator('{inner}')", converted)
        return target

    @staticmethod
    def _fix_target_locator(target: str, elements: List[Dict], desc: str = "") -> str:
        """Replace AI-generated locator selector with correct one from element data.
        
        Corrects when AI guesses wrong selectors (e.g. fa-trash instead of has-text("delete"),
        button.btn-edit instead of has-text("edit"), fa-ftp instead of fa-upload).
        
        Uses scoring: text/tooltip match (+3), action keyword match (+2), row match (+2).
        """
        if not target:
            return target
        was_wrapped = False
        if not target.startswith("page.locator"):
            if target.startswith("getBy") or target.startswith("page."):
                return target
            target = f"page.locator('{target}')"
            was_wrapped = True
        # Find the LAST .locator('...') in target (the button locator, not the row 'tr' locator)
        matches = list(re.finditer(r"\.locator\('([^']+)'\)", target))
        if not matches:
            matches = list(re.finditer(r'\.locator\("([^"]+)"\)', target))
        if not matches:
            return TestCaseGenerator._unwrap_target(target, was_wrapped)
        last_m = matches[-1]
        current_sel = last_m.group(1)
        start, end = last_m.start(), last_m.end()
        # Extract row value from filter(has_text='X')
        row_match = re.search(r"filter\(has_text=['\"]([^'\"]+)['\"]\)", target)
        row_val = row_match.group(1).strip().lower() if row_match else ""
        # Build candidates from button.btn-action elements only
        candidates = []
        for e in elements:
            pw = e.get("pw", {})
            pw_val = list(pw.values())[0] if pw else ""
            raw_sel = TestCaseGenerator._extract_locator_selector(pw_val)
            if not raw_sel or not raw_sel.startswith("button.btn-action"):
                continue
            tip = (e.get("tooltip_text", "") or "").lower()
            txt = (e.get("text_content", "") or "").strip().lower()
            row_ctx = e.get("row_context", [])
            # Exact match: AI already has the right selector
            if raw_sel == current_sel:
                return TestCaseGenerator._unwrap_target(target, was_wrapped)
            # Score this element
            score = 0
            if desc:
                dl = desc.lower()
                # Text content in description (e.g. "edit" in "Klik edit untuk Aldi")
                if txt and txt in dl:
                    score += 3
                # Tooltip in description (e.g. "change" in "Klik change")
                if tip and tip in dl:
                    score += 3
                # Action keyword matching (Indonesian → English tooltip)
                if tip == "delete" and any(w in dl for w in ["hapus", "delete", "remove", "trash"]):
                    score += 2
                if tip == "change" and any(w in dl for w in ["edit", "ubah", "ganti", "change"]):
                    score += 2
                if tip == "upload data file" and any(w in dl for w in ["upload", "unggah", "ftp"]):
                    score += 2
                if tip == "copy data" and any(w in dl for w in ["copy", "salin", "duplicate", "kopi"]):
                    score += 2
            # Row matching
            if row_val and any(row_val in str(c).lower() for c in row_ctx):
                score += 2
            candidates.append((score, raw_sel, tip))
        if candidates:
            candidates.sort(key=lambda x: -x[0])
            best_score, best_sel, best_tip = candidates[0]
            if best_score > 0 and best_sel != current_sel:
                result = target[:start] + f".locator('{best_sel}')" + target[end:]
                return TestCaseGenerator._unwrap_target(result, was_wrapped)
        # Fallback: text/tooltip matching for non-row elements
        tip_to_sel = {}
        text_to_sel = {}
        for e in elements:
            pw = e.get("pw", {})
            pw_val = list(pw.values())[0] if pw else ""
            sel = TestCaseGenerator._extract_locator_selector(pw_val)
            if not sel or not sel.startswith("button.btn-action"):
                continue
            tip = e.get("tooltip_text", "")
            if tip:
                tip_to_sel[tip.lower()] = sel
            txt = e.get("text_content", "").strip().lower()
            if txt:
                text_to_sel[txt] = sel
        all_sels = set(tip_to_sel.values()) | set(text_to_sel.values())
        if current_sel in all_sels:
            return TestCaseGenerator._unwrap_target(target, was_wrapped)
        if desc:
            desc_lower = desc.lower()
            for tip_lower, correct_sel in tip_to_sel.items():
                if tip_lower in desc_lower and current_sel != correct_sel:
                    result = target[:start] + f".locator('{correct_sel}')" + target[end:]
                    return TestCaseGenerator._unwrap_target(result, was_wrapped)
            for txt, correct_sel in text_to_sel.items():
                if txt in desc_lower and current_sel != correct_sel:
                    result = target[:start] + f".locator('{correct_sel}')" + target[end:]
                    return TestCaseGenerator._unwrap_target(result, was_wrapped)
        return TestCaseGenerator._unwrap_target(target, was_wrapped)
        
        last_m = matches[-1]
        current_sel = last_m.group(1)
        start, end = last_m.start(), last_m.end()
        
        # REJECT fake selectors that don't exist in snapshot (e.g. fa-ftp when only fa-users exists)
        if current_sel not in valid_selectors:
            # Check if this looks like a fake icon class (e.g. has(i.fa-xxx) where fa-xxx doesn't exist)
            if "has(i.fa-" in current_sel:
                icon_match = re.search(r"has\(i\.fa-([a-z-]+)\)", current_sel)
                if icon_match:
                    # Try to find the BEST matching button by scoring description vs button attributes
                    candidates = []
                    desc_lower = (desc or "").lower()
                    
                    for e in elements:
                        pw = e.get("pw", {})
                        pw_val = list(pw.values())[0] if pw else ""
                        raw_sel = TestCaseGenerator._extract_locator_selector(pw_val)
                        if not raw_sel or not raw_sel.startswith("button.btn-action"):
                            continue
                        
                        score = 0
                        tip = (e.get("tooltip_text", "") or "").lower()
                        txt = (e.get("text_content", "") or "").strip().lower()
                        
                        # Strong match: tooltip contains description text
                        if tip and tip in desc_lower:
                            score += 10
                        # Medium match: description contains tooltip
                        if tip and any(word in desc_lower for word in tip.split()):
                            score += 5
                        # Weak match: just has an icon button
                        if "has(i.fa-" in raw_sel:
                            score += 1
                        
                        candidates.append((score, raw_sel))
                    
                    if candidates:
                        candidates.sort(key=lambda x: -x[0])
                        best_score, best_sel = candidates[0]
                        if best_sel:
                            result = target[:start] + f".locator('{best_sel}')" + target[end:]
                            return TestCaseGenerator._unwrap_target(result, was_wrapped)
                # If no fallback, return the original (will show error in test)
                return TestCaseGenerator._unwrap_target(target, was_wrapped)
        
        # Perfect match
        if current_sel in valid_selectors:
            return TestCaseGenerator._unwrap_target(target, was_wrapped)
        
        # Extract row value from filter(has_text='...')
        row_match = re.search(r"filter\(has_text=['\"]([^'\"]+)['\"]\)", target)
        row_val = row_match.group(1).strip().lower() if row_match else ""
        
        # Build scoring candidates
        candidates = []
        for e in elements:
            pw = e.get("pw", {})
            pw_val = list(pw.values())[0] if pw else ""
            raw_sel = TestCaseGenerator._extract_locator_selector(pw_val)
            if not raw_sel or not raw_sel.startswith("button.btn-action"):
                continue
            
            tip = (e.get("tooltip_text", "") or "").lower()
            txt = (e.get("text_content", "") or "").strip().lower()
            row_ctx = e.get("row_context", [])
            
            score = 0
            desc_lower = (desc or "").lower()
            
            # Text matches (for has-text buttons)
            if txt:
                if txt in desc_lower:
                    score += 5
                if "edit" in txt and any(w in desc_lower for w in ["edit", "ubah", "ganti"]):
                    score += 4
                if "delete" in txt and any(w in desc_lower for w in ["hapus", "delete", "trash"]):
                    score += 4
            
            # Tooltip matches (for icon buttons)
            if tip:
                if "copy" in tip and "copy" in desc_lower:
                    score += 3
                if "upload" in tip and "upload" in desc_lower:
                    score += 3
                if tip in desc_lower:
                    score += 2
            
            # Row context match
            if row_val and row_ctx and any(row_val in str(c).lower() for c in row_ctx):
                score += 2
            
            candidates.append((score, raw_sel))
        
        if candidates:
            candidates.sort(key=lambda x: -x[0], reverse=True)
            best_score, best_sel = candidates[0]
            if best_score > 0 and best_sel != current_sel:
                result = target[:start] + f".locator('{best_sel}')" + target[end:]
                return TestCaseGenerator._unwrap_target(result, was_wrapped)
        
        return TestCaseGenerator._unwrap_target(target, was_wrapped)
    @staticmethod
    def _unwrap_target(target: str, was_wrapped: bool) -> str:
        """Remove page.locator('...') wrapper if target was originally bare CSS."""
        if not was_wrapped:
            return target
        m = re.match(r"^page\.locator\((['\"])(.*)\1\)$", target)
        if m:
            return m.group(2)
        return target

    @staticmethod
    def _build_row_aware_target(row_key: str, target: str, elem_selector: str) -> str:
        """Build a safe row-aware locator using valid Python string quoting."""
        base_selector = TestCaseGenerator._extract_locator_selector(target) or elem_selector or ""
        if not row_key or not base_selector:
            return target
        # json.dumps ensures proper quoting for Python string literals (double-quoted)
        return (
            f"page.locator({json.dumps('tr')})"
            f".filter(has_text={json.dumps(row_key)})"
            f".locator({json.dumps(base_selector)})"
        )

    def _summarize_scenario_title(self, text: str) -> str:
        ganti_fields = self._extract_edit_fields(text)
        if ganti_fields:
            words_list = [f.split() for f in ganti_fields if f.split()]
            if len(words_list) >= 2:
                last_words = [w[-1] for w in words_list]
                if len(set(last_words)) == 1:
                    return f"edit {last_words[0]}"
                common = [w for w in set(w for sub in words_list for w in sub)
                          if sum(w in sub for sub in words_list) >= 2]
                if common:
                    return f"edit {common[0]}"
            return f"edit {words_list[0][-1]}" if words_list else 'edit data'

        parts = re.split(r'[,;]|lalu\s*|kemudian\s*|dan\s*', text)
        first = parts[0].strip().lower() if parts else text.strip()
        first = re.sub(r'\blalu\b|\bkemudian\b|\bd an\b', '', first).strip()
        for prefix, title in [
            (r'^klik\s+menu\s+', ''),
            (r'^klik\s+tombol\s+', ''),
            (r'^klik\s+', ''),
            (r'^buka\s+', ''),
            (r'^verifikasi\s+', 'verify '),
            (r'^lihat\s+', 'view '),
            (r'^tambah\s+', 'add '),
            (r'^hapus\s+', 'delete '),
        ]:
            match = re.search(prefix, first)
            if match:
                rest = first[match.end():].strip()
                rest = re.sub(r'\s+menjadi\s+.*', '', rest).strip()
                rest = re.sub(r'^(?:halaman|menu|tombol)\s+', '', rest).strip()
                result = (title + rest).strip()
                if len(result) > 40:
                    result = result[:37] + '...'
                return result if result else 'user scenario'
        words = first.split()
        short = ' '.join(words[:5])
        return short[:40].strip().lower() if short else 'user scenario'

    def _filter_elements_by_scenario(self, elements: List[Dict], scenario_text: str) -> List[Dict]:
        """Filter element list to only include those relevant to the scenario text."""
        import re as _re
        lower = scenario_text.lower()
        # Extract multi-word phrases from scenario (after removing action verbs)
        phrases = _re.split(r'[,;]|lalu\s*|kemudian\s*|dan\s*', lower)
        multi_word = []
        single_words = set()
        for p in phrases:
            p = p.strip()
            p = _re.sub(r'^(?:klik|klik\s+(?:tombol|menu)\s+|ganti|ubah|verifikasi|lihat|buka|tambah|hapus)\s*', '', p)
            p = _re.sub(r'\s+(?:menjadi|lalu|kemudian)\s+.*$', '', p)
            p = _re.sub(r'^(?:menu|tombol|halaman)\s+', '', p)
            p = p.strip()
            if p and len(p) > 1:
                words = p.split()
                if len(words) >= 2:
                    multi_word.append(p)
                for w in words:
                    if len(w) >= 4:
                        single_words.add(w)
        word_patterns = [_re.compile(r'\b' + _re.escape(w) + r'\b') for w in single_words]
        result = []
        seen = set()
        for e in elements:
            tag = e.get("tag_name", "")
            role = e.get("role", "")
            text = ((e.get("text_content", "") or "")).strip().lower()
            aname = ((e.get("accessible_name", "") or "")).strip().lower()
            placeholder = (e.get("attributes", {}).get("placeholder", "") or "").strip().lower()
            tooltip = ((e.get("tooltip_text", "") or "")).strip().lower()
            row_ctx_str = ' '.join(str(c) for c in e.get("row_context", []) if c).lower()
            search = f"{text} {aname} {placeholder} {tooltip} {row_ctx_str}"
            sel = e.get("selector", "")
            row_ctx = e.get("row_context", [])
            dedup_key = sel if not row_ctx else sel + '|row:' + '|'.join(str(c) for c in row_ctx)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)
            if role in ("textbox", "combobox", "alert", "status") or tag == "INPUT":
                result.append(e)
            elif any(ph in search for ph in multi_word):
                result.append(e)
            elif any(p.search(search) for p in word_patterns):
                result.append(e)
        return result

    def _build_custom_scenario(self, scenario_text: str, analyzer: SnapshotAnalyzer, url: str, scenario_name: Optional[str] = None) -> Dict[str, Any]:
        # Search through ALL elements for ones relevant to the scenario, not just first 25
        relevant = self._filter_elements_by_scenario(analyzer.elements, scenario_text)
        return {
            "name": scenario_name if scenario_name else self._summarize_scenario_title(scenario_text),
            "description": scenario_text,
            "type": "functional",
            "priority": "high",
            "elements": relevant,
            "url": url,
            "user_scenario": True,
        }

    def generate_from_snapshot(self, snapshot: Dict[str, Any], 
                              url: str = "", 
                              use_mock: bool = True,
                              custom_scenario: Optional[str] = None,
                              scenario_name: Optional[str] = None,
                              enable_agent: Optional[bool] = None,
                              starting_page_url: str = "",
                              enrichment: Optional[Dict] = None) -> GeneratedTestSuite:
        """Generate test cases from a snapshot
        
        Args:
            snapshot: Snapshot data from Phase 2
            url: URL of the page
            use_mock: Use mock responses for testing
            custom_scenario: Optional user-written scenario description to guide generation
            scenario_name: Optional explicit name for the test case
            enable_agent: Use agentic loop for refinement (overrides default, None = use self.enable_agent)
            starting_page_url: URL of the starting page (halaman induk)
            
        Returns:
            GeneratedTestSuite with test cases
        """
        # Use parameter if provided, otherwise use instance setting
        agent_enabled = enable_agent if enable_agent is not None else self.enable_agent
        
        analyzer = SnapshotAnalyzer(snapshot)
        
        if custom_scenario:
            scenarios = [self._build_custom_scenario(custom_scenario, analyzer, url, scenario_name)]
        else:
            scenarios = analyzer.generate_scenarios(url=url)
        
        # Generate suite ID - handle url as string or list
        url_str = str(url) if isinstance(url, str) else str(url[0]) if isinstance(url, list) and len(url) > 0 else "unknown"
        suite_id = f"suite_{hashlib.md5(str(url_str + (custom_scenario or '')).encode()).hexdigest()[:8]}"
        
        # Create test suite
        name = scenario_name if scenario_name else (
            custom_scenario[:40] + "..." if custom_scenario and len(custom_scenario) > 40 
            else (custom_scenario or f"Test Suite for {url.split('/')[-1] or 'index'}")
        )
        suite = GeneratedTestSuite(
            suite_id=suite_id,
            name=name,
            url=url,
            total_elements=len(analyzer.elements)
        )
        # Attach captured_endpoints from snapshot metadata if present
        try:
            captured = snapshot.get('captured_endpoints') or (snapshot.get('metadata', {}) or {}).get('captured_endpoints', [])
            if captured and isinstance(captured, list):
                suite.captured_endpoints = captured
        except Exception:
            suite.captured_endpoints = []
        
        # Generate test cases from scenarios
        for scenario in scenarios:
            test_case = self._generate_test_case(scenario, analyzer, use_mock, enable_agent=agent_enabled, starting_page_url=starting_page_url, enrichment=enrichment)
            if test_case:
                suite.test_cases.append(test_case)
        
        # Attach agent statistics if agent was used
        if agent_enabled and self.agent is not None:
            suite.agent_stats = self.agent.get_statistics()
        else:
            # No agent used - set minimal stats
            suite.agent_stats = {
                'total_cases': 0,
                'cases_refined': 0,
                'avg_initial_quality': 0.0,
                'avg_final_quality': 0.0,
                'quality_improvement': 0.0,
                'per_case_details': []
            }
        
        return suite

    def _ai_generate_test_case(self, scenario: Dict[str, Any],
                               analyzer: SnapshotAnalyzer,
                               starting_page_url: str = "",
                               enrichment: Optional[Dict] = None) -> Optional[TestCase]:
        """Use OpenRouter AI to generate a test case with rich steps.
        
        Builds a detailed prompt with all element data for intelligent test generation.
        Falls back to mock generation on API failure.
        """
        print(f"[AI] _ai_generate_test_case ENTERED api_key={'set' if self.gemma_api_key else 'NONE'} scenario={scenario.get('name','?')}", flush=True)
        if not self.gemma_api_key:
            print(f"[AI] No API key, returning None", flush=True)
            return None

        elements_desc = []
        is_user_scenario = scenario.get("user_scenario", False)

        # For user scenarios, use scenario.elements which was already filtered by _build_custom_scenario
        # For standard scenarios, use all elements so filtering can find relevant ones
        # Already pre-filtered by _build_custom_scenario for user scenarios
        relevant_elements = scenario.get("elements", analyzer.elements)
        if not relevant_elements:
            relevant_elements = analyzer.elements

        # Clean icon chars from element text for AI prompt
        icon_clean = re.compile(r'[\ue000-\uf8ff\u00a0\u200b\ufeff]')
        def _clean(t):
            return icon_clean.sub('', t).strip()

        # Group elements by source URL so AI can distinguish same-selector elements
        # from different pages
        from collections import defaultdict
        elements_by_url = defaultdict(list)
        for e in relevant_elements:
            url = e.get("_snapshot_url", "")
            elements_by_url[url].append(e)

        for page_url, elems in elements_by_url.items():
            if page_url:
                elements_desc.append(f"\n  --- Page: {page_url} ---")
            for e in elems:
                tag = e.get("tag_name", "").capitalize()
                text = _clean((e.get("text_content", "") or ""))[:80]
                tooltip = e.get("tooltip_text", "")
                row_ctx = e.get("row_context", [])
                pw = e.get("pw", {})
                pw_str = list(pw.values())[0] if pw else ""
                # Build context info
                ctx_parts = [f'"{text}"']
                if tooltip:
                    ctx_parts.append(f"({tooltip})")
                desc = " ".join(ctx_parts)
                
                # Build locator info - USE ACTUAL SELECTOR FROM SNAPSHOT
                locator_info = ""
                if pw_str:
                    display_val = TestCaseGenerator._pw_to_display(pw_str)
                    raw_sel = TestCaseGenerator._extract_locator_selector(display_val)
                    if raw_sel:
                        locator_info = f"→ locator: {raw_sel}"
                    else:
                        locator_info = f"→ locator: {display_val}"
                else:
                    # Fallback to selector from snapshot if available
                    snapshot_sel = e.get("selector", "")
                    if snapshot_sel:
                        locator_info = f"→ locator: {snapshot_sel}"
                    else:
                        role = e.get("role", "")
                        aname = _clean((e.get("accessible_name", "") or ""))[:80]
                        if role:
                            if aname:
                                locator_info = f"→ locator: page.get_by_role('{role}', name='{aname}')"
                            else:
                                locator_info = f"→ locator: page.get_by_role('{role}')"
                
                # Build row info
                row_info = ""
                if row_ctx:
                    ctx = ' | '.join(str(c) for c in row_ctx if c)[:120]
                    if ctx:
                        row_info = f" row: {ctx}"
                # Inject enrichment (AI role/effect) if available
                enrichment_tag = ""
                if enrichment:
                    element_roles = enrichment.get("element_roles", {})
                    for snap_id, roles in element_roles.items():
                        if e.get("selector", "") in roles:
                            r = roles[e.get("selector", "")]
                            enrichment_tag = f"[{r.get('role','?')}]"
                            break
                elements_desc.append(f"  {enrichment_tag} {tag} {desc}{row_info} {locator_info}")
        
        # Build flow context section if enrichment has flow data
        flow_section = ""
        if enrichment and enrichment.get("flow"):
            flow = enrichment["flow"]
            flow_lines = []
            flows = flow.get("flows", [])
            if flows:
                flow_lines.append("\nFLOW CONTEXT (navigation relationships between snapshots):")
                for f in flows:
                    flow_lines.append(f"  Flow: {f.get('name', f.get('id', 'unknown'))}")
                    for step in f.get("steps", []):
                        trigger = step.get("trigger", "?")
                        effect = step.get("effect", "?")
                        from_snap = step.get("from_snapshot_id", "?")[:12]
                        to_snap = step.get("to_snapshot_id", "?")[:12]
                        flow_lines.append(f"    {from_snap} → [{trigger}] ({effect}) → {to_snap}")
            page_groups = flow.get("page_groups", {})
            if page_groups:
                flow_lines.append("  Page groups:")
                for pg_url, pg_snaps in page_groups.items():
                    short_ids = [s[:12] for s in pg_snaps]
                    flow_lines.append(f"    {pg_url}: {', '.join(short_ids)}")
            if flow_lines:
                flow_section = "\n".join(flow_lines)
        
        # Build sidebar icon context
        sidebar_desc = []
        try:
            sidebar_items = analyzer.extract_sidebar()
            for si in sidebar_items:
                label = si.get("label", "")
                icon = si.get("icon", "")
                loc = si.get("selector", "").replace("'", '"')
                if label:
                    sidebar_desc.append(f"  \"{label}\" → locator: {loc}")
        except Exception:
            pass
        sidebar_section = ""
        if sidebar_desc:
            sidebar_section = f"""
## SIDEBAR LINKS (only use when user says "klik <name> di sidebar" or "klik icon <name>"):
Available sidebar items:
{chr(10).join(sidebar_desc)}
"""

        user_guide = ""
        if is_user_scenario:
            scenario_text = scenario['description']
            user_guide = f"""
## USER SCENARIO (follow this exactly, step by step)
\"\"\"{scenario_text}\"\"\"

## HOW TO DECODE THE USER'S WORDS
"klik menu view profile" → {{"action": "click", element matching "View Profile"}}
"ganti first name menjadi Aldi" → {{"action": "fill", element matching "First Name", "value": "Aldi"}}
"ganti last name menjadi Mahendra" → {{"action": "fill", element matching "Last Name", "value": "Mahendra"}}
"klik tombol Update" → {{"action": "click", element matching "Update"}}
"verifikasi data tersimpan" → {{"action": "verify", element matching "Successfully Updated" or "tersimpan"}}
"klik icon settings di sidebar" → {{"action": "click", use the SIDEBAR ICONS section below to find the "Settings" locator}}

## MANDATORY RULES
- You MUST create ONE step for EACH action mentioned in the user scenario. No more, no less.
- NEVER create a step for any element whose text does not appear in the user scenario above.
- NEVER invent or fabricate icon classes, selectors, or elements that are NOT listed in the available elements below. 
- If a specific button/element is requested (e.g. "fa-ftp") but does NOT appear in the available elements list, SKIP that step. Do NOT make up a selector.
- For "ganti <field> menjadi <value>": the value is the word AFTER "menjadi" (e.g. "menjadi Aldi" → value="Aldi")
- ORDER of steps MUST match the order of actions in the user scenario.
- DO NOT add clicks on unrelated buttons like "Testing Project Auto Updated" or "Company Aldy" or "Dika".
- Each element shows `→ locator: <value>`. Copy that value EXACTLY. Do NOT modify or derive your own selector.
- Do NOT replace a provided locator with `page.get_by_role(...)` or any other selector. The `→ locator:` from the snapshot is the ONLY correct locator.
- If `→ locator:` starts with `page.`, use it AS-IS (already a complete Playwright expression, e.g. `page.get_by_role('link', name='...')`)
- If `→ locator:` starts with `locator(`, use it AS-IS (already a special Playwright expression, e.g. `locator("a:nth-child(2)").first`)
- Otherwise, wrap the value in `page.locator('...')` (e.g. `→ locator: button.btn-action:has(i.fa-copy)` → `page.locator('button.btn-action:has(i.fa-copy)')`)
- When multiple buttons have the same text, use the `row:` info to pick the right one (e.g. `row: Project Aldi` for "milik Aldi").
- For row context: `page.locator('tr').filter(has_text='Aldi').locator('{{locator_value}}')`
  Example: → locator: button.btn-action:has(i.fa-copy) → page.locator('tr').filter(has_text='Aldi').locator('button.btn-action:has(i.fa-copy)')
- For sidebar navigation: match the label in SIDEBAR ICONS section and copy its locator value exactly (if it starts with `locator(` or `page.`, use AS-IS; otherwise wrap in `page.locator('...')`)
- CRITICAL SYNTAX RULES (Python Playwright syntax ONLY):
  - Use `has_text='Value'` (Python snake_case) — NOT `{{ hasText: 'Value' }}`
  - Use single quotes for `.locator('...')` and `filter(has_text='...')`
  - NEVER generate JavaScript-style `filter({{ hasText: ... }})`"""

        print(f"[AI] Building prompt with {len(elements_desc)} elements...", flush=True)
        starting_section = ""
        # Only inject starting_page_url if it's DIFFERENT from the current page
        # This prevents confusing the AI when generating tests for other pages
        current_page_url = scenario.get("url", "").strip()
        if starting_page_url and starting_page_url != current_page_url:
            starting_section = f"""
STARTING PAGE URL: {starting_page_url}
CRITICAL: The test begins from this URL, NOT from the target page.
The first step MUST navigate from the starting page to the target page. Do NOT assume the user is already on the target page.

RULES:
- STARTING PAGE: The test MUST begin from the STARTING PAGE URL above. Include navigation steps to reach the target page.
- Do NOT use the STARTING PAGE URL as the target page itself — navigate FROM it TO the target.
"""
        prompt = f"""You are a QA test engineer generating Playwright test steps.

User scenario:
\"\"\"{scenario['description']}\"\"\"

RULES:
- CRITICAL: "Hasil yang diharapkan" / "Expected result" / "alert" describes what to VERIFY only (use action "verify") — do NOT generate any click/fill action steps for it.
- An "alert" or "popup" message in expected result must use action "verify", NOT "click".
- NEVER repeat any action. Generate each click/fill action ONLY ONCE — do NOT duplicate.
- For verification, use action "verify" with an "expected" value.
- Copy locators from Available elements below exactly as shown.

{starting_section}{user_guide}
Available elements grouped by page (use elements from the target scenario's page; only use other pages for navigation context):
{chr(10).join(elements_desc)}
{sidebar_section}
{flow_section}

Return ONLY valid JSON. No markdown, no code fences:
{{"name": "...", "description": "...", "steps": [
  {{"action": "fill|click|verify", "target": "getByRole or getByPlaceholder or page.locator(...)", "value": "fill value or empty", "expected": "for verify actions", "description": "step description"}}
]}}"""
        import urllib.request
        import ssl
        print(f"[AI] Setting up SSL context...", flush=True)
        try:
            import certifi
            ssl_context = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            ssl_context = ssl.create_default_context()
        print(f"[AI] SSL context OK, building request...", flush=True)
        payload = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are a QA engineer generating Playwright test cases. Return ONLY valid JSON."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.7,
        }).encode()
        req = urllib.request.Request(
            self.api_endpoint,
            data=payload,
            headers={
                "Authorization": f"Bearer {self.gemma_api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://convue-test-engine.local",
            }
        )
        import sys
        import time
        max_retries = 5
        for attempt in range(max_retries):
            delay = (attempt + 1) * 5
            print(f"[AI] Calling OpenRouter model={self.model} api_key={'set' if self.gemma_api_key else 'NONE'} attempt={attempt+1}/{max_retries} (wait={delay}s)", flush=True)
            time.sleep(delay)
            try:
                resp = urllib.request.urlopen(req, timeout=60, context=ssl_context)
                body = json.loads(resp.read().decode())
                raw = body["choices"][0]["message"]["content"]
                raw = raw.strip()
                if raw.startswith("```"):
                    raw = raw.split("```")[1]
                    if raw.startswith("json"):
                        raw = raw[4:]
                raw = raw.strip()
                start = raw.find('{')
                end = raw.rfind('}')
                if start != -1 and end > start:
                    raw = raw[start:end+1]
                raw = re.sub(r',\s*([\]}])', r'\1', raw)
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError as je:
                    repaired_raw = self._repair_ai_json(raw)
                    if repaired_raw != raw:
                        print(f"[AI] Repairing malformed JSON response: {je}", flush=True)
                        data = json.loads(repaired_raw)
                    else:
                        raise
                tc = TestCase(
                    name=data.get("name", scenario["name"]),
                    description=data.get("description", scenario["description"]),
                    tags=[scenario.get("type", "functional"), scenario.get("priority", "medium")],
                    test_type=scenario.get("type", "functional"),
                    priority=scenario.get("priority", "medium"),
                    url=scenario.get("url", "")
                )
                for s in data.get("steps", []):
                    target = s.get("target", "")
                    target = self._fix_ai_target(target)
                    # Post-process: replace AI-generated locator selector with correct one from element data
                    desc = s.get("description", "")
                    target = self._fix_target_locator(target, relevant_elements, desc)
                    tc.steps.append(TestStep(
                        action=s.get("action", "verify"),
                        target=target,
                        value=s.get("value"),
                        expected=s.get("expected"),
                        description=s.get("description", "")
                    ))
                # Dedup: remove sequential duplicate steps with same action+description
                seen = set()
                unique = []
                for step in tc.steps:
                    key = (step.action, step.description)
                    if key not in seen:
                        seen.add(key)
                        unique.append(step)
                tc.steps = unique
                if tc.steps:
                    print(f"[AI] Success: generated {len(tc.steps)} steps", flush=True)
                    return tc
                else:
                    print(f"[AI] API returned valid JSON but steps array is empty, retrying...", flush=True)
            except Exception as e:
                print(f"[AI] Error: {e}", flush=True)
            if attempt < max_retries - 1:
                print(f"[AI] Retrying attempt {attempt+2}/{max_retries}...", flush=True)
            else:
                print(f"[AI] All {max_retries} attempts failed", flush=True)
        return None

    def _ai_generate_recommendations(self, elements: List[Dict], url: str = "",
                                     page_structure: Optional[Dict] = None,
                                     starting_page_url: Optional[str] = None,
                                     enrichment: Optional[Dict] = None) -> Optional[List[Dict]]:
        """Use AI to generate smart scenario recommendations from snapshot elements.
        
        Args:
            elements: Merged list of element dicts from all snapshots
            url: Page URL
            page_structure: Page structure analysis dict
            starting_page_url: Optional starting/home page URL (halaman induk)
            enrichment: Optional enrichment data with AI roles and flow graph
            
        Returns:
            List of scenario recommendation dicts or None on failure
        """
        if not self.gemma_api_key or not elements:
            return None

        # Build enrichment lookup: selector → role/effect/group
        enrichment_lookup = {}
        if enrichment and enrichment.get("element_roles"):
            for snap_id, roles in enrichment["element_roles"].items():
                for sel, info in roles.items():
                    enrichment_lookup[sel] = info

        # Build element summary grouped by page URL so AI can distinguish elements from different pages/modals
        from collections import defaultdict
        elements_by_url = defaultdict(list)
        for e in elements:
            url = e.get("_snapshot_url", "") or "unknown"
            elements_by_url[url].append(e)

        summary_parts = []
        for page_url, elems in elements_by_url.items():
            summary_parts.append(f"\n--- Page: {page_url} ---")
            for e in elems:
                tag = (e.get("tag_name") or "").upper()
                text = (e.get("text_content") or "").strip()[:60]
                selector = e.get("selector", "")[:80]
                pw = e.get("pw", {})
                pw_str = list(pw.values())[0] if pw else ""
                locator_part = f" → {pw_str}" if pw_str else f" → {selector}"
                # Inject enrichment role tag (helps AI understand element function)
                enrich_tag = ""
                enrich_info = enrichment_lookup.get(e.get("selector", ""), {})
                if enrich_info:
                    enrich_tag = f"[{enrich_info.get('role','')}]"
                summary_parts.append(f"  {enrich_tag}[{tag}] \"{text}\"{locator_part}")
        if page_structure:
            struct = ", ".join(f"{k}={v}" for k, v in page_structure.items() if isinstance(v, int))
            summary_parts.append(f"\n## Page Structure: {struct}")

        element_summary = "\n".join(summary_parts)
        url_display = url or "unknown"

        # Build flow context section if enrichment has flow data
        flow_section = ""
        if enrichment and enrichment.get("flow"):
            flow = enrichment["flow"]
            flow_lines = []
            flows = flow.get("flows", [])
            if flows:
                flow_lines.append("\n## FLOW CONTEXT (navigation relationships between snapshots):")
                for f in flows:
                    flow_lines.append(f"  Flow: {f.get('name', f.get('id', 'unknown'))}")
                    for step in f.get("steps", []):
                        trigger = step.get("trigger", "?")
                        effect = step.get("effect", "?")
                        flow_lines.append(f"    [{trigger}] → ({effect})")
            page_groups = flow.get("page_groups", {})
            if page_groups:
                flow_lines.append("  Page groups:")
                for pg_url, pg_snaps in page_groups.items():
                    flow_lines.append(f"    {pg_url}")
            if flow_lines:
                flow_section = "\n".join(flow_lines)
        
        # Build starting page context if provided (only if different from target page)
        starting_page_context = ""
        if starting_page_url and starting_page_url != url_display:
            starting_page_context = f"""
STARTING PAGE (Halaman Induk):
The test journey begins FROM: {starting_page_url}
Navigate from this starting page TO: {url_display}
Precondition: "User berada di halaman induk ({starting_page_url})".
Include navigation steps from starting page to target page in the description."""

        num_elements = len(elements)
        suggested_count = max(40, min(num_elements // 2, 100))
        prompt = f"""You are a QA engineer analyzing a web page snapshot. Based on the elements below, suggest {suggested_count} relevant test scenarios that would provide good test coverage.

Page URL: {url_display}{starting_page_context}

Available page elements:
{element_summary}
{flow_section}

For each scenario, consider:
1. What user flows are possible? (e.g. form submit, navigation, search, CRUD operations)
2. What edge cases should be tested? (e.g. empty fields, validation errors, missing data)
3. What UI elements can be verified? (e.g. headings, button states, dynamic content)
4. What multi-page workflows exist? (e.g. login → dashboard → create resource)

Return ONLY valid JSON array (no markdown, no code fences):
[{{"name": "short scenario name", "description": "deskripsi skenario dalam Bahasa Indonesia yang sangat detail, berurutan step-by-step, dan mencakup expected result", "type": "functional|negative|ui|smoke", "priority": "high|medium|low"}}]

Guidelines:
- Name should be short and descriptive (max 40 chars)
- Description MUST be in Indonesian, highly detailed, and step-by-step (minimum 4 sentences)
- Description MUST include sequence with explicit flow: kondisi awal/precondition -> langkah aksi user -> validasi -> expected result akhir
- Description MUST be actionable for test writer: mention important fields/buttons/menu by EXACT name as shown in the Available page elements. Do NOT rename or generalize button names. If an element says "Confirm", write "Klik tombol 'Confirm'", NOT "Klik tombol 'Create'".
- Description MUST include positive/negative expectation clearly (what should happen and what should NOT happen when relevant)
- Prefer structured wording like: "Langkah 1...", "Langkah 2...", "Langkah 3...", "Hasil yang diharapkan..."
- Priority: high for core user flows, medium for secondary, low for edge cases
- Target priority mix: 45% high, 45% medium, 10% low
- Type: functional for workflows, negative for error paths, ui for UI verification, smoke for basic checks
- Cover different aspects: don't suggest 5 form scenarios if the page has diverse elements
- If there are table rows with data (e.g. user names, projects), suggest CRUD scenarios like "Edit Project" or "Delete User"
- If starting page is provided, suggest scenarios that flow from starting page → current page (end-to-end)
- Let the page elements guide the count — more elements means more scenarios needed.
- Do NOT abbreviate or truncate any entries. Return the COMPLETE JSON array.
- Make descriptions detailed and informative — they will be used as test case descriptions.
- WAJIB: Prioritaskan high > medium > low. Generate high priority core flows (CRUD: Create, View, Edit, Delete) FIRST, then medium secondary flows, then low edge cases last.
- WAJIB: Always include all core CRUD scenarios (Create, View, Edit, Delete) as high priority if the page supports them — even if they seem obvious.
- WAJIB: Mention ALL visible input fields in the form (tagged [INPUT]). Do NOT skip any field — each field must be described in the steps."""

        import urllib.request
        import ssl
        try:
            import certifi
            ssl_context = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            ssl_context = ssl.create_default_context()
        payload = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "user", "content": f"You are a QA engineer analyzing page elements to suggest test scenarios. Return ONLY valid JSON.\n\n{prompt}"}
            ],
            "temperature": 0.8,
        }).encode()
        req = urllib.request.Request(
            self.api_endpoint,
            data=payload,
            headers={
                "Authorization": f"Bearer {self.gemma_api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://convue-test-engine.local",
            }
        )
        import time
        max_retries = 10
        for attempt in range(max_retries):
            print(f"[AI-Rec] Calling OpenRouter model={self.model} attempt={attempt+1}/{max_retries}", flush=True)
            try:
                resp = urllib.request.urlopen(req, timeout=60, context=ssl_context)
                body = json.loads(resp.read().decode())
                raw = body["choices"][0]["message"]["content"]
                raw = raw.strip()
                if raw.startswith("```"):
                    raw = raw.split("```")[1]
                    if raw.startswith("json"):
                        raw = raw[4:]
                raw = raw.strip()
                # Try to extract JSON array if there's extra text
                start = raw.find('[')
                end = raw.rfind(']')
                if start != -1 and end > start:
                    raw = raw[start:end+1]
                # Remove trailing commas before ] or }
                import re
                raw = re.sub(r',\s*([\]}])', r'\1', raw)
                try:
                    scenarios = json.loads(raw)
                except json.JSONDecodeError as je:
                    repaired_raw = self._repair_ai_json(raw)
                    if repaired_raw != raw:
                        print(f"[AI-Rec] Repairing malformed JSON response: {je}", flush=True)
                        scenarios = json.loads(repaired_raw)
                    else:
                        print(f"[AI-Rec] JSON parse error: {je}", flush=True)
                        print(f"[AI-Rec] Raw (first 300): {raw[:300]}", flush=True)
                        raise  # re-raise to trigger retry
                if isinstance(scenarios, list) and len(scenarios) > 0:
                    # Sort by priority: high first, then medium, then low
                    priority_order = {"high": 0, "medium": 1, "low": 2}
                    scenarios.sort(key=lambda s: priority_order.get(s.get("priority", "low"), 99))
                    print(f"[AI-Rec] Generated {len(scenarios)} recommendations (sorted by priority)", flush=True)
                    return scenarios
                print(f"[AI-Rec] Empty response", flush=True)
                return None
            except urllib.error.HTTPError as e:
                err_body = e.read().decode()[:500]
                print(f"[AI-Rec] HTTP Error {e.code}: {e.reason} | {err_body}", flush=True)
                if e.code in (500, 502, 503, 504, 429) and attempt < max_retries - 1:
                    time.sleep((attempt + 1) * 5)
                    continue
                return None
            except Exception as e:
                print(f"[AI-Rec] Error: {e}", flush=True)
                if attempt < max_retries - 1:
                    time.sleep((attempt + 1) * 5)
                    continue
                return None
        return None

    @staticmethod
    def _rebalance_recommendation_priorities(scenarios: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Normalize recommendation priorities to a 45/45/10 mix.

        The AI can still choose the content of each scenario, but the final
        ordering and priority labels are reshaped so the returned set stays
        close to the requested distribution.
        """
        if not scenarios:
            return scenarios

        priority_mix = [("high", 0.45), ("medium", 0.45), ("low", 0.10)]
        priority_rank = {"high": 0, "medium": 1, "low": 2}
        total = len(scenarios)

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

        result: List[Dict[str, Any]] = []
        cursor = 0
        for priority in ("high", "medium", "low"):
            for _ in range(counts.get(priority, 0)):
                if cursor >= len(ordered):
                    break
                scenario = dict(ordered[cursor][1])
                scenario["priority"] = priority
                result.append(scenario)
                cursor += 1

        while cursor < len(ordered):
            scenario = dict(ordered[cursor][1])
            if not scenario.get("priority"):
                scenario["priority"] = "medium"
            result.append(scenario)
            cursor += 1

        return result

    def _generate_test_case(self, scenario: Dict[str, Any], 
                           analyzer: SnapshotAnalyzer,
                           use_mock: bool = True,
                           enable_agent: bool = True,
                           starting_page_url: str = "",
                           enrichment: Optional[Dict] = None) -> Optional[TestCase]:
        """Generate a single test case from a scenario
        
        Args:
            scenario: Scenario data
            analyzer: Snapshot analyzer
            use_mock: Use mock responses
            enable_agent: Use agentic loop for user scenarios (optional refinement)
            starting_page_url: URL of the starting page (halaman induk)
            
        Returns:
            Generated TestCase or None
        """
        test_case = TestCase(
            name=scenario["name"],
            description=scenario["description"],
            tags=[scenario["type"], scenario["priority"]],
            test_type=scenario["type"],
            priority=scenario["priority"],
            url=scenario.get("url", "")
        )
        
        # For user-written scenarios, use agent if enabled, otherwise use original method
        if scenario.get("user_scenario"):
            if not use_mock and self.gemma_api_key:
                # Try agent-based generation if enabled
                if enable_agent:
                    ai_test_case = self._generate_with_agent(scenario, analyzer, starting_page_url=starting_page_url)
                else:
                    # Original single-call approach (Opsi A)
                    try:
                        ai_test_case = self._ai_generate_test_case(scenario, analyzer, starting_page_url=starting_page_url, enrichment=enrichment)
                    except Exception as e:
                        import traceback
                        print(f"[AI] CRASH in _ai_generate_test_case: {e}", flush=True)
                        traceback.print_exc()
                        ai_test_case = None
                
                if ai_test_case and ai_test_case.steps:
                    test_case.steps = ai_test_case.steps
            
            if not test_case.steps:
                test_case.steps = self._generate_user_scenario_steps(scenario, analyzer)
        elif scenario["name"] == "Form Submission":
            test_case.steps = self._generate_form_submission_steps(analyzer)
        elif scenario["name"] == "Form Validation":
            test_case.steps = self._generate_form_validation_steps(analyzer)
        elif scenario["name"] == "Input Field Interaction":
            test_case.steps = self._generate_input_interaction_steps(analyzer)
        elif scenario["name"] == "Navigation":
            test_case.steps = self._generate_navigation_steps(analyzer)
        elif scenario["name"] == "Link Interaction Chain":
            test_case.steps = self._generate_link_chain_steps(analyzer)
        elif scenario["name"] == "Element Visibility":
            test_case.steps = self._generate_visibility_steps(analyzer)
        elif scenario["name"] == "Button & Link Interaction":
            test_case.steps = self._generate_button_interaction_steps(analyzer)
        elif scenario["name"] == "Page Structure Verification":
            test_case.steps = self._generate_page_structure_steps(analyzer)
        elif scenario["name"] == "Dropdown Selection":
            test_case.steps = self._generate_dropdown_steps(analyzer)
        elif scenario["name"] == "Sidebar Navigation":
            test_case.steps = self._generate_sidebar_navigation_steps(analyzer, scenario)
        else:
            test_case.steps = self._generate_visibility_steps(analyzer)
        
        return test_case
    
    def _generate_with_agent(self, scenario: Dict[str, Any], 
                            analyzer: SnapshotAnalyzer,
                            starting_page_url: str = "") -> Optional[TestCase]:
        """Generate test case using agentic loop with refinement
        
        Args:
            scenario: Scenario data
            analyzer: Snapshot analyzer
            starting_page_url: URL of the starting page (halaman induk)
            
        Returns:
            TestCase with automatic refinement or None
        """
        # Lazy initialize agent
        if self.agent is None:
            self.agent = TestCaseAgent(self.gemma_api_key, self.model)
        
        # Use agent's refinement loop
        return self.agent.generate_with_refinement(scenario, analyzer, starting_page_url=starting_page_url)

    def _generate_form_submission_steps(self, analyzer: SnapshotAnalyzer) -> List[TestStep]:
        """Generate steps for form submission test
        
        Args:
            analyzer: Snapshot analyzer
            
        Returns:
            List of test steps
        """
        steps = []
        inputs = analyzer.extract_inputs()
        buttons = analyzer.extract_buttons()
        
        # Step 1: Verify form is visible
        if analyzer.page_structure.get("forms", 0) > 0:
            steps.append(TestStep(
                action="verify",
                target="form",
                expected="visible",
                description="Verify form is visible on page"
            ))
        
        # Step 2: Fill in input fields
        for inp in inputs:
            steps.append(TestStep(
                action="fill",
                target=inp["selector"],
                value=f"test_{inp['type']}",
                description=f"Fill {inp['type']} field: {inp.get('label', 'input')}"
            ))
        
        # Step 3: Click submit button
        if buttons:
            submit_btn = next((b for b in buttons if "submit" in b.get("text", "").lower()), buttons[0])
            steps.append(TestStep(
                action="click",
                target=submit_btn["selector"],
                expected="form_submitted",
                description=f"Click {submit_btn.get('text', 'submit')} button"
            ))
        
        return steps

    def _generate_navigation_steps(self, analyzer: SnapshotAnalyzer) -> List[TestStep]:
        """Generate steps for navigation test
        
        Args:
            analyzer: Snapshot analyzer
            
        Returns:
            List of test steps
        """
        steps = []
        links = analyzer.extract_links()
        
        if links:
            link = links[0]
            steps.append(TestStep(
                action="click",
                target=link.get("selector", link.get("text", "link")),
                expected="page_loaded",
                description=f"Click link: {link.get('text', 'link')}"
            ))
            
            if link.get("href"):
                steps.append(TestStep(
                    action="verify",
                    target="url",
                    expected=link["href"],
                    description="Verify navigation to expected URL"
                ))
        
        return steps

    def _generate_visibility_steps(self, analyzer: SnapshotAnalyzer) -> List[TestStep]:
        """Generate steps for element visibility test"""
        steps = []
        for elem in analyzer.elements[:5]:
            loc = analyzer._pw_locator_str(elem)
            steps.append(TestStep(
                action="verify",
                target=loc or elem.get("selector", "element"),
                expected="visible",
                description=f"Verify {elem.get('tag_name', 'element')} is visible"
            ))
        return steps

    def _generate_form_validation_steps(self, analyzer: SnapshotAnalyzer) -> List[TestStep]:
        """Generate steps for form validation — negative/edge testing"""
        steps = []
        inputs = analyzer.extract_inputs()
        buttons = analyzer.extract_buttons()

        # Click submit with empty fields
        if buttons:
            submit_btn = next((b for b in buttons if "submit" in b.get("text", "").lower()), buttons[0])
            steps.append(TestStep(action="click", target=submit_btn["selector"],
                                  description=f"Click {submit_btn.get('text', 'submit')} with empty fields",
                                  expected="validation_shown"))

        # Fill with invalid data and submit again
        for inp in inputs:
            if inp["type"] == "email":
                steps.append(TestStep(action="fill", target=inp["selector"], value="not-an-email",
                                      description=f"Fill {inp.get('label', 'email')} with invalid email"))
            elif inp["type"] == "password":
                steps.append(TestStep(action="fill", target=inp["selector"], value="ab",
                                      description=f"Fill {inp.get('label', 'password')} with too-short value"))
            else:
                steps.append(TestStep(action="fill", target=inp["selector"], value="!@#$%^&*()",
                                      description=f"Fill {inp.get('label', 'input')} with special chars"))

        if buttons:
            submit_btn = next((b for b in buttons if "submit" in b.get("text", "").lower()), buttons[0])
            steps.append(TestStep(action="click", target=submit_btn["selector"],
                                  description="Submit with invalid data"))
        return steps

    def _generate_input_interaction_steps(self, analyzer: SnapshotAnalyzer) -> List[TestStep]:
        """Generate steps for input field interaction — fill, clear, verify placeholder"""
        steps = []
        inputs = analyzer.extract_inputs()[:3]
        for inp in inputs:
            loc = inp["selector"]
            label = inp.get("label") or inp.get("placeholder") or "input"
            steps.append(TestStep(action="fill", target=loc, value="test_value",
                                  description=f"Fill {label} with test value"))
            steps.append(TestStep(action="fill", target=loc, value="",
                                  description=f"Clear {label} field"))
        return steps

    def _generate_link_chain_steps(self, analyzer: SnapshotAnalyzer) -> List[TestStep]:
        """Generate steps for clicking multiple links in sequence"""
        steps = []
        links = analyzer.extract_links()[:3]
        for i, link in enumerate(links):
            steps.append(TestStep(action="click", target=link["selector"],
                                  description=f"Click link: {link.get('text', 'link')}",
                                  expected="page_loaded" if i < len(links) - 1 else "navigation_complete"))
            steps.append(TestStep(action="verify", target="page", expected="loaded",
                                  description="Wait for page to load"))
        return steps

    def _generate_button_interaction_steps(self, analyzer: SnapshotAnalyzer) -> List[TestStep]:
        """Generate steps for clicking various buttons and links"""
        steps = []
        buttons = analyzer.extract_buttons()
        links = analyzer.extract_links()
        all_clickable = buttons + [{
            "selector": l.get("selector", ""),
            "text": l.get("text", "link")
        } for l in links]
        for item in all_clickable[:4]:
            text = item.get("text", "element")
            steps.append(TestStep(action="click", target=item["selector"],
                                  description=f"Click {text}",
                                  expected="clicked"))
        return steps

    def _generate_page_structure_steps(self, analyzer: SnapshotAnalyzer) -> List[TestStep]:
        """Generate steps for verifying page headings and structure"""
        steps = []
        headings = [e for e in analyzer.elements if e.get("tag_name") in ("H1", "H2", "H3", "H4")]
        for h in headings[:5]:
            loc = analyzer._pw_locator_str(h)
            text = h.get("text_content", "").strip()[:40]
            steps.append(TestStep(action="verify", target=loc or h.get("selector", ""),
                                  expected="visible",
                                  description=f"Verify heading '{text}' is visible"))
        return steps

    def _generate_user_scenario_steps(self, scenario: Dict[str, Any], analyzer: SnapshotAnalyzer) -> List[TestStep]:
        """Generate steps from a user-written scenario by matching element labels to scenario text.
        
        Parses the scenario description to find which elements are mentioned,
        extracts values from patterns like 'menjadi X' / 'to X' / 'with X',
        and only generates steps for relevant elements.
        """
        import re as _re

        steps = []
        scenario_text_raw = scenario.get("description") or ""
        scenario_text = scenario_text_raw.lower()
        elements = scenario.get("elements", analyzer.elements[:15])

        # Extract fill values from "menjadi <value>" patterns to avoid confusing
        # them with button/link labels (e.g., "Aldi" as fill value vs "Aldi" as button)
        fill_values = set()
        for part in _re.split(r'[,;]', scenario_text):
            # Match both "ganti first name menjadi Aldi" AND "last name menjadi Mahendra" (implied ganti)
            m = _re.search(r'(?:ganti|ubah)\s+(.+?)\s+menjadi\s+(.+?)$', part.strip())
            if m:
                fill_value = m.group(2).strip().lower()
                if fill_value:
                    fill_values.add(fill_value)
            else:
                # Also match standalone "<field> menjadi <value>" (implied ganti from earlier in sentence)
                m2 = _re.search(r'(.+?)\s+menjadi\s+(.+?)$', part.strip())
                if m2:
                    fill_value = m2.group(2).strip().lower()
                    if fill_value:
                        fill_values.add(fill_value)

        for elem in elements:
            tag = (elem.get("tag_name") or "").upper()
            role = (elem.get("role") or "").lower()
            input_type = (elem.get("attributes") or {}).get("type", "").lower()
            text = (elem.get("text_content") or "").strip()
            placeholder = (elem.get("attributes") or {}).get("placeholder", "")
            aname = (elem.get("accessible_name") or "").strip()
            pw = elem.get("pw", {})
            target = list(pw.values())[0] if pw else (elem.get("selector") or "")

            if not target:
                continue

            # Collect all possible labels for this element
            labels = [l for l in [aname, placeholder, text] if l]
            if not labels:
                continue

            label_lower = labels[0].lower().strip()

            # Skip elements whose label matches a fill value (e.g., "Aldi" as fill vs button)
            if label_lower in fill_values:
                continue

            # Check if this element is mentioned in the scenario text
            # by matching its label against words in the scenario
            label_words = label_lower.split()
            is_mentioned = any(word in scenario_text for word in label_words if len(word) > 2)

            # Also check for specific keywords (word-boundary match)
            if not is_mentioned:
                for known in ["first name", "last name", "email", "password",
                              "phone", "save", "submit", "cancel", "update",
                              "delete", "search", "login", "register"]:
                    if known in label_lower and known in scenario_text:
                        # For single-word knowns, verify word boundary to avoid "update" matching "updated"
                        if ' ' in known or _re.search(r'\b' + _re.escape(known) + r'\b', label_lower):
                            is_mentioned = True
                            break

            # If label didn't match, try matching by tooltip (for buttons with icons but useful tooltip)
            if not is_mentioned:
                tooltip = (elem.get("tooltip_text") or "").strip().lower()
                if tooltip:
                    # Check if any word from tooltip appears in scenario
                    tooltip_words = tooltip.split()
                    is_mentioned = any(word in scenario_text for word in tooltip_words if len(word) > 2)

            if not is_mentioned:
                continue

            # Row context disambiguation: if multiple elements share the same label,
            # check that this element's row_context matches the scenario text
            row_ctx = elem.get("row_context", [])
            if row_ctx:
                ctx_text = ' '.join(str(c).lower() for c in row_ctx if c)
                # Check if any meaningful word from row_context appears in scenario
                ctx_words = set(ctx_text.split())
                # Remove very common words that appear in every row
                common = {"project", "member", "members", "test", "testing", "auto", "updated", "s", "no", "-", "4", "3", "2"}
                ctx_words = {w.strip("().,") for w in ctx_words} - common
                ctx_words = {w for w in ctx_words if len(w) > 2 and not w.isdigit()}
                if ctx_words:
                    scenario_words = set(scenario_text.split())
                    if not ctx_words.intersection(scenario_words):
                        # This row doesn't match what the user described, skip it
                        continue

            # Extract value from scenario text if this is a fill action
            # Pattern: "label menjadi value" or "label to value" or "label with value"
            def _extract_value(scenario_text, label_words, label_lower):
                # First try matching the full label phrase (e.g. "first name menjadi X")
                # before falling back to individual words
                for sep in ["menjadi", "to", "with", "dengan", "=", ":"]:
                    pattern = _re.search(
                        _re.escape(label_lower) + r'\s+' + _re.escape(sep) + r'\s+(.+?)(?:[,.]|\s+(?:dan|lalu|kemudian|and|then)\s|$)',
                        scenario_text, _re.IGNORECASE
                    )
                    if pattern:
                        val = pattern.group(1).strip().strip(".,;:")
                        if val and len(val) < 100:
                            return val
                # Fallback: match individual words, pick the last occurrence to
                # avoid "name" matching "first name menjadi Aldi" when looking for "last name"
                for sep in ["menjadi", "to", "with", "dengan", "=", ":"]:
                    for word in label_words:
                        if len(word) <= 2:
                            continue
                        matches = list(_re.finditer(
                            _re.escape(word) + r'\s+' + _re.escape(sep) + r'\s+(.+?)(?:[,.]|\s+(?:dan|lalu|kemudian|and|then)\s|$)',
                            scenario_text, _re.IGNORECASE
                        ))
                        if matches:
                            val = matches[-1].group(1).strip().strip(".,;:")
                            if val and len(val) < 100:
                                return val
                return None

            is_fill = (role in ("textbox", "searchbox", "spinbutton")
                       or tag in ("INPUT", "TEXTAREA")
                       or input_type in ("text", "email", "password", "number", "tel", "url", "search"))
            is_button = (role == "button" or tag == "BUTTON"
                         or (tag == "INPUT" and input_type in ("submit", "button", "reset")))
            is_link = (tag == "A" or role == "link")
            is_select = (role == "combobox" or tag == "SELECT")
            is_check = (role in ("checkbox", "switch"))
            is_radio = (role == "radio")

            if is_fill:
                value = _extract_value(scenario_text, label_words, label_lower)
                if not value:
                    value = f"test_{placeholder}" if placeholder else "test_value"
                steps.append(TestStep(
                    action="fill", target=target, value=value,
                    description=f"Fill {labels[0]}",
                ))

            elif is_button:
                # Build a row-aware locator if row_context is available
                if row_ctx:
                    row_key = next((str(c) for c in row_ctx if len(c) > 3 and not c.isdigit()), "")
                    if row_key:
                        elem_sel = elem.get("selector", "")
                        target = self._build_row_aware_target(row_key, target, elem_sel)
                steps.append(TestStep(
                    action="click", target=target, value=None,
                    description=f"Click {labels[0]}",
                ))
                steps.append(TestStep(
                    action="wait", target="page", value=None,
                    description="Wait for action to complete",
                ))

            elif is_link:
                if row_ctx:
                    row_key = next((str(c) for c in row_ctx if len(c) > 3 and not c.isdigit()), "")
                    if row_key:
                        elem_sel = elem.get("selector", "")
                        target = self._build_row_aware_target(row_key, target, elem_sel)
                steps.append(TestStep(
                    action="click", target=target, value=None,
                    description=f"Click {labels[0]}",
                ))

            elif is_select:
                value = _extract_value(scenario_text, label_words, label_lower) or ""
                steps.append(TestStep(
                    action="click", target=target, value=None,
                    description=f"Open {labels[0]}",
                ))
                steps.append(TestStep(
                    action="select", target=target, value=value,
                    description=f"Select from {labels[0]}",
                ))

            elif is_check or is_radio:
                steps.append(TestStep(
                    action="check" if is_check else "click",
                    target=target, value=None,
                    description=f"{'Check' if is_check else 'Select'} {labels[0]}",
                ))

            else:
                steps.append(TestStep(
                    action="verify", target=target, expected="visible",
                    description=f"Verify {labels[0]} is visible",
                ))

        # Sort steps by the position of their matched label in the scenario text,
        # keeping click+wait pairs together so wait stays right after its click.
        def _step_sort_key(s: TestStep) -> int:
            desc = (s.description or "").lower()
            for word in desc.split():
                idx = scenario_text.find(word)
                if idx >= 0:
                    return idx
            return 9999

        grouped = []
        i = 0
        while i < len(steps):
            if i + 1 < len(steps) and steps[i].action == "click" and steps[i+1].action == "wait":
                grouped.append((_step_sort_key(steps[i]), [steps[i], steps[i+1]]))
                i += 2
            else:
                grouped.append((_step_sort_key(steps[i]), [steps[i]]))
                i += 1
        grouped.sort(key=lambda x: x[0])
        steps = [s for _, group in grouped for s in group]

        # If scenario mentions verification, add a verify step at the end
        if any(w in scenario_text for w in ["verif", "cek", "pastikan", "check", "verify", "lihat"]):
            steps.append(TestStep(
                action="verify", target="page", value="loaded",
                description="Verify expected result",
            ))

        return steps if steps else self._generate_visibility_steps(analyzer)

    def _generate_dropdown_steps(self, analyzer: SnapshotAnalyzer) -> List[TestStep]:
        """Generate steps for dropdown/select interaction"""
        steps = []
        selects = [e for e in analyzer.elements if e.get("tag_name") == "SELECT"]
        for sel in selects[:3]:
            loc = analyzer._pw_locator_str(sel)
            placeholder = sel.get("attributes", {}).get("placeholder", "option")
            steps.append(TestStep(action="click", target=loc or sel.get("selector", ""),
                                  description=f"Open dropdown: {placeholder}"))
            steps.append(TestStep(action="verify", target="page", expected="visible",
                                  description=f"Verify dropdown options visible"))
        return steps

    def _generate_sidebar_navigation_steps(self, analyzer: SnapshotAnalyzer,
                                           scenario: Dict[str, Any]) -> List[TestStep]:
        """Generate steps for sidebar navigation — click each sidebar menu item
        and verify the page loads.
        """
        steps = []
        sidebar_items = scenario.get("sidebar_items") or analyzer.extract_sidebar()
        for item in sidebar_items:
            steps.append(TestStep(
                action="click", target=item["selector"], value=None,
                description=f"Navigate to {item['label']}",
            ))
        return steps

    def _generate_sidebar_navigation_to_current_page(self, analyzer: SnapshotAnalyzer,
                                                      test_case: TestCase,
                                                      scenario: Dict[str, Any]) -> List[TestStep]:
        """Detect which sidebar menu item leads to the current page (based on URL/page title)
        and generate navigation steps to that page from the dashboard.
        """
        url = scenario.get("url", "") or test_case.url
        page_title = scenario.get("page_title", "") or analyzer.snapshot.get("title", "")
        sidebar_items = analyzer.extract_sidebar()
        if not sidebar_items:
            return []

        # Try to match the current page URL/title to a sidebar item
        matched_label = None
        url_lower = url.lower()
        title_lower = page_title.lower()

        for item in sidebar_items:
            label_lower = item["label"].lower()
            # Check if the sidebar item label appears in the URL or page title
            if label_lower in url_lower or label_lower in title_lower:
                matched_label = item["label"]
                break
            # Also check individual words
            label_words = set(label_lower.split())
            url_words = set(re.sub(r'[/\-_]', ' ', url_lower).split())
            if label_words & url_words:
                matched_label = item["label"]
                break

        if not matched_label:
            return []

        # Generate navigation step
        matched_item = next(i for i in sidebar_items if i["label"] == matched_label)
        return [TestStep(
            action="click", target=matched_item["selector"], value=None,
            description=f"Navigate to {matched_item['label']} via sidebar",
        )]

    def save_test_suite(self, suite: GeneratedTestSuite, 
                       output_file: str) -> str:
        """Save test suite to file
        
        Args:
            suite: Test suite to save
            output_file: Output file path
            
        Returns:
            Path to saved file
        """
        with open(output_file, 'w') as f:
            json.dump(suite.to_dict(), f, indent=2)
        
        return output_file

    @staticmethod
    def _js_locator_to_py(target: str) -> str:
        """Convert JS-style Playwright locator to Python-style.
        
        getByRole('button', { name: 'Login' }) -> get_by_role('button', name='Login')
        """
        method_map = {
            'getByRole': 'get_by_role',
            'getByText': 'get_by_text',
            'getByLabel': 'get_by_label',
            'getByPlaceholder': 'get_by_placeholder',
            'getByTestId': 'get_by_test_id',
            'getByAltText': 'get_by_alt_text',
            'getByTitle': 'get_by_title',
        }
        result = target
        for js, py in method_map.items():
            result = result.replace(js, py)
        # Convert JS object { name: 'Foo' } or { name: "Foo" } → name='Foo'
        result = re.sub(r"\{(\s*(\w+)\s*):\s*['\"]([^'\"]*)['\"]\s*\}", r"\2='\3'", result)
        return result

    @staticmethod
    def _repair_ai_json(raw: str) -> str:
        """Best-effort repair for malformed JSON returned by the model.

        This keeps valid JSON unchanged, but repairs common LLM mistakes such as:
        - unescaped quotes inside string values
        - stray backslashes in paths/selectors
        - literal newlines/tabs inside JSON strings
        """
        if not raw:
            return raw

        repaired = []
        in_string = False
        i = 0
        length = len(raw)

        while i < length:
            ch = raw[i]

            if not in_string:
                repaired.append(ch)
                if ch == '"':
                    in_string = True
                i += 1
                continue

            if ch == '\\':
                if i + 1 < length and raw[i + 1] in '"\\/bfnrtu':
                    repaired.append(ch)
                    repaired.append(raw[i + 1])
                    i += 2
                    continue
                repaired.append('\\\\')
                i += 1
                continue

            if ch == '"':
                lookahead = i + 1
                while lookahead < length and raw[lookahead] in ' \t\r\n':
                    lookahead += 1
                if lookahead >= length or raw[lookahead] in ':,}]':
                    repaired.append(ch)
                    in_string = False
                else:
                    repaired.append('\\"')
                i += 1
                continue

            if ch == '\n':
                repaired.append('\\n')
                i += 1
                continue

            if ch == '\r':
                repaired.append('\\r')
                i += 1
                continue

            if ch == '\t':
                repaired.append('\\t')
                i += 1
                continue

            repaired.append(ch)
            i += 1

        return ''.join(repaired)

    def _generate_python_step_lines(self, test_case: TestCase, indent: int = 4) -> str:
        """Generate step lines for a test case (no file boilerplate, no page.goto).
        
        Args:
            test_case: Generated test case with steps
            indent: Number of spaces for indentation (4 for direct, 8 for template insertion)
            
        Returns:
            Step lines with proper indentation
        """
        lines = []
        pad = ' ' * indent

        for step in test_case.steps:
            target = step.target
            # Handle raw locator(...) expression from sidebar pw values (e.g. locator("a:nth-child(2) > .q-item__section i").first)
            if target.startswith("locator(") and not target.startswith("page.locator("):
                m = re.match(r"locator\(['\"]([^'\"]+)['\"]\)(\.first)?", target)
                if m:
                    suffix = m.group(2) or ""
                    target = f"page.locator({json.dumps(m.group(1))}){suffix}"
                else:
                    target = f"page.locator({json.dumps(target)})"
            normalized_role_target = self._css_has_text_to_role(target)
            if normalized_role_target:
                target = normalized_role_target
            # Convert JS-style getBy* to Python get_by_*
            elif target.startswith("getBy"):
                target = self._js_locator_to_py(f"page.{target}")
            # page.locator(...) already valid — except when AI wraps getByRole inside it
            elif target.startswith("page.locator"):
                if "getByRole" in target or "getByText" in target:
                    m = re.search(r"page\.locator\('(.+)'\)", target)
                    if m:
                        inner = m.group(1)
                        inner_norm = inner.replace('"', "'")
                        converted = self._pw_to_display(inner_norm)
                        if converted.startswith("page."):
                            target = converted
                        else:
                            target = target
                    else:
                        target = target
                else:
                    target = target
            # page.getByRole(...) — needs JS→Python conversion
            elif target.startswith("page."):
                target = self._js_locator_to_py(target)
            # Raw CSS selector — wrap in page.locator
            elif not target.startswith("get_"):
                target = f"page.locator({json.dumps(target)})"

            comment = f"{pad}# {step.description}" if step.description else ""
            if comment:
                lines.append(comment)

            if step.action == "fill":
                value = step.value or "test_value"
                lines.append(f"{pad}{target}.fill('{value}')")
                lines.append('')
            elif step.action == "click":
                lines.append(f"{pad}{target}.click()")
                lines.append(f"{pad}page.wait_for_load_state('domcontentloaded')")
                lines.append('')
            elif step.action == "verify":
                expected = step.expected or step.value
                if expected == "visible":
                    lines.append(f"{pad}expect({target}).to_be_visible()")
                    lines.append('')
                elif expected and expected not in ("visible", "form_submitted", "page_loaded", "loaded"):
                    if expected.startswith("http"):
                        lines.append(f"{pad}expect(page).to_have_url('{expected}')")
                        lines.append('')

        return '\n'.join(lines)

    def generate_python_perform_ui_steps(self, test_case: TestCase, indent: int = 4) -> str:
        """Generate perform_ui step body for insertion into templates.
        
        Returns only the step lines (no file boilerplate, no page.goto).
        Suitable for {{PERFORM_UI}} in standard/hybrid templates.
        
        Args:
            test_case: Generated test case with steps
            indent: Indentation for step lines
            
        Returns:
            Step lines suitable for {{PERFORM_UI}} placeholder
        """
        return self._generate_python_step_lines(test_case, indent)

    def generate_python_direct_template(self, test_case: TestCase, starting_page_url: str = "") -> str:
        """Generate Playwright Python direct test code (no API replay).
        
        Args:
            test_case: Generated test case with steps
            starting_page_url: URL of the starting page (halaman induk)
            
        Returns:
            Python Playwright test code
        """
        lines = []
        lines.append('# Auto-generated test case')
        lines.append(f'# {test_case.name} — {test_case.description}')
        lines.append(f'# Type: {test_case.test_type}  Priority: {test_case.priority}')
        lines.append('')
        lines.append('import pytest')
        lines.append('from playwright.sync_api import Page, expect')
        lines.append('')
        lines.append('')
        lines.append('def test_ui(page: Page):')
        goto_url = starting_page_url if (starting_page_url and starting_page_url != test_case.url) else test_case.url
        lines.append(f'    page.goto("{goto_url}")')
        lines.append("    page.wait_for_load_state('networkidle')")
        lines.append('')

        steps = self._generate_python_step_lines(test_case, indent=4)
        if steps:
            lines.append(steps)

        return '\n'.join(lines).strip() + '\n'

    def generate_convue_template(self, test_case: TestCase) -> str:
        """Generate ConVue-compatible test template
        
        Args:
            test_case: Generated test case
            
        Returns:
            ConVue test template code
        """
        template = f"""
// Auto-generated test case: {test_case.name}
// Description: {test_case.description}
// Type: {test_case.test_type}
// Priority: {test_case.priority}

describe('{test_case.name}', () => {{
  it('should {test_case.description.lower()}', async () => {{
    const page = await browser.newPage();
    
    // Setup
    await page.goto('{test_case.url}');
    
    // Test steps
"""
        
        for step in test_case.steps:
            target = step.target
            if target.startswith("locator(") and not target.startswith("page.locator("):
                m = re.match(r"locator\(['\"]([^'\"]+)['\"]\)(\.first)?", target)
                if m:
                    suffix = m.group(2) or ""
                    target = f"page.locator('{m.group(1)}'){suffix}"
                else:
                    target = f"page.locator('{target}')"
            elif target.startswith("getBy"):
                target = f"page.{target}"
            elif target.startswith("page.locator"):
                target = target
            elif not target.startswith("page."):
                target = f"page.locator('{target}')"
            # Convert Python-style page.get_by_role(...) back to JS page.getByRole(...)
            target = re.sub(r"page\.get_by_role\(", "page.getByRole(", target)
            target = re.sub(r"page\.get_by_text\(", "page.getByText(", target)
            target = re.sub(r"page\.get_by_placeholder\(", "page.getByPlaceholder(", target)
            target = re.sub(r"page\.get_by_label\(", "page.getByLabel(", target)
            target = re.sub(r"page\.get_by_test_id\(", "page.getByTestId(", target)
            target = re.sub(r"page\.get_by_alt_text\(", "page.getByAltText(", target)
            target = re.sub(r"page\.get_by_title\(", "page.getByTitle(", target)
            # Convert Python-style kwargs name='Foo' → { name: 'Foo' } inside getBy*()
            if "getBy" in target:
                target = re.sub(r",\s+(\w+)='([^']*)'", r", { \1: '\2' }", target)
            # Convert Python-style filter(has_text='...') to JS-style filter({ hasText: '...' })
            target = re.sub(
                r"\.filter\(has_text='([^']*)'\)",
                lambda m: f".filter({{ hasText: '{m.group(1)}' }})",
                target
            )
            if step.action == "fill":
                template += f"    await {target}.fill('{step.value}');\n"
            elif step.action == "click":
                template += f"    await {target}.click();\n"
            elif step.action == "verify":
                template += f"    // Verify: {step.expected}\n"
                if step.expected == "visible":
                    template += f"    await expect({target}).toBeVisible();\n"
        
        template += """
    // Cleanup
    await page.close();
  }});
}});
"""
        
        return template


class TestCaseAgent:
    """Agentic loop for test case generation with automatic quality refinement
    
    This agent improves upon simple prompt-based generation by:
    1. Generating initial test case
    2. Evaluating quality (0-1 score) across 4 dimensions:
       - Action coverage (45%): expected vs actual step count
       - Action variety (10%): click/fill/verify diversity
       - Element coverage (25%): mentioned elements found in locators
       - Locator quality (20%): selector specificity (row context, action type)
    3. If quality < threshold (0.80), identifying missing steps
    4. Optionally refining prompt and generating again
    5. Merging results for final output
    """
    
    # Configuration
    MAX_REFINEMENT_ATTEMPTS = 2
    QUALITY_THRESHOLD = 0.80
    ENABLE_LOGGING = True
    
    # Quality scoring weights
    ACTION_COVERAGE_WEIGHT = 0.45
    ACTION_VARIETY_WEIGHT = 0.10
    ELEMENT_COVERAGE_WEIGHT = 0.25
    LOCATOR_QUALITY_WEIGHT = 0.20
    
    def __init__(self, gemma_api_key: str, model: str = "google/gemma-4-31b-it:free"):
        """Initialize TestCaseAgent with improved quality-based test generation

        Args:
            gemma_api_key: OpenRouter API key
            model: OpenRouter model identifier (e.g., "google/gemma-4-31b-it:free")
        """
        self.generator = TestCaseGenerator(gemma_api_key, model)
        self.gemma_api_key = gemma_api_key
        self.model = model
        
        # Statistics tracking
        self.stats = {
            'total_cases': 0,
            'cases_refined': 0,
            'total_ai_calls': 0,
            'initial_scores': [],
            'final_scores': [],
            'per_case': []
        }
        self.current_case_idx = 0
    
    def generate_with_refinement(self, scenario: Dict[str, Any], 
                                analyzer: SnapshotAnalyzer,
                                starting_page_url: str = "") -> Optional[TestCase]:
        """Generate test case with agentic refinement loop
        
        Args:
            scenario: Scenario dictionary with 'name', 'description', etc
            analyzer: SnapshotAnalyzer instance
            starting_page_url: URL of the starting page (halaman induk)
            
        Returns:
            TestCase or None if generation fails
        """
        start_time = time.time()
        self.stats['total_cases'] += 1
        self.current_case_idx = len(self.stats['per_case'])
        case_stats = {
            'name': scenario.get('name', 'Unknown'),
            'attempts': 0,
            'initial_score': 0.0,
            'final_score': 0.0,
            'refined': False,
            'refinement_reason': None,
            'missing_steps': [],
            'timing': {}
        }
        
        # Attempt 1: Initial generation
        logger.info(f"Starting test case generation", case_num=self.current_case_idx + 1, scenario=case_stats['name'])
        
        attempt1_start = time.time()
        try:
            test_case = self.generator._ai_generate_test_case(scenario, analyzer, starting_page_url=starting_page_url)
        except Exception as e:
            import traceback
            print(f"[Agent] CRASH in _ai_generate_test_case: {e}", flush=True)
            traceback.print_exc()
            test_case = None
        attempt1_time = time.time() - attempt1_start
        
        self.stats['total_ai_calls'] += 1
        case_stats['attempts'] = 1
        case_stats['timing']['initial_generation'] = attempt1_time
        
        logger.debug(f"AI call #1 completed", duration_sec=f"{attempt1_time:.2f}")
        
        if not test_case:
            logger.warning(f"Failed to generate initial test case")
            self.stats['per_case'].append(case_stats)
            return None
        
        logger.info(f"Initial generation complete", steps_count=len(test_case.steps))
        
        # Evaluate quality
        eval_start = time.time()
        quality_score = self._evaluate_quality(test_case, scenario)
        eval_time = time.time() - eval_start
        
        case_stats['initial_score'] = quality_score
        case_stats['timing']['quality_evaluation'] = eval_time
        self.stats['initial_scores'].append(quality_score)
        
        logger.info(f"Quality evaluation", quality_score=f"{quality_score:.3f}", threshold=self.QUALITY_THRESHOLD)
        
        # If quality acceptable, return
        if quality_score >= self.QUALITY_THRESHOLD:
            logger.info(f"Quality acceptable, test case ready", final_quality=f"{quality_score:.3f}")
            case_stats['final_score'] = quality_score
            self.stats['per_case'].append(case_stats)
            self.stats['final_scores'].append(quality_score)
            return test_case
        
        # Quality too low, attempt refinement
        if case_stats['attempts'] < self.MAX_REFINEMENT_ATTEMPTS:
            logger.info(f"Quality below threshold, attempting refinement")
            
            # Identify missing steps
            gap_start = time.time()
            missing = self._identify_missing(test_case, scenario, analyzer)
            gap_time = time.time() - gap_start
            
            case_stats['missing_steps'] = missing
            case_stats['timing']['gap_analysis'] = gap_time
            
            logger.debug(f"Gap analysis complete", missing_items=len(missing))
            for item in missing[:3]:
                logger.debug(f"  Missing: {item}")
            
            # Refine prompt and generate again
            logger.info(f"Generating refined test case")
            
            attempt2_start = time.time()
            refined_case = self._refine_generation(scenario, analyzer, missing, test_case, starting_page_url=starting_page_url)
            attempt2_time = time.time() - attempt2_start
            
            self.stats['total_ai_calls'] += 1
            case_stats['attempts'] = 2
            case_stats['timing']['refinement_generation'] = attempt2_time
            
            logger.debug(f"AI call #2 completed", duration_sec=f"{attempt2_time:.2f}")
            
            if refined_case:
                # Evaluate refined case
                refined_score = self._evaluate_quality(refined_case, scenario)
                logger.info(f"Refinement quality", quality_score=f"{refined_score:.3f}")
                
                # Merge initial + refined
                test_case = self._merge_test_cases(test_case, refined_case)
                final_score = self._evaluate_quality(test_case, scenario)
                case_stats['refined'] = True
                case_stats['refinement_reason'] = f"Quality {quality_score:.2f} < {self.QUALITY_THRESHOLD}"
                case_stats['final_score'] = final_score
                
                logger.info(f"Merge complete", 
                           initial_quality=f"{quality_score:.3f}",
                           refined_quality=f"{refined_score:.3f}",
                           final_quality=f"{final_score:.3f}",
                           steps_count=len(test_case.steps))
                
                self.stats['cases_refined'] += 1
                self.stats['final_scores'].append(final_score)
            else:
                # Refinement failed, use initial
                case_stats['final_score'] = quality_score
                case_stats['refined'] = False
                case_stats['refinement_reason'] = "Refinement attempt failed"
                self.stats['final_scores'].append(quality_score)
                logger.warning(f"Refinement failed, using initial result")
        else:
            # Max attempts reached
            case_stats['final_score'] = quality_score
            case_stats['refined'] = False
            case_stats['refinement_reason'] = f"Max attempts ({self.MAX_REFINEMENT_ATTEMPTS}) reached"
            self.stats['final_scores'].append(quality_score)
            logger.warning(f"Max refinement attempts reached")
        
        total_time = time.time() - start_time
        case_stats['timing']['total'] = total_time
        logger.info(f"Test case generation finished", 
                   total_time_sec=f"{total_time:.2f}",
                   final_quality=f"{case_stats['final_score']:.3f}",
                   was_refined=case_stats['refined'])
        
        self.stats['per_case'].append(case_stats)
        return test_case
    
    def _evaluate_quality(self, test_case: TestCase, scenario: Dict[str, Any]) -> float:
        """Score test case quality 0-1 based on completeness vs scenario
        
        Scoring factors:
        - Action coverage (45%): do we have expected number of actions?
        - Action variety (10%): do we have different action types?
        - Element coverage (25%): are mentioned elements actually used?
        - Locator quality (20%): are selectors specific (row context, action type)?
        
        Args:
            test_case: Generated TestCase
            scenario: Original scenario
            
        Returns:
            Score between 0 and 1
        """
        if not test_case.steps:
            return 0.0
        
        scenario_text = scenario.get('description', '').lower()
        
        # Factor 1: Action count coverage (0-0.45)
        expected_actions = self._count_scenario_actions(scenario_text)
        actual_actions = len(test_case.steps)
        
        if expected_actions > 0:
            action_coverage_score = min(1.0, actual_actions / expected_actions) * self.ACTION_COVERAGE_WEIGHT
        else:
            action_coverage_score = 0.2 if actual_actions > 0 else 0.0
        
        # Factor 2: Action variety (0-0.10)
        action_types = set(s.action for s in test_case.steps)
        expected_types = {'click', 'fill', 'verify'}
        actual_type_count = len(action_types & expected_types)
        action_variety_score = min(1.0, actual_type_count / 3) * self.ACTION_VARIETY_WEIGHT
        
        # Factor 3: Element coverage (0-0.25)
        elements_mentioned = self._extract_element_mentions(scenario_text)
        elements_in_steps = set()
        
        for step in test_case.steps:
            target = step.target.lower()
            for elem in elements_mentioned:
                if elem.lower() in target:
                    elements_in_steps.add(elem)
        
        if len(elements_mentioned) > 0:
            element_coverage_score = min(1.0, len(elements_in_steps) / len(elements_mentioned)) * self.ELEMENT_COVERAGE_WEIGHT
        else:
            element_coverage_score = 0.1 if len(elements_in_steps) > 0 else 0.0
        
        # Factor 4: Locator quality (0-0.20)
        locator_quality_score = self._evaluate_locator_quality(test_case, scenario_text) * self.LOCATOR_QUALITY_WEIGHT
        
        # Total score
        total_score = action_coverage_score + action_variety_score + element_coverage_score + locator_quality_score
        return min(1.0, total_score)
    
    def _count_scenario_actions(self, scenario_text: str) -> int:
        """Count expected number of actions in scenario description
        
        Looks for action keywords in Indonesian/English:
        - klik, click → click action
        - ganti, ubah, fill → fill action
        - verifikasi, verify → verify action
        
        Args:
            scenario_text: Scenario description in lowercase
            
        Returns:
            Estimated number of actions
        """
        action_keywords = {
            # Click actions
            'klik': 1, 'click': 1, 'tekan': 1, 'press': 1,
            # Fill actions
            'ganti': 1, 'ubah': 1, 'fill': 1, 'isi': 1, 'masukkan': 1,
            'enter': 1, 'type': 1,
            # Verify actions
            'verifikasi': 1, 'verify': 1, 'lihat': 0.5, 'check': 1,
            'cek': 0.5, 'pastikan': 1, 'ensure': 1
        }
        
        action_count = 0
        for keyword, weight in action_keywords.items():
            count = scenario_text.count(keyword)
            action_count += count * weight
        
        # Ensure minimum of 1
        return max(1, int(action_count))
    
    def _extract_element_mentions(self, scenario_text: str) -> List[str]:
        """Extract element references from scenario text
        
        Looks for UI element names mentioned (buttons, fields, links, etc)
        
        Args:
            scenario_text: Scenario description
            
        Returns:
            List of mentioned element names/descriptions
        """
        elements = []
        
        # Common patterns: "klik [element]", "ganti [field]", etc
        patterns = [
            r'klik\s+(?:button|icon|menu|tombol)?\s*([a-zA-Z0-9\s\-_]+?)(?:\s+(?:di|untuk|lalu|kemudian|dan|,|$))',
            r'ganti\s+([a-zA-Z0-9\s\-_]+?)\s+(?:menjadi|dengan|ke|$)',
            r'fill\s+([a-zA-Z0-9\s\-_]+?)\s+(?:with|dengan|$)',
            r'verify\s+([a-zA-Z0-9\s\-_]+?)\s+(?:appears|visible|tampil|$)',
            r'click\s+([a-zA-Z0-9\s\-_]+?)(?:\s+(?:and|then|button|$))',
            # Also just capture words that follow action keywords
            r'(?:klik|click|ganti|ubah|fill|verifikasi|verify)\s+([a-zA-Z0-9\s\-_]+?)(?:\s|,|$)',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, scenario_text, re.IGNORECASE)
            for m in matches:
                elem = m.strip()
                if elem and len(elem) > 1:  # Filter out single char noise
                    elements.append(elem)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_elements = []
        for elem in elements:
            elem_lower = elem.lower()
            if elem_lower not in seen and len(elem_lower.split()) <= 3:  # Max 3 words
                seen.add(elem_lower)
                unique_elements.append(elem)
        
        return unique_elements
    
    def _evaluate_locator_quality(self, test_case: TestCase, scenario_text: str) -> float:
        """Score locator specificity 0-1 based on selector quality
        
        Rewards:
        - Row-specific filters (has_text, has-text with row identifiers)
        - Action-specific selectors (btn-action with correct action text)
        - Proper Playwright locator patterns
        
        Args:
            test_case: Generated TestCase
            scenario_text: Lowercase scenario description
            
        Returns:
            Score between 0 and 1
        """
        if not test_case.steps:
            return 0.0
        
        scores = []
        row_identifiers = set()
        
        # Extract potential row identifiers from scenario (names, unique values)
        row_patterns = re.findall(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b', scenario_text)
        for rp in row_patterns:
            word_count = len(rp.split())
            if 1 <= word_count <= 3:
                row_identifiers.add(rp.lower())
        
        # Also grab standalone quoted terms
        quoted = re.findall(r'"([^"]+)"', scenario_text)
        for q in quoted:
            if len(q.split()) <= 3:
                row_identifiers.add(q.lower())
        
        for step in test_case.steps:
            target = step.target.lower()
            step_score = 0.0
            
            # Check 1: Has row-specific filter (has_text or has-text with identifier)
            has_row_filter = False
            for rid in row_identifiers:
                rid_clean = rid.strip()
                if len(rid_clean) > 1:
                    if f"has_text='{rid_clean}'" in target or f'has_text="{rid_clean}"' in target:
                        has_row_filter = True
                        break
                    if f"has-text('{rid_clean}')" in target or f'has-text("{rid_clean}")' in target:
                        has_row_filter = True
                        break
                    if f"has_text={rid_clean}" in target:
                        has_row_filter = True
                        break
            if has_row_filter:
                step_score += 0.4
            
            # Check 2: Uses button.btn-action for action buttons
            if 'btn-action' in target:
                step_score += 0.2
            
            # Check 3: Action text matches step action type
            action = step.action.lower()
            if action == 'click':
                if 'has-text(' in target or 'has_text=' in target:
                    step_score += 0.2
                if 'click' in scenario_text and ('btn-action' in target or 'button' in target):
                    step_score += 0.1
            elif action == 'fill':
                if 'input' in target or 'field' in target or 'textarea' in target:
                    step_score += 0.2
            elif action == 'verify':
                if 'visible' in target or 'text' in target or 'exist' in target:
                    step_score += 0.2
            
            # Check 4: Uses filter() for row disambiguation
            if 'filter(' in target or '.filter' in target:
                step_score += 0.1
            
            scores.append(min(1.0, step_score))
        
        if not scores:
            return 0.0
        
        return sum(scores) / len(scores)
    
    def _identify_missing(self, test_case: TestCase, scenario: Dict[str, Any],
                         analyzer: SnapshotAnalyzer) -> List[str]:
        """Identify gaps between generated test case and scenario requirements
        
        Args:
            test_case: Generated test case
            scenario: Original scenario
            analyzer: Snapshot analyzer
            
        Returns:
            List of missing items (action types, elements, etc)
        """
        missing = []
        scenario_text = scenario.get('description', '').lower()
        
        # Check action types
        scenario_has_click = any(kw in scenario_text for kw in ['klik', 'click', 'tekan', 'press'])
        scenario_has_fill = any(kw in scenario_text for kw in ['ganti', 'ubah', 'fill', 'isi'])
        scenario_has_verify = any(kw in scenario_text for kw in ['verifikasi', 'verify', 'cek', 'check'])
        
        test_actions = {s.action for s in test_case.steps}
        
        if scenario_has_click and 'click' not in test_actions:
            missing.append("Missing 'click' action")
        if scenario_has_fill and 'fill' not in test_actions:
            missing.append("Missing 'fill' action")
        if scenario_has_verify and 'verify' not in test_actions:
            missing.append("Missing 'verify' action")
        
        # Check element coverage
        elements_mentioned = self._extract_element_mentions(scenario_text)
        elements_used = set()
        
        for step in test_case.steps:
            target = step.target.lower()
            for elem in elements_mentioned:
                if elem.lower() in target or target.find(elem.lower()) >= 0:
                    elements_used.add(elem)
        
        for elem in elements_mentioned:
            if elem not in elements_used:
                missing.append(f"Element '{elem}' not covered")
        
        # Check step count
        expected_steps = self._count_scenario_actions(scenario_text)
        if len(test_case.steps) < expected_steps:
            missing.append(f"Expected ~{expected_steps} steps, got {len(test_case.steps)}")
        
        return missing
    
    def _refine_generation(self, scenario: Dict[str, Any], analyzer: SnapshotAnalyzer,
                          missing: List[str], initial_case: TestCase,
                          starting_page_url: str = "") -> Optional[TestCase]:
        """Generate refined test case focusing on identified gaps
        
        Args:
            scenario: Original scenario
            analyzer: Snapshot analyzer
            missing: List of identified missing items
            initial_case: Initial generated test case
            starting_page_url: URL of the starting page (halaman induk)
            
        Returns:
            Refined TestCase or None
        """
        # Build enhanced scenario description highlighting what was missing
        enhanced_scenario = dict(scenario)
        
        missing_str = '\n'.join(f"  - {m}" for m in missing[:5])  # Limit to 5 items
        enhanced_description = f"""{scenario['description']}

[REFINEMENT NOTE - Review and complete the following:]
{missing_str}

Previous attempt generated {len(initial_case.steps)} steps. Please ensure ALL required actions are included."""
        
        enhanced_scenario['description'] = enhanced_description
        
        # Call AI again with enhanced prompt
        refined_case = self.generator._ai_generate_test_case(enhanced_scenario, analyzer, starting_page_url=starting_page_url)
        return refined_case
    
    def _merge_test_cases(self, initial: TestCase, refined: TestCase) -> TestCase:
        """Merge two test cases, deduplicating steps
        
        Combines steps from both cases while:
        - Avoiding duplicate steps (same target + action)
        - Maintaining logical order
        - Keeping the more complete description
        
        Args:
            initial: Initial test case
            refined: Refined test case
            
        Returns:
            Merged test case
        """
        merged = TestCase(
            name=refined.name or initial.name,
            description=refined.description or initial.description,
            tags=list(set(initial.tags + refined.tags)),
            test_type=refined.test_type or initial.test_type,
            priority=refined.priority or initial.priority,
            url=refined.url or initial.url
        )
        
        # Track seen steps to avoid duplicates
        seen_steps = set()
        
        # Add refined steps first (likely more complete)
        for step in refined.steps:
            step_key = (step.action, step.target)
            if step_key not in seen_steps:
                merged.steps.append(step)
                seen_steps.add(step_key)
        
        # Add any remaining initial steps
        for step in initial.steps:
            step_key = (step.action, step.target)
            if step_key not in seen_steps:
                merged.steps.append(step)
                seen_steps.add(step_key)
        
        return merged
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get agent execution statistics
        
        Returns:
            Dictionary with execution stats
        """
        avg_initial = sum(self.stats['initial_scores']) / len(self.stats['initial_scores']) if self.stats['initial_scores'] else 0.0
        avg_final = sum(self.stats['final_scores']) / len(self.stats['final_scores']) if self.stats['final_scores'] else 0.0
        
        return {
            'enabled': True,
            'total_cases': self.stats['total_cases'],
            'cases_refined': self.stats['cases_refined'],
            'total_ai_calls': self.stats['total_ai_calls'],
            'avg_calls_per_case': self.stats['total_ai_calls'] / max(self.stats['total_cases'], 1),
            'avg_initial_quality': avg_initial,
            'avg_final_quality': avg_final,
            'quality_improvement': avg_final - avg_initial,
            'per_case_details': self.stats['per_case']
        }


class SnapshotToTestCaseConverter:
    """Main converter class orchestrating the conversion process"""

    def __init__(self, gemma_api_key: Optional[str] = None, model: str = "google/gemma-4-31b-it:free", enable_agent: bool = True):
        """Initialize SnapshotToTestCaseConverter
        
        Args:
            gemma_api_key: API key for Gemma 4 (optional for mock mode)
            model: OpenRouter model identifier (e.g., "google/gemma-4-31b-it:free")
            enable_agent: Use agentic loop for test generation refinement
        """
        self.generator = TestCaseGenerator(gemma_api_key, model, enable_agent=enable_agent)
    
    def convert_snapshot(self, snapshot: Dict[str, Any], 
                        url: str = "",
                        output_dir: Optional[str] = None,
                        scenario: Optional[str] = None,
                        scenario_name: Optional[str] = None,
                        enable_agent: Optional[bool] = None,
                        starting_page_url: str = "",
                        enrichment: Optional[Dict] = None) -> GeneratedTestSuite:
        """Convert a snapshot to test cases
        
        Args:
            snapshot: Snapshot data from Phase 2
            url: Page URL
            output_dir: Optional directory to save results
            scenario: Optional user-written scenario description to guide test generation
            scenario_name: Optional explicit name for the test case
            enable_agent: Use agentic loop for refinement (overrides default)
            starting_page_url: URL of the starting page (halaman induk)
            
        Returns:
            GeneratedTestSuite with test cases
        """
        # Generate test suite — use AI when API key is configured
        use_mock = not bool(self.generator.gemma_api_key)
        suite = self.generator.generate_from_snapshot(snapshot, url, use_mock=use_mock, custom_scenario=scenario, scenario_name=scenario_name, enable_agent=enable_agent, starting_page_url=starting_page_url, enrichment=enrichment)
        
        # Save if output directory specified
        if output_dir:
            import os
            os.makedirs(output_dir, exist_ok=True)
            
            # Save test suite JSON
            suite_file = os.path.join(output_dir, f"{suite.suite_id}_suite.json")
            self.generator.save_test_suite(suite, suite_file)
            
            # Generate ConVue templates
            for idx, test_case in enumerate(suite.test_cases):
                template = self.generator.generate_convue_template(test_case)
                template_file = os.path.join(output_dir, f"{suite.suite_id}_test_{idx}.js")
                with open(template_file, 'w') as f:
                    f.write(template)
        
        return suite

    def batch_convert_snapshots(self, snapshots: List[Dict[str, Any]],
                               urls: List[str],
                               output_dir: Optional[str] = None) -> List[GeneratedTestSuite]:
        """Convert multiple snapshots
        
        Args:
            snapshots: List of snapshot data
            urls: List of corresponding URLs
            output_dir: Optional output directory
            
        Returns:
            List of generated test suites
        """
        suites = []
        
        for snapshot, url in zip(snapshots, urls):
            suite = self.convert_snapshot(snapshot, url, output_dir)
            suites.append(suite)
        
        return suites
