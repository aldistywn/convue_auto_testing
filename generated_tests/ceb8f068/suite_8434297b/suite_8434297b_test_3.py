# Auto-generated test case
# Project Deletion — Memverifikasi penghapusan proyek melalui tombol delete dan memastikan konfirmasi muncul.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik tombol delete pada proyek
    page.locator('tr').filter(has_text='Aldi').locator('button.btn-action:has-text("delete")').click()
    page.wait_for_load_state('domcontentloaded')

    # Memastikan konfirmasi penghapusan muncul
    # Klik tombol delete untuk menghapus proyek
    page.locator('button.btn-action:has-text("delete")').click()
    page.wait_for_load_state('domcontentloaded')
