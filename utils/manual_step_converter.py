import re
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional
from pathlib import Path


ACTION_KEYWORDS = {
    "click": ["click", "klik", "tap", "tekan", "pilih menu", "buka menu", "enter"],
    "fill": ["fill", "isi", "ubah", "ganti", "change", "type", "ketik", "masukkan", "input", "set"],
    "select": ["select", "pilih", "choose"],
    "verify_visible": ["verify", "verify visible", "check visible", "lihat", "periksa", "cek", "pastikan", "verifikasi"],
    "verify_text": ["verify text", "check text", "verify contains", "cek teks"],
    "navigate": ["navigate", "buka", "go to", "goto", "open", "visit"],
    "wait": ["wait", "tunggu", "delay"],
    "hover": ["hover", "arahkan"],
    "scroll": ["scroll", "gulir", "geser"],
    "check": ["check", "centang", "ceklis"],
    "uncheck": ["uncheck", "uncheck", "hapus centang"],
    "clear": ["clear", "bersihkan", "hapus"],
    "press": ["press", "tekan tombol", "press key"],
    "upload": ["upload", "unggah", "pilih file"],
    "screenshot": ["screenshot", "capture", "tangkap layar"],
}

ACTION_ALIAS_MAP = {}
for canonical, aliases in ACTION_KEYWORDS.items():
    for alias in aliases:
        ACTION_ALIAS_MAP[alias.lower()] = canonical


def normalize_step_description(text: str) -> str:
    text = text.strip().strip(".")
    return text[0].upper() + text[1:] if text else ""


def detect_action(step_text: str) -> tuple[str, str, str]:
    step_lower = step_text.lower().strip().lstrip("-* ").strip()

    for alias, canonical in sorted(ACTION_ALIAS_MAP.items(), key=lambda x: -len(x[0])):
        if step_lower.startswith(alias):
            remainder = step_lower[len(alias):].strip().lstrip(":,; ").strip()
            target, value = remainder, ""
            if canonical in ("fill", "type", "ketik", "isi", "ubah", "change", "input", "set"):
                parts = re.split(r"\s+(?:menjadi|to|with|ke|dengan)\s+", remainder, maxsplit=1)
                if len(parts) == 2:
                    target, value = parts[0].strip(), parts[1].strip()
                elif re.search(r"dengan\s+|nilai\s+|value\s+", remainder, re.IGNORECASE):
                    match = re.split(r"(?:dengan|nilai|value)\s+", remainder, maxsplit=1)
                    if len(match) == 2:
                        target, value = match[0].strip(), match[1].strip()
            return canonical, target, value

    # No action keyword detected, treat the whole thing as a description
    # Try to infer action from common patterns
    if step_lower.startswith("pastikan") or step_lower.startswith("cek"):
        return "verify_visible", step_lower[len("pastikan"):].strip().lstrip(":,; ").strip(), ""

    return "click", step_text.strip(), ""


def generate_playwright_code(
    action: str,
    target: str,
    value: str,
    description: str = "",
    step_index: int = 0,
) -> str:
    code = ""
    desc_line = f"    # {description}" if description else f"    # Step {step_index + 1}: {action} {target}"
    code += desc_line + "\n"

    locator = _infer_locator(target)

    if action == "click":
        code += f"    {locator}.click()\n"
        code += "    page.wait_for_load_state('domcontentloaded')\n"

    elif action == "fill":
        fill_val = _quote_value(value) if value else '"test_value"'
        code += f"    {locator}.fill({fill_val})\n"

    elif action == "select":
        select_val = _quote_value(value) if value else '""'
        code += f"    {locator}.select_option({select_val})\n"

    elif action in ("verify_visible", "verify"):
        code += f"    expect({locator}).toBeVisible()\n"

    elif action == "verify_text":
        text_val = _quote_value(value) if value else _quote_value(target)
        code += f"    expect(page.get_by_text({text_val})).toBeVisible()\n"

    elif action == "navigate":
        url_val = _quote_value(value) if value else _quote_value(target)
        code += f"    page.goto({url_val})\n"
        code += "    page.wait_for_load_state('domcontentloaded')\n"

    elif action == "wait":
        ms = value if value and value.isdigit() else "2000"
        code += f"    page.wait_for_timeout({ms})\n"

    elif action == "hover":
        code += f"    {locator}.hover()\n"

    elif action == "scroll":
        direction = target.lower() if target else "down"
        if "up" in direction:
            code += '    page.evaluate("window.scrollBy(0, -500)")\n'
        else:
            code += '    page.evaluate("window.scrollBy(0, 500)")\n'

    elif action == "check":
        code += f"    {locator}.check()\n"

    elif action == "uncheck":
        code += f"    {locator}.uncheck()\n"

    elif action == "clear":
        code += f"    {locator}.clear()\n"

    elif action == "press":
        key = _quote_value(value) if value else '"Enter"'
        code += f"    {locator}.press({key})\n"

    elif action == "upload":
        file_path = _quote_value(value) if value else '"path/to/file"'
        code += f"    {locator}.set_input_files({file_path})\n"

    elif action == "screenshot":
        name = target.replace(" ", "_") if target else f"screenshot_{step_index}"
        code += f'    page.screenshot(path="screenshots/{name}.png")\n'

    code += "\n"
    return code


def _infer_locator(target: str) -> str:
    if not target:
        return "page.locator('/* TODO: specify target */')"

    # If already a locator expression, use directly
    if target.startswith("page.") or target.startswith("locator(") or target.startswith("get_by"):
        return f"page.{target}" if not target.startswith("page.") else target

    # If it contains quotes or specific locator syntax, use locator()
    if re.search(r'[\[\]#\.]', target) and not target.startswith("//"):
        return f"page.locator({_quote_value(target)})"

    text_words = target.split()
    target_lower = target.lower()

    role_map = {
        "button": ["button", "tombol", "btn", "submit"],
        "link": ["link", "tautan"],
        "textbox": ["textbox", "input", "field", "textarea", "kolom"],
        "combobox": ["dropdown", "combobox", "select", "pilihan"],
        "checkbox": ["checkbox", "check"],
        "radio": ["radio"],
        "heading": ["heading", "judul", "header"],
        "menuitem": ["menu item", "menuitem"],
        "tab": ["tab"],
        "dialog": ["dialog", "modal", "popup"],
        "listbox": ["listbox", "list"],
        "option": ["option"],
    }

    for role, keywords in role_map.items():
        if any(kw in target_lower for kw in keywords):
            return f"page.get_by_role('{role}', name={_quote_value(target)})"

    # Check for label-like patterns
    label_indicators = ["label", "field", "kolom", "input", "form"]
    if any(ind in target_lower for ind in label_indicators):
        return f"page.get_by_label({_quote_value(target)})"

    # Check for placeholder pattern
    if "placeholder" in target_lower or "hint" in target_lower:
        return f"page.get_by_placeholder({_quote_value(target)})"

    # Check for test ID pattern
    if "testid" in target_lower or "data-testid" in target_lower:
        test_id = re.sub(r"(data-testid|testid)[=:;\s]*", "", target, flags=re.IGNORECASE).strip()
        return f"page.get_by_test_id({_quote_value(test_id)})"

    # Default: try text match
    if len(target.split()) <= 5:
        return f"page.get_by_text({_quote_value(target)})"

    return f"page.locator({_quote_value(target)})"


def _quote_value(value: str) -> str:
    if not value:
        return '""'
    escaped = value.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


class ManualStepConverter:
    """Converts manual test scenario steps into Playwright test code."""

    @staticmethod
    def convert_steps(
        steps: List[Dict[str, str]],
        test_name: str = "manual_test",
        url: str = "",
        template_id: str = "playwright_standard",
    ) -> Dict[str, Any]:
        perform_ui_code = ""
        step_descriptions = []

        for i, step in enumerate(steps):
            raw_text = step.get("text", "").strip()
            action = step.get("action", "").strip().lower()
            target = step.get("target", "").strip()
            value = step.get("value", "").strip()
            description = step.get("description", "").strip()

            if not action and raw_text:
                action, detected_target, detected_value = detect_action(raw_text)
                if not target:
                    target = detected_target
                if not value:
                    value = detected_value

            if not description:
                description = normalize_step_description(raw_text or f"{action} {target}")

            step_descriptions.append(description or f"Step {i + 1}")

            if action:
                perform_ui_code += generate_playwright_code(
                    action=action,
                    target=target,
                    value=value,
                    description=description,
                    step_index=i,
                )

        if not perform_ui_code:
            perform_ui_code = "    # Add UI actions here\n    pass"

        suite_id = f"manual_{uuid.uuid4().hex[:10]}"

        suite = {
            "suite_id": suite_id,
            "name": test_name,
            "created_at": datetime.now().isoformat(),
            "url": url,
            "page_title": test_name,
            "generation_model": "manual",
            "test_cases": [
                {
                    "id": f"{suite_id}_test_1",
                    "name": test_name,
                    "description": "Manual test scenario",
                    "status": "pending",
                    "priority": "medium",
                    "test_type": "functional",
                    "steps": [
                        {"action": action, "target": target, "value": value, "description": desc}
                        for action, target, value, desc in [
                            (s.get("action", ""), s.get("target", ""), s.get("value", ""), d)
                            for s, d in zip(steps, step_descriptions)
                        ]
                    ],
                    "code": perform_ui_code,
                    "url": url,
                }
            ],
            "perform_ui_code": perform_ui_code,
        }

        return suite

    @staticmethod
    def convert_text_to_steps(text: str) -> List[Dict[str, str]]:
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        steps = []
        for line in lines:
            line = line.lstrip("-*1234567890.) ").strip()
            if not line:
                continue
            action, target, value = detect_action(line)
            steps.append({
                "text": line,
                "action": action,
                "target": target,
                "value": value,
                "description": normalize_step_description(line),
            })
        return steps
