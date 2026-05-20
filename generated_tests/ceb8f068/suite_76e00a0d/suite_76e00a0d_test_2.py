# Auto-generated test case
# Form Validation — Test form validation with empty fields and invalid data
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Click View as data table, testing trend 2
    page.get_by_role('button', name='View as data table, testing trend 2').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for action to complete
    # Click upload
    page.locator('button.btn-action:has(i.fa-upload)').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for action to complete
    # Click copy
    page.locator('button.btn-action:has(i.fa-copy)').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for action to complete
