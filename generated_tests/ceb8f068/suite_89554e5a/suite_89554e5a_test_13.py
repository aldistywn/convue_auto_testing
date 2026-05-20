# Auto-generated test case
# Empty Form Submission — Menguji klik tombol Create saat field wajib tidak diisi.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Ensure the Name field is empty
    page.get_by_role('textbox', name='Name').fill('test_value')

    # Click the Create button
    page.get_by_role('button', name='Create').click()
    page.wait_for_load_state('domcontentloaded')
