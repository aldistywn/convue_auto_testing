# Auto-generated test case
# Project Edit/Change — Menguji fungsi pengubahan data proyek melalui tombol edit (Change).
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik tombol edit (Change) pada proyek Aldi
    page.locator('tr').filter(has_text='Aldi').locator('button.btn-action:has-text("edit")').click()
    page.wait_for_load_state('domcontentloaded')

    # Mengubah nama proyek
    page.get_by_role('textbox', name='Name').fill('Project Baru')

    # Verifikasi data proyek berhasil diubah
