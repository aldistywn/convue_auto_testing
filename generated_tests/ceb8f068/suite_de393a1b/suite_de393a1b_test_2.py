# Auto-generated test case
# Project Management CRUD - Delete — Memastikan project dapat dihapus melalui tombol 'delete' dengan konfirmasi yang tepat.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik tombol delete pada project Aldi
    page.locator('tr').filter(has_text='Aldi').locator('button.btn-action:has-text("delete")').click()
    page.wait_for_load_state('domcontentloaded')
