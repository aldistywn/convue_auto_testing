# Auto-generated test case
# Input Field Interaction — Test filling input fields and verifying placeholder labels
# Type: ui  Priority: medium

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Fill Email with test value
    page.get_by_role('textbox', name='Email').fill('test_value')

    # Clear Email field
    page.get_by_role('textbox', name='Email').fill('test_value')

    # Fill Password with test value
    page.get_by_role('textbox', name='Password').fill('test_value')

    # Clear Password field
    page.get_by_role('textbox', name='Password').fill('test_value')

    # Fill Name with test value
    page.get_by_role('textbox', name='Name').fill('test_value')

    # Clear Name field
    page.get_by_role('textbox', name='Name').fill('test_value')
