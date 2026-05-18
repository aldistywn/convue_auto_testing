"""
Snapshot Recorder for ConVue Test Engine
Records all Playwright elements from a web page with their metadata, selectors, and properties.
Snapshots are used for automated test case generation with Gemma 4 model.
"""

import json
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path


logger = logging.getLogger(__name__)


class SafeJSONEncoder(json.JSONEncoder):
    """JSON encoder that handles non-serializable objects like JSHandle."""
    
    def default(self, obj):
        # Convert JSHandle and other non-serializable objects to string
        if hasattr(obj, '_impl'):
            return str(obj)
        if not isinstance(obj, (str, int, float, bool, list, dict, type(None))):
            return str(obj)
        return super().default(obj)


class ElementSnapshot:
    """Represents a single captured element on a page."""
    
    def __init__(
        self,
        selector: str,
        role: Optional[str] = None,
        accessible_name: Optional[str] = None,
        tag_name: Optional[str] = None,
        text_content: Optional[str] = None,
        attributes: Optional[Dict[str, str]] = None,
        is_visible: bool = True,
        is_enabled: bool = True,
        bounding_box: Optional[Dict[str, float]] = None,
        parent_selector: Optional[str] = None,
        index_in_parent: int = 0,
        pw: Optional[Dict[str, str]] = None,
    ):
        """Initialize element snapshot."""
        self.selector = selector
        self.role = role
        self.accessible_name = accessible_name
        self.tag_name = tag_name
        self.text_content = text_content or ""
        self.attributes = attributes or {}
        self.is_visible = is_visible
        self.is_enabled = is_enabled
        self.bounding_box = bounding_box or {}
        self.parent_selector = parent_selector
        self.index_in_parent = index_in_parent
        self.pw = pw or {}
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert element snapshot to dictionary."""
        # Ensure all attributes are JSON-serializable
        safe_attributes = {}
        for k, v in self.attributes.items():
            if v is not None and not hasattr(v, '_impl'):  # Skip JSHandle objects
                safe_attributes[k] = str(v) if not isinstance(v, (str, int, float, bool)) else v
        
        safe_bbox = {}
        for k, v in (self.bounding_box or {}).items():
            if isinstance(v, (int, float)):
                safe_bbox[k] = v
        
        return {
            "selector": self.selector,
            "role": self.role,
            "accessible_name": self.accessible_name,
            "tag_name": self.tag_name,
            "text_content": self.text_content[:100] if self.text_content else "",
            "attributes": safe_attributes,
            "is_visible": self.is_visible,
            "is_enabled": self.is_enabled,
            "bounding_box": safe_bbox,
            "parent_selector": self.parent_selector,
            "index_in_parent": self.index_in_parent,
            "pw": self.pw,
        }


class PageSnapshot:
    """Represents a complete page snapshot with all captured elements."""
    
    def __init__(
        self,
        url: str,
        title: str,
        timestamp: Optional[str] = None,
        viewport_size: Optional[Dict[str, int]] = None,
    ):
        """Initialize page snapshot."""
        self.url = url
        self.title = title
        self.timestamp = timestamp or datetime.now().isoformat()
        self.viewport_size = viewport_size or {}
        self.elements: List[ElementSnapshot] = []
        self.page_structure: Optional[Dict[str, Any]] = None
    
    def add_element(self, element: ElementSnapshot) -> None:
        """Add element snapshot to page."""
        self.elements.append(element)
    
    def add_elements(self, elements: List[ElementSnapshot]) -> None:
        """Add multiple element snapshots to page."""
        self.elements.extend(elements)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert page snapshot to dictionary."""
        return {
            "url": self.url,
            "title": self.title,
            "timestamp": self.timestamp,
            "viewport_size": self.viewport_size,
            "element_count": len(self.elements),
            "elements": [elem.to_dict() for elem in self.elements],
            "page_structure": self.page_structure,
        }


class SnapshotRecorder:
    """Records page snapshots during Playwright page interactions."""

    SIDEBAR_ROLES = {"menuitem", "menuitemradio", "menuitemcheckbox", "tab", "treeitem"}
    SIDEBAR_KEYWORDS = ("q-item__section", "q-item", "sidebar", "menu-item", "nav-item", "drawer")
    
    def __init__(self, storage_dir: str = "./snapshots"):
        """Initialize snapshot recorder."""
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(exist_ok=True, parents=True)
        
        # Session snapshots (memory)
        self.current_session: List[PageSnapshot] = []
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    def capture_page_snapshot(self, page) -> PageSnapshot:
        """
        Capture all elements from current page state.
        
        Args:
            page: Playwright page object
        
        Returns:
            PageSnapshot object containing all captured elements
        """
        url = page.url
        title = page.title()
        
        # Get viewport size
        viewport_size = page.viewport_size or {"width": 1280, "height": 720}
        
        snapshot = PageSnapshot(url=url, title=title, viewport_size=viewport_size)
        
        # Capture all interactive elements
        elements = self._capture_interactive_elements(page)
        snapshot.add_elements(elements)
        
        # Capture page structure
        snapshot.page_structure = self._capture_page_structure(page)
        
        return snapshot
    
    def _capture_interactive_elements(self, page) -> List[ElementSnapshot]:
        """Capture all interactive elements from page."""
        elements = []
        
        # Define interactive selectors to capture
        interactive_selectors = [
            "button",
            "a",
            "input",
            "textarea",
            "select",
            "[role='button']",
            "[role='link']",
            "[role='menuitem']",
            "[role='tab']",
            "[role='checkbox']",
            "[role='radio']",
            "label",
            ".q-item__section",
            ".q-item",
            "[clickable]",
        ]
        
        for selector in interactive_selectors:
            try:
                elements_list = page.query_selector_all(selector)
                for idx, element in enumerate(elements_list):
                    elem_snapshot = self._extract_element_data(page, element, selector, idx)
                    if elem_snapshot:
                        elements.append(elem_snapshot)
            except Exception as e:
                logger.debug(f"Error capturing selector {selector}: {e}")
        
        return elements
    
    def _extract_element_data(self, page, element, selector: str, index: int) -> Optional[ElementSnapshot]:
        """Extract metadata from a single element."""
        try:
            # Get element locator
            locator = page.locator(selector).nth(index)
            
            # Don't skip off-screen elements — they are valid DOM elements needed for test generation
            
            # Extract basic properties
            tag_name = self._get_tag_name(element)
            text_content = element.text_content() or ""
            
            # Extract accessibility info
            role = element.get_attribute("role")
            aria_label = element.get_attribute("aria-label")
            aria_labelledby = element.get_attribute("aria-labelledby")
            accessible_name = aria_label or aria_labelledby or text_content or ""
            
            # Extract attributes
            attributes = {
                "type": element.get_attribute("type"),
                "name": element.get_attribute("name"),
                "id": element.get_attribute("id"),
                "class": element.get_attribute("class"),
                "placeholder": element.get_attribute("placeholder"),
                "value": element.get_attribute("value"),
                "href": element.get_attribute("href"),
                "data-testid": element.get_attribute("data-testid"),
            }
            # Remove None values
            attributes = {k: v for k, v in attributes.items() if v}
            class_name = attributes.get("class", "")
            is_sidebar = self._is_sidebar_element(selector, role, class_name)
            
            # Get bounding box
            bounding_box = element.bounding_box()
            bounding_box_dict = (
                {
                    "x": bounding_box["x"],
                    "y": bounding_box["y"],
                    "width": bounding_box["width"],
                    "height": bounding_box["height"],
                }
                if bounding_box
                else {}
            )
            
            # Get enabled state
            is_enabled = True
            try:
                is_enabled = locator.is_enabled()
            except:
                is_enabled = not element.get_attribute("disabled")
            
            # Generate CSS selector for element
            css_selector = self._generate_element_selector(page, element, selector, is_sidebar=is_sidebar)
            
            # Build Playwright locator strategies
            pw_locators = self._build_pw_locators(element, role, aria_label, text_content, css_selector, is_sidebar=is_sidebar)
            
            return ElementSnapshot(
                selector=css_selector,
                role=role,
                accessible_name=accessible_name,
                tag_name=tag_name,
                text_content=text_content,
                attributes=attributes,
                is_visible=True,
                is_enabled=is_enabled,
                bounding_box=bounding_box_dict,
                index_in_parent=index,
                pw=pw_locators,
            )
        except Exception as e:
            logger.debug(f"Error extracting element data: {e}")
            return None
    
    def _generate_element_selector(self, page, element, fallback_selector: str, is_sidebar: bool = False) -> str:
        """Generate a stable CSS selector for element."""
        try:
            # Try to get data-testid first (most stable)
            testid = element.get_attribute("data-testid")
            if testid:
                return f'[data-testid="{testid}"]'
            
            # Try to get ID
            elem_id = element.get_attribute("id")
            if elem_id:
                return f"#{elem_id}"

            if is_sidebar:
                sidebar_selector = self._generate_sidebar_selector(element)
                if sidebar_selector:
                    return sidebar_selector
            
            # Generate role-based selector
            role = element.get_attribute("role")
            if role:
                accessible_name = element.get_attribute("aria-label") or ""
                if accessible_name:
                    return f'[role="{role}"][aria-label="{accessible_name}"]'
            
            # Use text content for differentiation
            tag_name = element.get_property("tagName")
            text = element.text_content() or ""
            if not text and tag_name in ["BUTTON", "A"]:
                # Icon-only button — try to extract icon class for differentiation
                try:
                    icon = element.query_selector("i, span.material-icons, span.q-icon")
                    if icon:
                        icon_cls = icon.get_attribute("class") or ""
                        import re as _re
                        fa_styles = {"fa-solid", "fa-regular", "fa-light", "fa-thin", "fa-duotone", "fa-brands"}
                        fa_names = [c for c in icon_cls.split() if c.startswith("fa-") and c not in fa_styles]
                        icon_text = icon.text_content() or ""
                        if fa_names:
                            text = fa_names[0].replace("fa-", "").replace("-", " ")
                            # For Font Awesome icons, use class-based selector (works in browser)
                            fa_icon_class = fa_names[0]
                            return f"button.btn-action:has(i.{fa_icon_class})"
                        elif icon_text:
                            text = icon_text.strip()
                except:
                    pass
            if text and tag_name in ["A", "LABEL", "SPAN", "DIV", "INPUT"]:
                safe_text = text.strip().replace("'", "\\'")[:50]
                if len(safe_text) > 1:
                    return f"{tag_name.lower()}:has-text('{safe_text}')"

            # Use attribute-based selector as fallback
            attrs = {}
            for attr in ("type", "name", "placeholder", "aria-label"):
                val = element.get_attribute(attr)
                if val:
                    attrs[attr] = val
            if attrs:
                return tag_name.lower() + "".join(f'[{k}="{v}"]' for k, v in attrs.items())

            # Fallback to provided selector
            return fallback_selector
        except:
            return fallback_selector
    
    def _build_pw_locators(self, element, role, aria_label, text_content, css_selector, is_sidebar: bool = False) -> Dict[str, str]:
        """Build Playwright locator strategies for an element — returns only the best locator."""
        pw = {}
        testid = element.get_attribute("data-testid")
        placeholder = element.get_attribute("placeholder")
        alt = element.get_attribute("alt")
        title = element.get_attribute("title")
        tag = self._get_tag_name(element).lower()
        elem_id = element.get_attribute("id")

        if is_sidebar and css_selector:
            pw["css"] = self._locator_expression(css_selector)
            return pw

        if testid:
            pw["test_id"] = f"getByTestId('{testid}')"
            return pw

        if role:
            if aria_label:
                pw["role"] = f"getByRole('{role}', {{ name: '{aria_label}' }})"
            elif text_content and tag in ("button", "a"):
                safe = text_content.strip().replace("'", "\\'")[:50]
                pw["role"] = f"getByRole('{role}', {{ name: '{safe}' }})"
            else:
                pw["role"] = f"getByRole('{role}')"
            return pw

        label_el = element.get_attribute("aria-labelledby")
        if label_el:
            label_text = element.get_property("textContent")
            if label_text:
                pw["label"] = f"getByLabel('{str(label_text).strip().replace(chr(39), chr(92)+chr(39))[:50]}')"
                return pw

        if placeholder:
            pw["placeholder"] = f"getByPlaceholder('{placeholder.replace(chr(39), chr(92)+chr(39))}')"
            return pw

        if text_content and tag in ("button", "a", "label", "span", "div"):
            safe = text_content.strip().replace("'", "\\'")[:50]
            if len(safe) < 50:
                pw["text"] = f"getByText('{safe}')"
                return pw

        if elem_id:
            pw["css"] = f"page.locator('#{elem_id}')"
            return pw

        if alt:
            pw["alt"] = f"getByAltText('{alt.replace(chr(39), chr(92)+chr(39))}')"
        if title:
            pw["title"] = f"getByTitle('{title.replace(chr(39), chr(92)+chr(39))}')"
        if not pw and css_selector:
            pw["css"] = self._locator_expression(css_selector)
        return pw

    def _get_tag_name(self, element) -> str:
        """Get the element tag name as an uppercase string."""
        try:
            tag_name = element.evaluate("(node) => node.tagName")
            return str(tag_name or "").upper()
        except Exception:
            return ""

    def _is_sidebar_element(self, selector: str, role: Optional[str], class_name: str) -> bool:
        """Detect sidebar-like navigation elements."""
        role_value = (role or "").lower()
        selector_value = (selector or "").lower()
        class_value = (class_name or "").lower()
        return (
            role_value in self.SIDEBAR_ROLES
            or any(keyword in selector_value for keyword in self.SIDEBAR_KEYWORDS)
            or any(keyword in class_value for keyword in self.SIDEBAR_KEYWORDS)
        )

    def _generate_sidebar_selector(self, element) -> str:
        """Generate a sidebar-friendly selector for Quasar navigation items."""
        try:
            class_name = element.get_attribute("class") or ""
            if "q-item__section" not in class_name:
                return ""

            selector = element.evaluate(
                """(node) => {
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
                }"""
            )

            return str(selector or ".q-item__section")
        except Exception:
            return ".q-item__section"

    def _locator_expression(self, selector: str, first: bool = False, nth: Optional[int] = None) -> str:
        """Build a raw Playwright locator expression without the page prefix."""
        locator = f"locator({json.dumps(selector)})"
        if nth is not None:
            return f"{locator}.nth({nth})"
        if first:
            return f"{locator}.first"
        return locator

    def _capture_page_structure(self, page) -> Dict[str, Any]:
        """Capture overall page structure and metadata."""
        try:
            structure = page.evaluate(
                """() => ({
                    headings: document.querySelectorAll('h1, h2, h3, h4, h5, h6').length,
                    forms: document.querySelectorAll('form').length,
                    inputs: document.querySelectorAll('input').length,
                    buttons: document.querySelectorAll('button').length,
                    links: document.querySelectorAll('a').length,
                    images: document.querySelectorAll('img').length,
                    tables: document.querySelectorAll('table').length,
                    body_classes: document.body.className,
                    body_id: document.body.id,
                })"""
            )
            # Ensure all values are JSON-serializable
            return {k: v for k, v in structure.items() if v is not None}
        except Exception as e:
            logger.warning(f"Error capturing page structure: {e}")
            return {}
    
    def save_snapshot(self, snapshot: PageSnapshot, filename: Optional[str] = None) -> Path:
        """
        Save snapshot to JSON file.
        
        Args:
            snapshot: PageSnapshot object
            filename: Optional custom filename (without extension)
        
        Returns:
            Path to saved file
        """
        if not filename:
            # Use URL path as filename
            safe_filename = snapshot.url.replace("https://", "").replace("http://", "").replace("/", "_")[:50]
            filename = f"{self.session_id}_{safe_filename}"
        
        filepath = self.storage_dir / f"{filename}.json"
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(snapshot.to_dict(), f, indent=2, ensure_ascii=False, cls=SafeJSONEncoder)
        
        logger.info(f"Snapshot saved: {filepath}")
        return filepath
    
    def save_snapshot_jsonl(self, snapshot: PageSnapshot, filename: str = "snapshots") -> Path:
        """
        Append snapshot to JSONL file (one JSON object per line).
        Useful for streaming large snapshot collections.
        
        Args:
            snapshot: PageSnapshot object
            filename: JSONL filename (without extension)
        
        Returns:
            Path to JSONL file
        """
        filepath = self.storage_dir / f"{filename}.jsonl"
        
        with open(filepath, "a", encoding="utf-8") as f:
            json.dump(snapshot.to_dict(), f, ensure_ascii=False, cls=SafeJSONEncoder)
            f.write("\n")
        
        logger.info(f"Snapshot appended to JSONL: {filepath}")
        return filepath
    
    def add_to_session(self, snapshot: PageSnapshot) -> None:
        """Add snapshot to current session."""
        self.current_session.append(snapshot)
    
    def save_session(self, session_name: Optional[str] = None) -> Path:
        """
        Save entire session to JSON file.
        
        Args:
            session_name: Optional custom session name
        
        Returns:
            Path to saved session file
        """
        if not session_name:
            session_name = f"session_{self.session_id}"
        
        filepath = self.storage_dir / f"{session_name}.json"
        
        session_data = {
            "session_id": self.session_id,
            "created": datetime.now().isoformat(),
            "snapshot_count": len(self.current_session),
            "snapshots": [s.to_dict() for s in self.current_session],
        }
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(session_data, f, indent=2, ensure_ascii=False, cls=SafeJSONEncoder)
        
        logger.info(f"Session saved: {filepath}")
        return filepath
    
    def get_session_stats(self) -> Dict[str, Any]:
        """Get statistics about current session."""
        total_elements = sum(len(s.elements) for s in self.current_session)
        
        return {
            "session_id": self.session_id,
            "snapshot_count": len(self.current_session),
            "total_elements": total_elements,
            "avg_elements_per_snapshot": (
                total_elements // len(self.current_session)
                if self.current_session
                else 0
            ),
        }


def record_page_snapshots(page, snapshot_dir: str = "./snapshots") -> SnapshotRecorder:
    """
    Convenience function to create and return a snapshot recorder.
    
    Usage in test:
        recorder = record_page_snapshots(page)
        snapshot = recorder.capture_page_snapshot(page)
        recorder.add_to_session(snapshot)
        recorder.save_session()
    """
    return SnapshotRecorder(storage_dir=snapshot_dir)
