# Auto-generated test case
# Form Submission — Test filling out and submitting a form
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Verify form is visible on page
    expect(page.locator("form")).to_be_visible()

    # Fill email field: Email
    page.get_by_role('textbox', name='Email').fill('test_email')

    # Fill password field: Password
    page.get_by_role('textbox', name='Password').fill('test_password')

    # Fill text field: Name
    page.get_by_role('textbox', name='Name').fill('test_text')

    # Fill text field: Search Location (e.g. -7.342960, 112.763432)
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('test_text')

    # Fill text field: 
    page.get_by_role('textbox', name='Search').fill('test_text')

    # Click Login button
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')
