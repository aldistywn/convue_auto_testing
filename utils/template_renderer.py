"""
Template Renderer - Renders test templates with captured elements and Gemma-generated flows
"""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass
import json
import re
from pathlib import Path
from utils.template_manager import TemplateManager, TestFlowBuilder


@dataclass
class TemplateRenderRequest:
    """Request to render a template"""
    template_id: str
    snapshot: Dict[str, Any]
    test_name: str
    url: str
    test_flow: Optional[Dict[str, Any]] = None
    additional_variables: Optional[Dict[str, str]] = None


class TemplateRenderer:
    """Renders test templates with Gemma-generated test flows"""
    
    @staticmethod
    def render(request: TemplateRenderRequest) -> Optional[str]:
        """Render a template with the given request data"""
        
        # Get template
        template_def = TemplateManager.get_template(request.template_id)
        if not template_def:
            raise ValueError(f"Template not found: {request.template_id}")
        
        # Get template content
        template_content = TemplateManager.get_template_content(request.template_id)
        if not template_content:
            raise ValueError(f"Failed to load template content: {request.template_id}")
        
        # Build variables from request
        variables = TemplateRenderer._build_variables(
            request.template_id,
            request.snapshot,
            request.test_name,
            request.url,
            request.test_flow,
            request.additional_variables or {}
        )
        
        # Render template
        result = TemplateRenderer._render_with_variables(template_content, variables)
        
        return result
    
    @staticmethod
    def _build_variables(
        template_id: str,
        snapshot: Dict[str, Any],
        test_name: str,
        url: str,
        test_flow: Optional[Dict[str, Any]],
        additional_vars: Dict[str, str]
    ) -> Dict[str, str]:
        """Build template variables from snapshot and test flow"""
        
        variables = {
            "FILE_NAME": test_name.replace(" ", "_"),
            "TEST_NAME": test_name,
            "URL": url,
            "TIMESTAMP": str(datetime.now().isoformat()) if 'datetime' in dir() else "",
        }
        
        # Add additional variables
        variables.update(additional_vars)
        
        # Build UI actions from test flow or snapshot (only if not pre-computed in additional_vars)
        if "PERFORM_UI" not in variables:
            perform_ui = ""
            if test_flow and "steps" in test_flow:
                perform_ui = TemplateRenderer._build_perform_ui_from_flow(test_flow["steps"])
            else:
                perform_ui = TemplateRenderer._build_perform_ui_from_snapshot(snapshot)
            variables["PERFORM_UI"] = perform_ui
        
        # Determine endpoints to inject into templates
        endpoint1 = additional_vars.get("END_POINT1", "/api/")
        endpoint2 = additional_vars.get("END_POINT2", "")
        if not additional_vars.get("END_POINT1") and snapshot:
            captured = None
            if isinstance(snapshot, dict):
                captured = snapshot.get("captured_endpoints") or snapshot.get("metadata", {}).get("captured_endpoints", [])
            else:
                # snapshot may be a PageSnapshot-like object with to_dict
                try:
                    snap_dict = snapshot.to_dict() if hasattr(snapshot, 'to_dict') else None
                    captured = (snap_dict or {}).get("captured_endpoints", [])
                except Exception:
                    captured = []
            
            # Filter out recorder-internal endpoints
            if captured and isinstance(captured, list):
                captured = [ep for ep in captured if "/api/recording/" not in ep.get("path", "")]
            
            if captured and isinstance(captured, list) and len(captured) > 0:
                endpoint1 = captured[0].get("path", "/api/")
            if captured and isinstance(captured, list) and len(captured) > 1:
                endpoint2 = captured[1].get("path", "")

        variables["END_POINT1"] = endpoint1
        variables["END_POINT2"] = endpoint2
        
        # For JavaScript templates
        assertions = TemplateRenderer._build_assertions_from_snapshot(snapshot)
        variables["ASSERTIONS"] = "\n  ".join(assertions) if assertions else "// Add assertions here"
        
        return variables
    
    @staticmethod
    def _js_locator_to_py(js_locator: str) -> str:
        """Convert JS-style Playwright locator to Python-style.
        
        getByRole('button', { name: 'Login' }) -> get_by_role('button', name='Login')
        getByText('Login') -> get_by_text('Login')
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
        result = js_locator
        for js, py in method_map.items():
            result = result.replace(js, py)
        result = re.sub(r"\{(\s*(\w+)\s*):\s*'([^']*)'\s*\}", r"\2='\3'", result)

        # Convert CSS :has-text('...') patterns into locator(..., has_text='...') to avoid nested quote issues
        try:
            if ":has-text(" in result:
                # find the inner text for has-text and the selector without the pseudo
                m = re.search(r":has-text\((['\"])(.*?)\1\)", result)
                if m:
                    has_text_val = m.group(2)
                    # remove the :has-text(...) from the selector
                    sel_without = re.sub(r":has-text\((['\"]).*?\1\)", "", result)

                    # Replace any page.locator(...) or locator(...) call containing the selector
                    sel_match = re.search(r"(?:page\.|)locator\((['\"])(.*?)\1\)", sel_without)
                    if sel_match:
                        raw_sel = sel_match.group(2)
                        # escape single quotes inside selector
                        raw_sel_escaped = raw_sel.replace("'", "\\'")
                        result = f"locator('{raw_sel_escaped}', has_text='{has_text_val}')"
                
            # handle :has(childSelector) where childSelector is not quoted (e.g. :has(i.fa-server))
            if ":has(" in result and ":has-text(" not in result:
                m2 = re.search(r":has\(([^)]+)\)", result)
                if m2:
                    child = m2.group(1).strip()
                    # remove the :has(...) from the selector
                    sel_without2 = re.sub(r":has\([^)]+\)", "", result)
                    sel_match2 = re.search(r"(?:page\.|)locator\((['\"])(.*?)\1\)", sel_without2)
                    if sel_match2:
                        raw_sel = sel_match2.group(2)
                        raw_sel_escaped = raw_sel.replace("'", "\\'")
                        child_escaped = child.replace("'", "\\'")
                        # use Playwright's `has` parameter: locator(selector, has=page.locator(child))
                        result = f"locator('{raw_sel_escaped}', has=page.locator('{child_escaped}'))"
        except Exception:
            pass
        return result

    @staticmethod
    def _pw_locator_code(element: Dict[str, Any]) -> str:
        """Get the best Playwright locator expression from an element's pw field (converted to Python-style)."""
        pw = element.get("pw", {})
        js_code = ""
        if pw.get("role"):
            js_code = pw["role"]
        elif pw.get("text"):
            js_code = pw["text"]
        elif pw.get("label"):
            js_code = pw["label"]
        elif pw.get("placeholder"):
            js_code = pw["placeholder"]
        elif pw.get("test_id"):
            js_code = pw["test_id"]
        elif pw.get("css"):
            js_code = pw["css"]
        if js_code:
            return TemplateRenderer._js_locator_to_py(js_code)
        sel = element.get("selector", "")
        if sel:
            return f"locator('{sel}')"
        return ""

    @staticmethod
    def _build_perform_ui_from_flow(steps: List[Dict[str, Any]]) -> str:
        """Build perform_ui code from test flow steps"""
        code = ""
        
        for step in steps:
            action = step.get("action", "")
            target = step.get("target", "")
            value = step.get("value", "")
            description = step.get("description", "")
            pw_code = TemplateRenderer._pw_locator_code(step)
            
            if action == "click":
                code += f"    # {description}\n"
                if pw_code:
                    code += f"    page.{pw_code}.click()\n"
                else:
                    code += f'    page.locator("{target}").click()\n'
                code += f"    page.wait_for_load_state('domcontentloaded')\n\n"
            
            elif action == "fill":
                code += f"    # {description}\n"
                fill_val = value or "\"test_value\""
                if pw_code:
                    code += f"    page.{pw_code}.fill({fill_val})\n\n"
                else:
                    code += f'    page.locator("{target}").fill({fill_val})\n\n'
            
            elif action == "select":
                code += f"    # {description}\n"
                if pw_code:
                    code += f"    page.{pw_code}.select_option(\"\")\n\n"
                else:
                    code += f'    page.locator("{target}").select_option("")\n\n'
        
        return code if code else "    # Add UI actions here\n    pass"
    
    @staticmethod
    def _build_perform_ui_from_snapshot(snapshot: Dict[str, Any]) -> str:
        """Build perform_ui code from snapshot elements"""
        code = ""
        
        elements = snapshot.get("elements", [])[:10]  # Limit to first 10 elements
        
        for i, element in enumerate(elements):
            tag_name = element.get("tag_name", "").lower()
            text_content = element.get("text_content", "")
            pw_code = TemplateRenderer._pw_locator_code(element)
            
            if not pw_code:
                continue
            
            if tag_name == "button" or tag_name == "a":
                code += f"    # Click {text_content or tag_name} {i+1}\n"
                code += f"    page.{pw_code}.click()\n"
                code += f"    page.wait_for_load_state('domcontentloaded')\n\n"
            
            elif tag_name == "input":
                input_type = element.get("attributes", {}).get("type", "text")
                placeholder = element.get("attributes", {}).get("placeholder", "")
                label_desc = placeholder or text_content or f"input field {i+1}"
                code += f"    # Fill {label_desc}\n"
                code += f"    page.{pw_code}.fill(\"test_value\")\n\n"
        
        return code if code else "    # Add UI actions here\n    pass"
    
    @staticmethod
    def _build_assertions_from_snapshot(snapshot: Dict[str, Any]) -> List[str]:
        """Build assertions from snapshot elements (works for both Python and JS templates)"""
        assertions = []
        
        elements = snapshot.get("elements", [])[:3]  # Limit to first 3 elements
        
        for element in elements:
            selector = element.get("selector", "")
            text_content = element.get("text_content", "")
            
            if not selector:
                continue
            
            # Use locator() which works in both Python and JavaScript
            assertion = f"await expect(page.locator('{selector}')).toBeVisible();"
            if text_content:
                assertion += f" // {text_content}"
            
            assertions.append(assertion)
        
        return assertions
    
    @staticmethod
    def _render_with_variables(template_content: str, variables: Dict[str, str]) -> str:
        """Render template by replacing variables"""
        import re
        result = template_content
        
        for var_name, var_value in variables.items():
            placeholder = f"{{{{{var_name}}}}}"
            code_vars = {"PERFORM_UI", "ASSERTIONS", "STARTING_PAGE_GOTO"}
            safe_value = str(var_value)
            
            if var_name in code_vars:
                # For code blocks: detect template indentation and apply to all lines
                pattern = re.compile(r'^(\s*)\{\{' + re.escape(var_name) + r'\}\}', re.MULTILINE)
                match = pattern.search(result)
                if match:
                    indent = match.group(1)
                    lines = safe_value.split('\n')
                    indented = []
                    for i, line in enumerate(lines):
                        if line.strip():
                            indented.append(indent + line.lstrip())
                        else:
                            indented.append('')
                    safe_value = '\n'.join(indented)
                result = pattern.sub(safe_value, result)
            else:
                safe_value = str(var_value).replace('"', '\\"').replace('\n', '\\n')
                result = result.replace(placeholder, safe_value)
        
        return result


class TestCodeGenerator:
    """Generates test code from templates and flows"""
    
    @staticmethod
    def generate_python_pytest(
        snapshot: Dict[str, Any],
        test_name: str,
        url: str,
        template_id: str = "playwright_standard",
        test_flow: Optional[Dict[str, Any]] = None
    ) -> str:
        """Generate Python pytest code"""
        
        request = TemplateRenderRequest(
            template_id=template_id,
            snapshot=snapshot,
            test_name=test_name,
            url=url,
            test_flow=test_flow
        )
        
        return TemplateRenderer.render(request)
    
    @staticmethod
    def generate_javascript_mocha(
        snapshot: Dict[str, Any],
        test_name: str,
        url: str,
        test_flow: Optional[Dict[str, Any]] = None
    ) -> str:
        """Generate JavaScript Mocha code"""
        
        flow = test_flow or TestFlowBuilder.build_from_snapshot(snapshot, test_name)
        assertions = TemplateRenderer._build_assertions_from_snapshot(snapshot)
        
        code = f"""
const {{ expect }} = require('chai');
const playwrightSync = require('@playwright/test');

describe('{test_name}', () => {{
  let page;

  before(async () => {{
    page = await playwrightSync.chromium.launch().newPage();
  }});

  after(async () => {{
    await page.close();
  }});

  it('should perform test flow', async () => {{
    // Navigate to page
    await page.goto('{url}');

    // Assertions
    {chr(10).join(assertions) if assertions else '// Add assertions'}

    expect(true).to.be.true;
  }});
}});
"""
        return code.strip()
    
    @staticmethod
    def generate_javascript_jest(
        snapshot: Dict[str, Any],
        test_name: str,
        url: str,
        test_flow: Optional[Dict[str, Any]] = None
    ) -> str:
        """Generate JavaScript Jest code"""
        
        flow = test_flow or TestFlowBuilder.build_from_snapshot(snapshot, test_name)
        assertions = TemplateRenderer._build_assertions_from_snapshot(snapshot)
        
        code = f"""
describe('{test_name}', () => {{
  let page;
  let browser;

  beforeAll(async () => {{
    const playwrightSync = require('@playwright/test');
    browser = await playwrightSync.chromium.launch();
    page = await browser.newPage();
  }});

  afterAll(async () => {{
    await page.close();
    await browser.close();
  }});

  it('should perform test flow', async () => {{
    await page.goto('{url}');
    
    {chr(10).join('    ' + a for a in assertions) if assertions else '// Add assertions'}
    
    expect(page).toBeDefined();
  }});
}});
"""
        return code.strip()


from datetime import datetime
