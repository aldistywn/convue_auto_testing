from playwright.sync_api import Page, expect

def cross_validate_ui_api(page: Page, response_json, ui_locator: str, api_path: list):

    try:
        # 🔥 Get API value dynamically based on path
        api_value = response_json
        for key in api_path:
            if isinstance(api_value, dict):
                api_value = api_value.get(key, {})
            else:
                api_value = ""
                break
        if isinstance(api_value, dict):
            api_value = ""

        # 🔥 Get UI value dynamically
        ui_element = ui_locator

        # ✅ Wait until element visible
        expect(ui_element).to_be_visible(timeout=5000)

        # 🔥 DEBUG: ensure correct element
        try:
            count = ui_element.count()
            print(f"🔎 Locator count: {count}")
        except:
            print("⚠️ Cannot count locator")

        # 🔥 If multiple or wrong element, try more specific selector
        if hasattr(ui_element, "count") and ui_element.count() > 1:
            ui_element = ui_element.first

        # ✅ Safely get value (input or text)
        try:
            tag_name = ui_element.evaluate("el => el.tagName").lower()

            if tag_name in ["input", "textarea"]:
                ui_value = ui_element.input_value().strip()
            else:
                ui_value = ui_element.inner_text().strip()
        except:
            # fallback via JS (handles re-render issues)
            ui_value = page.evaluate(
                "(el) => el.value !== undefined ? el.value : el.innerText",
                ui_element
            ).strip()

        print(f"🔍 UI Value: {ui_value}")
        print(f"🔍 API Value: {api_value}")

        assert ui_value == api_value

        print("✅ Cross Validation Passed (UI == API)")
        return True

    except Exception as e:
        print("❌ Cross Validation Failed")
        print(f"Error: {e}")
        raise

def cross_validate_ui_api_multidata(page: Page, response_json, ui_locator, locator_array: str, match_key: str, match_value: str, api_field: str):

    try:
        # 🔥 Correct way: get data first, then nested array
        data = response_json.get("data", {})
        data_list = data.get(locator_array, []) if isinstance(data, dict) else []

        # 🔥 Find matching item in API list
        api_value = ""
        for item in data_list:
            if item.get(match_key) == match_value:
                api_value = item.get(api_field, "")
                break

        # 🔥 Get UI value
        ui_element = ui_locator
        expect(ui_element).to_be_visible(timeout=5000)

        # 🔥 DEBUG: ensure correct element
        try:
            count = ui_element.count()
            print(f"🔎 Locator count: {count}")
        except:
            print("⚠️ Cannot count locator")

        # 🔥 If multiple or wrong element, try more specific selector
        if hasattr(ui_element, "count") and ui_element.count() > 1:
            ui_element = ui_element.first

        try:
            tag_name = ui_element.evaluate("el => el.tagName").lower()

            if tag_name in ["input", "textarea"]:
                ui_value = ui_element.input_value().strip()
            else:
                ui_value = ui_element.inner_text().strip()
        except:
            ui_value = page.evaluate(
                "(el) => el.value !== undefined ? el.value : el.innerText",
                ui_element
            ).strip()

        print(f"🔍 UI Value: {ui_value}")
        print(f"🔍 API Value: {api_value}")

        assert ui_value == api_value

        print(f"✅ Cross Validation Passed ({api_field})")
        return True

    except Exception as e:
        print("❌ Cross Validation Failed (List आधारित)")
        print(f"Error: {e}")
        raise

def cross_validate_from_list_1_array(page: Page, response_json, ui_locator, match_key: str, match_value: str, api_field: str):

    try:
        data_list = response_json.get("data", [])

        # 🔥 Find matching item in API list
        api_value = ""
        for item in data_list:
            if item.get(match_key) == match_value:
                api_value = item.get(api_field, "")
                break

        # 🔥 Get UI value
        ui_element = ui_locator
        expect(ui_element).to_be_visible(timeout=5000)

        # 🔥 DEBUG: ensure correct element
        try:
            count = ui_element.count()
            print(f"🔎 Locator count: {count}")
        except:
            print("⚠️ Cannot count locator")

        # 🔥 If multiple or wrong element, try more specific selector
        if hasattr(ui_element, "count") and ui_element.count() > 1:
            ui_element = ui_element.first

        try:
            tag_name = ui_element.evaluate("el => el.tagName").lower()

            if tag_name in ["input", "textarea"]:
                ui_value = ui_element.input_value().strip()
            else:
                ui_value = ui_element.inner_text().strip()
        except:
            ui_value = page.evaluate(
                "(el) => el.value !== undefined ? el.value : el.innerText",
                ui_element
            ).strip()

        print(f"🔍 UI Value: {ui_value}")
        print(f"🔍 API Value: {api_value}")

        assert ui_value == api_value

        print(f"✅ Cross Validation Passed ({api_field})")
        return True

    except Exception as e:
        print("❌ Cross Validation Failed (List आधारित)")
        print(f"Error: {e}")
        raise

def cross_validate_from_list_1_array_multidata(page: Page, response_json, ui_locator, match_key: str, match_value: str, data: str, api_field: str):

    try:
        data_raw = response_json.get("data", [])

        # 🔥 Ensure data_list is iterable list
        if isinstance(data_raw, list):
            data_list = data_raw
        elif isinstance(data_raw, dict):
            data_list = [data_raw]  # wrap dict into list
        else:
            data_list = []

        # 🔥 Find matching item in API list
        api_value = ""
        for item in data_list:
            if not isinstance(item, dict):
                continue

            if str(item.get(match_key)) == str(match_value):
                user_data = item.get(data, {})
                # 🔥 Handle when user_data is a dict (your case)
                if isinstance(user_data, dict):
                    api_value = user_data.get(api_field, "")

                # 🔥 Fallback if it's a list (future-proof)
                elif isinstance(user_data, list):
                    for sub_item in user_data:
                        if isinstance(sub_item, dict) and api_field in sub_item:
                            api_value = sub_item.get(api_field, "")
                            break  

        # 🔥 Get UI value
        ui_element = ui_locator
        expect(ui_element).to_be_visible(timeout=5000)

        # 🔥 DEBUG: ensure correct element
        try:
            count = ui_element.count()
            print(f"🔎 Locator count: {count}")
        except:
            print("⚠️ Cannot count locator")

        # 🔥 If multiple or wrong element, try more specific selector
        if hasattr(ui_element, "count") and ui_element.count() > 1:
            ui_element = ui_element.first

        try:
            tag_name = ui_element.evaluate("el => el.tagName").lower()

            if tag_name in ["input", "textarea"]:
                ui_value = ui_element.input_value().strip()
            else:
                ui_value = ui_element.inner_text().strip()
        except:
            ui_value = page.evaluate(
                "(el) => el.value !== undefined ? el.value : el.innerText",
                ui_element
            ).strip()

        print(f"🔍 UI Value: {ui_value}")
        print(f"🔍 API Value: {api_value}")

        assert ui_value == api_value

        print(f"✅ Cross Validation Passed ({api_field})")
        return True

    except Exception as e:
        print("❌ Cross Validation Failed (List आधारित)")
        print(f"Error: {e}")
        raise

def cross_validate_from_list_2_array(page: Page, response_json, ui_locator, match_key1: str, match_value1: str, locator_array: str, match_key2: str, match_value2: str, api_field: str):

    try:
        data_list = response_json.get("data", [])
        

        # 🔥 Find matching item in API list (including nested user_group_data)
        api_value = ""
        for item in data_list:
            if item.get(match_key1) == match_value1:
                # check nested list
                user_groups = item.get(locator_array, [])
                for item in user_groups:
                    if item.get(match_key2) == match_value2:
                        api_value = item.get(api_field, "")
                        break

        # 🔥 Get UI value
        ui_element = ui_locator
        expect(ui_element).to_be_visible(timeout=5000)

        # 🔥 DEBUG: ensure correct element
        try:
            count = ui_element.count()
            print(f"🔎 Locator count: {count}")
        except:
            print("⚠️ Cannot count locator")

        # 🔥 If multiple or wrong element, try more specific selector
        if hasattr(ui_element, "count") and ui_element.count() > 1:
            ui_element = ui_element.first

        try:
            tag_name = ui_element.evaluate("el => el.tagName").lower()

            if tag_name in ["input", "textarea"]:
                ui_value = ui_element.input_value().strip()
            else:
                ui_value = ui_element.inner_text().strip()
        except:
            ui_value = page.evaluate(
                "(el) => el.value !== undefined ? el.value : el.innerText",
                ui_element
            ).strip()

        print(f"🔍 UI Value: {ui_value}")
        print(f"🔍 API Value: {api_value}")

        assert ui_value == api_value

        print(f"✅ Cross Validation Passed ({api_field})")
        return True

    except Exception as e:
        print("❌ Cross Validation Failed (List आधारित)")
        print(f"Error: {e}")
        raise

def cross_validate_from_list_2_array_multidata(page: Page, response_json, ui_locator, match_key1: str, match_value1: str, locator_array: str, match_key2: str, match_value2: str, data: str, api_field: str):

    try:
        data_list = response_json.get("data", [])
        

        # 🔥 Find matching item in API list (including nested user_group_data)
        api_value = ""
        for item in data_list:
            if item.get(match_key1) == match_value1:
                # check nested list
                user_groups = item.get(locator_array, [])
                for item in user_groups:
                    if item.get(match_key2) == match_value2:
                        user_data = item.get(data, {})

                        # 🔥 Handle when user_data is a dict (your case)
                        if isinstance(user_data, dict):
                            api_value = user_data.get(api_field, "")

                        # 🔥 Fallback if it's a list (future-proof)
                        elif isinstance(user_data, list):
                            for sub_item in user_data:
                                if isinstance(sub_item, dict) and api_field in sub_item:
                                    api_value = sub_item.get(api_field, "")
                                    break

        # 🔥 Get UI value
        ui_element = ui_locator
        expect(ui_element).to_be_visible(timeout=5000)

        # 🔥 DEBUG: ensure correct element
        try:
            count = ui_element.count()
            print(f"🔎 Locator count: {count}")
        except:
            print("⚠️ Cannot count locator")

        # 🔥 If multiple or wrong element, try more specific selector
        if hasattr(ui_element, "count") and ui_element.count() > 1:
            ui_element = ui_element.first

        try:
            tag_name = ui_element.evaluate("el => el.tagName").lower()

            if tag_name in ["input", "textarea"]:
                ui_value = ui_element.input_value().strip()
            else:
                ui_value = ui_element.inner_text().strip()
        except:
            ui_value = page.evaluate(
                "(el) => el.value !== undefined ? el.value : el.innerText",
                ui_element
            ).strip()

        print(f"🔍 UI Value: {ui_value}")
        print(f"🔍 API Value: {api_value}")

        assert ui_value == api_value

        print(f"✅ Cross Validation Passed ({api_field})")
        return True

    except Exception as e:
        print("❌ Cross Validation Failed (List आधारित)")
        print(f"Error: {e}")
        raise


def _parse_api_path(api_path: str):
    segments = []
    for part in api_path.split("."):
        part = part.strip()
        if not part:
            continue
        if part.endswith("[]"):
            segments.append((part[:-2], True))
        else:
            segments.append((part, False))
    return segments


def _matches_filters(item, filters):
    if not filters:
        return True
    if not isinstance(item, dict):
        return False
    for key, value in filters.items():
        if key in item and str(item.get(key)) != str(value):
            return False
    return True


def _extract_values_by_path(data, segments, filters):
    if not segments:
        return [data]

    key, is_list = segments[0]
    if isinstance(data, dict):
        data = data.get(key, [] if is_list else None)
    else:
        return []

    if is_list:
        if not isinstance(data, list):
            return []
        values = []
        for item in data:
            if isinstance(item, dict) and not _matches_filters(item, filters):
                continue
            values.extend(_extract_values_by_path(item, segments[1:], filters))
        return values

    return _extract_values_by_path(data, segments[1:], filters)


def cross_validate_by_path(page: Page, response_json, ui_locator, api_path: str, filters: dict):
    try:
        segments = _parse_api_path(api_path)
        api_values = _extract_values_by_path(response_json, segments, filters)

        ui_element = ui_locator
        expect(ui_element).to_be_visible(timeout=5000)

        try:
            count = ui_element.count()
            print(f"🔎 Locator count: {count}")
        except:
            print("⚠️ Cannot count locator")

        if hasattr(ui_element, "count") and ui_element.count() > 1:
            ui_element = ui_element.first

        try:
            tag_name = ui_element.evaluate("el => el.tagName").lower()
            if tag_name in ["input", "textarea"]:
                ui_value = ui_element.input_value().strip()
            else:
                ui_value = ui_element.inner_text().strip()
        except:
            ui_value = page.evaluate(
                "(el) => el.value !== undefined ? el.value : el.innerText",
                ui_element
            ).strip()

        normalized_values = [str(v).strip() for v in api_values if not isinstance(v, (dict, list))]
        print(f"🔍 UI Value: {ui_value}")
        print(f"🔍 API Values (sample): {normalized_values[:5]}")

        assert ui_value in normalized_values

        print("✅ Cross Validation Passed (Path Match)")
        return True

    except Exception as e:
        print("❌ Cross Validation Failed (Path Match)")
        print(f"Error: {e}")
        raise
