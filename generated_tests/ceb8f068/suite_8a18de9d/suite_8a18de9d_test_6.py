# Auto-generated test case
# Element Visibility — Test that all key elements are visible on page
# Type: smoke  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Verify BUTTON is visible
    expect(page.get_by_role('button', name='Login')).to_be_visible()

    # Verify A is visible
    expect(page.get_by_role('link', name='Forgot Password?')).to_be_visible()

    # Verify INPUT is visible
    expect(page.get_by_role('textbox', name='Email')).to_be_visible()

    # Verify INPUT is visible
    expect(page.get_by_role('textbox', name='Password')).to_be_visible()

    # Verify BUTTON is visible
    expect(page.get_by_role('button', name='Standard Layout')).to_be_visible()
