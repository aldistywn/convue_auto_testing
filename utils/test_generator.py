import os

# Resolve template paths relative to this file
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

REPLAY_TEMPLATE = os.path.join(BASE_DIR, "..", "templates", "test_template.py")
HYBRID_TEMPLATE = os.path.join(BASE_DIR, "..", "templates", "test_template_hybrid.py")


def build_cross_validation_code(cv_config, indent="        "):
    """Build cross-validation code snippet from config dict."""
    if not cv_config or not cv_config.get("enabled"):
        return ""

    cv_type = cv_config.get("type", "cross_validate_ui_api")

    if cv_type == "cross_validate_ui_api":
        api_path = cv_config.get("api_path", "").strip()
        ui_locator = cv_config.get("ui_locator", "").strip()

        if not api_path or not ui_locator:
            return ""

        path_list = [p.strip() for p in api_path.split(",") if p.strip()]
        path_str = repr(path_list)

        lines = [
            "# 🔥 Cross Validation (UI vs API)",
            "cross_validate_ui_api(",
            "    page,",
            "    response_json,",
            f"    {ui_locator},",
            f"    api_path={path_str}",
            ")",
        ]
        return "\n".join(indent + line for line in lines)

    if cv_type == "cross_validate_by_path":
        api_path = cv_config.get("api_path", "").strip()
        ui_locator = cv_config.get("ui_locator", "").strip()
        filters = cv_config.get("filters", {}) or {}

        if not api_path or not ui_locator:
            return ""

        lines = [
            "# 🔥 Cross Validation (UI vs API)",
            "try:",
            "    cross_validate_by_path(",
            "        page,",
            "        response_json,",
            f"        {ui_locator},",
            f"        api_path=\"{api_path}\",",
            f"        filters={repr(filters)}",
            "    )",
            f"    cv_results.append(\"✅ PASS | api_path={api_path} | filters={repr(filters)}\")",
            "except Exception as cv_error:",
            f"    cv_results.append(f\"❌ FAIL | api_path={api_path} | error={{cv_error}}\")",
            "    cv_failed = True",
        ]
        return "\n".join(indent + line for line in lines)

    if cv_type == "cross_validate_from_list_1_array":
        ui_locator = cv_config.get("ui_locator", "").strip()
        match_key = cv_config.get("match_key", "").strip()
        match_value = cv_config.get("match_value", "").strip()
        api_field = cv_config.get("api_field", "").strip()

        if not all([ui_locator, match_key, match_value, api_field]):
            return ""

        lines = [
            "# 🔥 Cross Validation (UI vs API)",
            "cross_validate_from_list_1_array(",
            "    page,",
            "    response_json,",
            f"    {ui_locator},",
            f"    match_key=\"{match_key}\",",
            f"    match_value=\"{match_value}\",",
            f"    api_field=\"{api_field}\"",
            ")",
        ]
        return "\n".join(indent + line for line in lines)

    if cv_type == "cross_validate_ui_api_multidata":
        ui_locator = cv_config.get("ui_locator", "").strip()
        locator_array = cv_config.get("locator_array", "").strip()
        match_key = cv_config.get("match_key", "").strip()
        match_value = cv_config.get("match_value", "").strip()
        api_field = cv_config.get("api_field", "").strip()

        if not all([ui_locator, locator_array, match_key, match_value, api_field]):
            return ""

        lines = [
            "# 🔥 Cross Validation (UI vs API)",
            "cross_validate_ui_api_multidata(",
            "    page,",
            "    response_json,",
            f"    {ui_locator},",
            f"    locator_array=\"{locator_array}\",",
            f"    match_key=\"{match_key}\",",
            f"    match_value=\"{match_value}\",",
            f"    api_field=\"{api_field}\"",
            ")",
        ]
        return "\n".join(indent + line for line in lines)

    return ""


def generate_test(file_name, endpoint1, endpoint2, perform_ui_code, folder, template_path, cross_validation_config=None):

    with open(template_path, "r") as f:
        template = f.read()

    template = template.replace("{{FILE_NAME}}", file_name)
    template = template.replace("{{END_POINT1}}", endpoint1)
    template = template.replace("{{END_POINT2}}", endpoint2 or "")
    template = template.replace("{{END_POINT}}", endpoint1)
    template = template.replace("{{PERFORM_UI}}", perform_ui_code)
    
    # Generate and inject cross-validation code if provided
    cv_indent = " " * 16 if template_path == REPLAY_TEMPLATE else " " * 8
    cv_code = build_cross_validation_code(cross_validation_config, indent=cv_indent)
    if cv_code:
        template = template.replace("# __CROSS_VALIDATION__", cv_code)

    output_path = os.path.join(BASE_DIR, "..", "test_case", folder, f"{file_name}.py")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    with open(output_path, "w") as f:
        f.write(template)

    print(f"✅ Test generated: {output_path}")
    return output_path


if __name__ == "__main__":

    FILE_NAME = input("Test file name: ")
    END_POINT1 = input("API endpoint 1: ")
    END_POINT2 = input("API endpoint 2 (optional): ")
    FOLDER = input("Folder (user/project/group/etc): ")

    print("\nChoose framework:")
    print("1 = Replay Framework")
    print("2 = Hybrid Framework")

    framework = input("Enter choice (1 or 2): ")

    if framework == "2":
        template_path = HYBRID_TEMPLATE
    else:
        template_path = REPLAY_TEMPLATE

    print("\nPaste perform_ui code. Finish with ' '\n")

    lines = []
    while True:
        line = input()
        if line == " ":
            break
        lines.append(line)

    PERFORM_UI = "\n".join(lines)

    generate_test(FILE_NAME, END_POINT1, END_POINT2, PERFORM_UI, FOLDER, template_path)
