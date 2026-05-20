# Auto-generated test case
# View User FTP — Memastikan tombol server dapat membuka tampilan FTP user.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik tombol server untuk membuka tampilan FTP user
    page.locator('button.btn-action:has(i.fa-server)').click()
    page.wait_for_load_state('domcontentloaded')
