# Auto-generated test case
# Edit Project Details — Menguji tombol edit untuk mengubah informasi project yang sudah ada.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik tombol edit pada project Aldi
    page.locator('tr').filter(has_text='Aldi').locator('button.btn-action:has-text("edit")').click()
    page.wait_for_load_state('domcontentloaded')

    # Mengubah informasi nama project
    page.get_by_role('textbox', name='Name').fill('Informasi Project Baru')

    # Verifikasi bahwa informasi project berhasil diperbarui
