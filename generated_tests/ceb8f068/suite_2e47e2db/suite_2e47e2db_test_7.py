# Auto-generated test case
# Sidebar Navigation — Verifikasi navigasi antar menu seperti Manage Holidays, Manage Groups, dan Manage Users.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Click Manage Projects
    page.get_by_role('link', name='Manage Projects').click()
    page.wait_for_load_state('domcontentloaded')

    # Click Manage Holidays
    page.get_by_role('link', name='Manage Holidays').click()
    page.wait_for_load_state('domcontentloaded')

    # Click Manage Groups
    page.get_by_role('link', name='Manage Groups').click()
    page.wait_for_load_state('domcontentloaded')

    # Click Manage Users
    page.get_by_role('link', name='Manage Users').click()
    page.wait_for_load_state('domcontentloaded')

    # Verify User Project Successfully Changed is visible
    expect(page.get_by_role('alert', name='User Project Successfully Changed')).to_be_visible()

    # Verify expected result
