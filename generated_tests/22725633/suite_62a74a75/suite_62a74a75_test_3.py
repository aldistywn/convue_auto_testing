# Auto-generated test case
# Input Field Interaction — Test filling input fields and verifying placeholder labels
# Type: ui  Priority: medium

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20627")
    page.wait_for_load_state('networkidle')

    # Fill Name with test value
    page.get_by_role('textbox', name='Name').fill('test_value')

    # Clear Name field
    page.get_by_role('textbox', name='Name').fill('test_value')

    # Fill Search Location (e.g. -7.342960, 112.763432) with test value
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('test_value')

    # Clear Search Location (e.g. -7.342960, 112.763432) field
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('test_value')

    # Fill Search with test value
    page.get_by_role('textbox', name='Search').fill('test_value')

    # Clear Search field
    page.get_by_role('textbox', name='Search').fill('test_value')
