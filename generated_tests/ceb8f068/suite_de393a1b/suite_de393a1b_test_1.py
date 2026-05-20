# Auto-generated test case
# Project Management CRUD - Edit — Memastikan fungsi edit project berjalan dengan benar saat tombol 'edit' diklik.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik tombol edit pada project Aldi
    page.locator('tr').filter(has_text='Aldi').locator('button.btn-action:has-text("edit")').click()
    page.wait_for_load_state('domcontentloaded')
