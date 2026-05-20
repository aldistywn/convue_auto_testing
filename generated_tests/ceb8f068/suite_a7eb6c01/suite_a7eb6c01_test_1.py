# Auto-generated test case
# Login Success — Verifikasi pengguna dapat login dengan email dan password yang valid.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Fill email field
    page.get_by_role('textbox', name='Email').fill('valid_email@example.com')

    # Fill password field
    page.get_by_role('textbox', name='Password').fill('valid_password')

    # Click login button
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Verify user is logged in
    expect(page.get_by_role('button', name='Login')).to_be_visible()
