# Auto-generated test case
# debug_test — hapus dika
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # klik hapus dika
    page.locator('tr').filter(has_text='dika').locator('button.btn-action:has(i.fa-trash)').click()
    page.wait_for_load_state('domcontentloaded')
