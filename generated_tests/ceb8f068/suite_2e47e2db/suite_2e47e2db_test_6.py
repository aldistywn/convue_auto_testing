# Auto-generated test case
# Project Action Tools — Verifikasi fungsi tombol upload data file, copy data, set workday, dan set members.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Click upload
    page.locator('button.btn-action:has(i.fa-upload)').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for action to complete
    # Click copy
    page.locator('button.btn-action:has(i.fa-copy)').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for action to complete
    # Click calendar
    page.locator('button.btn-action:has(i.fa-calendar)').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for action to complete
    # Verify expected result
