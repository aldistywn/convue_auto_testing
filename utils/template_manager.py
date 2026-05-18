"""
Template Manager - Manages test generation templates for different frameworks
"""

from typing import Dict, List, Any, Optional
from dataclasses import dataclass
import json
from pathlib import Path


@dataclass
class TemplateDefinition:
    """Represents a template definition"""
    template_id: str
    name: str
    description: str
    framework: str
    file_extension: str
    format_type: str  # "playwright" or "hybrid"
    variables: List[str]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "template_id": self.template_id,
            "name": self.name,
            "description": self.description,
            "framework": self.framework,
            "file_extension": self.file_extension,
            "format_type": self.format_type,
            "variables": self.variables
        }


class TemplateManager:
    """Manages test generation templates"""
    
    # Available templates
    TEMPLATES = {
        "playwright_standard": TemplateDefinition(
            template_id="playwright_standard",
            name="Playwright Standard",
            description="Standard Playwright with API replay and validation",
            framework="Playwright",
            file_extension="py",
            format_type="playwright",
            variables=["FILE_NAME", "END_POINT1", "END_POINT2", "PERFORM_UI"]
        ),
        "playwright_hybrid": TemplateDefinition(
            template_id="playwright_hybrid",
            name="Playwright Hybrid",
            description="Playwright with UI-API hybrid validation and cross-validation",
            framework="Playwright",
            file_extension="py",
            format_type="hybrid",
            variables=["FILE_NAME", "END_POINT1", "END_POINT2", "PERFORM_UI"]
        ),
        "javascript_mocha": TemplateDefinition(
            template_id="javascript_mocha",
            name="JavaScript Mocha",
            description="Mocha test framework for Node.js",
            framework="Mocha",
            file_extension="js",
            format_type="javascript",
            variables=["TEST_NAME", "TEST_SUITE", "ASSERTIONS"]
        ),
        "javascript_jest": TemplateDefinition(
            template_id="javascript_jest",
            name="JavaScript Jest",
            description="Jest testing framework for React/Node.js",
            framework="Jest",
            file_extension="js",
            format_type="javascript",
            variables=["TEST_NAME", "TEST_SUITE", "ASSERTIONS"]
        ),
        "playwright_direct": TemplateDefinition(
            template_id="playwright_direct",
            name="Playwright Python Direct",
            description="Clean Playwright Python test with direct UI actions and assertions, no API replay",
            framework="Playwright",
            file_extension="py",
            format_type="playwright",
            variables=["URL", "PERFORM_UI"]
        )
    }
    
    @classmethod
    def get_template(cls, template_id: str) -> Optional[TemplateDefinition]:
        """Get a template by ID"""
        return cls.TEMPLATES.get(template_id)
    
    @classmethod
    def list_templates(cls) -> List[Dict[str, Any]]:
        """List all available templates"""
        return [template.to_dict() for template in cls.TEMPLATES.values()]
    
    @classmethod
    def list_templates_by_framework(cls, framework: str) -> List[TemplateDefinition]:
        """List templates by framework type"""
        return [t for t in cls.TEMPLATES.values() if t.framework == framework]
    
    @classmethod
    def list_templates_by_format(cls, format_type: str) -> List[TemplateDefinition]:
        """List templates by format type (playwright, hybrid, javascript)"""
        return [t for t in cls.TEMPLATES.values() if t.format_type == format_type]
    
    @classmethod
    def get_template_content(cls, template_id: str) -> Optional[str]:
        """Load template content from templates folder"""
        template_map = {
            "playwright_standard": "test_template_standard.py",
            "playwright_hybrid": "test_template_hybrid.py",
        }
        
        if template_id not in template_map:
            return None
        
        templates_dir = Path(__file__).parent.parent / "templates"
        template_file = templates_dir / template_map[template_id]
        
        if template_file.exists():
            try:
                with open(template_file, 'r', encoding='utf-8') as f:
                    return f.read()
            except Exception as e:
                print(f"Error loading template {template_id}: {e}")
                return None
        
        return None
    
    @classmethod
    def render_template(cls, template_id: str, variables: Dict[str, str]) -> Optional[str]:
        """Render a template with the given variables"""
        content = cls.get_template_content(template_id)
        if not content:
            return None
        
        # Replace variables in template
        result = content
        for var_name, var_value in variables.items():
            placeholder = f"{{{{{var_name}}}}}"
            result = result.replace(placeholder, str(var_value))
        
        return result
    
    @classmethod
    def validate_template_variables(cls, template_id: str, variables: Dict[str, str]) -> tuple[bool, List[str]]:
        """Validate that all required variables are provided
        
        Optional variables:
        - END_POINT2 (secondary endpoint)
        """
        template = cls.get_template(template_id)
        if not template:
            return False, ["Template not found"]
        
        # Optional variables that can be empty
        optional_vars = ["END_POINT2"]
        
        missing_vars = []
        for var in template.variables:
            if var in optional_vars:
                continue  # Skip optional variables
            if var not in variables or not variables[var]:
                missing_vars.append(var)
        
        if missing_vars:
            return False, [f"Missing required variables: {', '.join(missing_vars)}"]
        
        return True, []


class TestFlowBuilder:
    """Builds test flows from captured elements"""
    
    @staticmethod
    def build_from_snapshot(snapshot: Dict[str, Any], test_name: str = "") -> Dict[str, Any]:
        """Build test flow from snapshot elements"""
        elements = snapshot.get("elements", [])
        
        flow = {
            "name": test_name or f"Test {len(elements)} elements",
            "steps": [],
            "assertions": []
        }
        
        for element in elements:
            step = TestFlowBuilder._element_to_step(element)
            if step:
                flow["steps"].append(step)
        
        return flow
    
    @staticmethod
    def _element_to_step(element: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Convert an element to a test step"""
        tag_name = element.get("tag_name", "").lower()
        selector = element.get("selector", "")
        text_content = element.get("text_content", "")
        element_type = element.get("type", "")
        pw = element.get("pw", {})
        
        if not selector and not pw:
            return None
        
        # Determine action based on element type
        step = {
            "pw": pw,
        }
        
        role = element.get("role", "").lower()
        is_sidebar_item = role in ("menuitem", "menuitemradio", "menuitemcheckbox", "tab", "treeitem")
        is_sidebar_class = "q-item" in selector or "sidebar" in selector or "menu-item" in selector or "nav-item" in selector

        if tag_name == "input":
            if element_type == "checkbox" or element_type == "radio":
                step.update({
                    "action": "click",
                    "target": selector,
                    "description": f"Click {element_type}",
                    "value": None
                })
            else:
                step.update({
                    "action": "fill",
                    "target": selector,
                    "description": f"Fill input field",
                    "value": ""
                })
        elif tag_name == "button" or tag_name == "a" or is_sidebar_item or is_sidebar_class:
            desc = text_content or tag_name
            if is_sidebar_item or is_sidebar_class:
                desc = f"Navigate to {text_content or 'page'}"
            step.update({
                "action": "click",
                "target": selector,
                "description": desc,
                "value": None
            })
        elif tag_name == "select":
            step.update({
                "action": "select",
                "target": selector,
                "description": f"Select option",
                "value": None
            })
        elif tag_name == "textarea":
            step.update({
                "action": "fill",
                "target": selector,
                "description": f"Fill textarea",
                "value": ""
            })
        elif is_sidebar_item or is_sidebar_class:
            step.update({
                "action": "click",
                "target": selector,
                "description": f"Navigate to {text_content or 'page'}",
                "value": None
            })
        else:
            return None
        
        return step
    
    @staticmethod
    def build_assertion_from_element(element: Dict[str, Any]) -> Dict[str, Any]:
        """Create an assertion from an element"""
        selector = element.get("selector", "")
        text_content = element.get("text_content", "")
        visible = element.get("visible", True)
        
        if not selector:
            return None
        
        assertion = {
            "type": "element_visible" if visible else "element_hidden",
            "target": selector,
            "expected": text_content or "should be visible"
        }
        
        return assertion
