# Auto-generated test case
# test — test
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Verify BUTTON is visible
    expect(page.get_by_role('button', name='Back')).to_be_visible()

    # Verify BUTTON is visible
    expect(page.get_by_role('button', name='Update')).to_be_visible()

    # Verify BUTTON is visible
    expect(page.locator('button.btn-action:has-text("chat")')).to_be_visible()

    # Verify BUTTON is visible
    expect(page.locator('button.btn-action:has(i.fa-align-left)')).to_be_visible()

    # Verify A is visible
    expect(page.get_by_role('link', name='2.57 GB')).to_be_visible()
