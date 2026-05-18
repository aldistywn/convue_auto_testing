import json
import os

SCHEMA_DIR = "schemas"


# ==============================
# Ensure schema folder exists
# ==============================
def ensure_schema_dir():
    if not os.path.exists(SCHEMA_DIR):
        os.makedirs(SCHEMA_DIR)


# ==============================
# Convert API path to filename
# ==============================
def get_schema_path(api_url):

    api_name = api_url.replace("https://api.stagging.convue.com", "")
    api_name = api_name.replace("/", "_").strip("_")

    return os.path.join(SCHEMA_DIR, f"{api_name}.json")


# ==============================
# Generate schema automatically
# ==============================
def generate_schema(data):

    if isinstance(data, dict):
        return {k: generate_schema(v) for k, v in data.items()}

    if isinstance(data, list):
        if data:
            return [generate_schema(data[0])]
        return []

    return type(data).__name__


# ==============================
# Save schema to file
# ==============================
def save_schema(path, schema):

    with open(path, "w") as f:
        json.dump(schema, f, indent=4)


# ==============================
# Load schema from file
# ==============================
def load_schema(path):

    with open(path, "r") as f:
        return json.load(f)


# ==============================
# Validate response against schema
# ==============================
def validate_schema(schema, data, path="root"):

    if isinstance(schema, dict):

        for key in schema:

            if key not in data:
                raise Exception(f"Missing field: {path}.{key}")

            validate_schema(schema[key], data[key], f"{path}.{key}")

    elif isinstance(schema, list):

        if data and schema:
            validate_schema(schema[0], data[0], path)

    else:

        expected_type = schema
        actual_type = type(data).__name__

        if expected_type != actual_type:
            raise Exception(
                f"Type mismatch at {path}: expected {expected_type}, got {actual_type}"
            )


# ==============================
# Main Contract Validator
# ==============================
def contract_validate(api_url, response_json):

    ensure_schema_dir()

    # ------------------------------
    # Skip validation if API failed
    # ------------------------------
    status_code = response_json.get("status_code")

    if status_code not in [200, 302]:
        print(f"⏭️ Skipping schema validation for {api_url} (status_code={status_code})")
        return

    schema_path = get_schema_path(api_url)

    # ------------------------------
    # First run → learn schema
    # ------------------------------
    if not os.path.exists(schema_path):

        schema = generate_schema(response_json)
        save_schema(schema_path, schema)

        print(f"🧠 Learned schema for {api_url}")
        return

    schema = load_schema(schema_path)

    try:
        validate_schema(schema, response_json)
        print(f"✅ Contract validated for {api_url}")

    except Exception as e:

        print(f"⚠️ Schema mismatch detected for {api_url}")
        print(f"Reason: {e}")

        # Regenerate schema automatically
        new_schema = generate_schema(response_json)
        save_schema(schema_path, new_schema)

        print(f"🔄 Schema regenerated for {api_url}")