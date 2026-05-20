# Auto-generated test case
# Back Button Functionality — Menguji tombol Back untuk kembali ke halaman sebelumnya.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik tombol Back untuk kembali ke halaman sebelumnya
    page.get_by_role('button', name='Back').click()
    page.wait_for_load_state('domcontentloaded')
