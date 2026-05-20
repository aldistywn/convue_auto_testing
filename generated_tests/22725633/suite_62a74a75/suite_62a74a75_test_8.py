# Auto-generated test case
# Sidebar Navigation — Test navigating through sidebar menu items
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20627")
    page.wait_for_load_state('networkidle')

    # Navigate to Maintenance
    page.locator("a.q-item:has-text('Maintenance')").click()
    page.wait_for_load_state('domcontentloaded')

    # Navigate to Manage Groups
    page.locator("a.q-item:has-text('Manage Groups')").click()
    page.wait_for_load_state('domcontentloaded')

    # Navigate to Manage Holidays
    page.locator("a.q-item:has-text('Manage Holidays')").click()
    page.wait_for_load_state('domcontentloaded')

    # Navigate to Manage Projects
    page.locator("a:nth-child(2) > .q-item__section i").first.click()
    page.wait_for_load_state('domcontentloaded')

    # Navigate to Manage Users
    page.locator("a.q-item:has-text('Manage Users')").click()
    page.wait_for_load_state('domcontentloaded')

    # Navigate to Support Tickets
    page.locator("a.q-item:has-text('Support Tickets')").click()
    page.wait_for_load_state('domcontentloaded')
