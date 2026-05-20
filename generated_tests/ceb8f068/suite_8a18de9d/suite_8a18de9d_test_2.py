# Auto-generated test case
# Form Validation — Test form validation with empty fields and invalid data
# Type: negative  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Click Login with empty fields
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Fill Email with invalid email
    page.get_by_role('textbox', name='Email').fill('not-an-email')

    # Fill Password with too-short value
    page.get_by_role('textbox', name='Password').fill('ab')

    # Fill Name with special chars
    page.get_by_role('textbox', name='Name').fill('!@#$%^&*()')

    # Fill Search Location (e.g. -7.342960, 112.763432) with special chars
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('!@#$%^&*()')

    # Fill  with special chars
    page.get_by_role('textbox', name='Search').fill('!@#$%^&*()')

    # Submit with invalid data
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')
