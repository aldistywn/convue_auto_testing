# Auto-generated test case
# Delete Project — Verifikasi penghapusan project melalui tombol delete dan memastikan data hilang dari daftar.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Klik tombol delete pada project
    page.locator('tr').filter(has_text='Aldi').locator('button.btn-action:has-text("delete")').click()
    page.wait_for_load_state('domcontentloaded')

    # Memastikan data hilang dari daftar
