# Auto-generated test case
# edit phone number — klik menu view profile, ganti phone number menjadi 081234567890 lalu klik tombol Update dan verifikasi data tersimpan
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/account/change_profile")
    page.wait_for_load_state('networkidle')

    # Navigate to user via sidebar
    page.locator('div:nth-child(5) > .q-item__section').click()
    page.wait_for_load_state('domcontentloaded')

    # Click View Profile
    page.get_by_role('link', name='View Profile').click()
    page.wait_for_load_state('domcontentloaded')

    # Check Apply this profile to all companies and projects I belong to
    # Click    Update
    page.get_by_role('button', name='   Update').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for action to complete
    # Verify &nbsp;Profile Successfully Updated is visible
    expect(page.get_by_role('alert')).to_be_visible()

    # Click Testing Project Auto Updated
    page.get_by_role('button', name='Testing Project Auto Updated').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for action to complete
    # Verify expected result
