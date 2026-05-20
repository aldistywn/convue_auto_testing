# Auto-generated test case
# Button & Link Interaction — Test clicking various buttons and links on page
# Type: functional  Priority: medium

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Click Login
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Click Forgot Password?
    page.get_by_role('link', name='Forgot Password?').click()
    page.wait_for_load_state('domcontentloaded')

    # Click Standard Layout
    page.get_by_role('button', name='Standard Layout').click()
    page.wait_for_load_state('domcontentloaded')

    # Click chat
    page.locator('button.btn-action:has-text("chat")').click()
    page.wait_for_load_state('domcontentloaded')
