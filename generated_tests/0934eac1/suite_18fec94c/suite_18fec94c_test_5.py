# Auto-generated test case
# Sidebar Navigation — Test navigating through sidebar menu items
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/dashboard/0/1/standard")
    page.wait_for_load_state('networkidle')

    # Navigate to Dashboard
    page.locator("a.q-item:has-text('Dashboard')").click()
    page.wait_for_load_state('domcontentloaded')

    # Navigate to Plots
    page.locator("a.q-item:has-text('Plots')").click()
    page.wait_for_load_state('domcontentloaded')

    # Navigate to Views
    page.locator("a.q-item:has-text('Views')").click()
    page.wait_for_load_state('domcontentloaded')
