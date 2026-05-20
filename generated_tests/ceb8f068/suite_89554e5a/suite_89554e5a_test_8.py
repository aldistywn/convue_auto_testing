# Auto-generated test case
# Copy Data Action — Menguji fungsi copy data untuk menduplikasi informasi project.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik tombol copy untuk menduplikasi data project
    page.locator('button.btn-action:has(i.fa-copy)').click()
    page.wait_for_load_state('domcontentloaded')
