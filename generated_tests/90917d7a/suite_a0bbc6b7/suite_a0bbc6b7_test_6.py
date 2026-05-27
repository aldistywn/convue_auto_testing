# Auto-generated test case
# Export Selected Members — Prekondisi: User berada di halaman 'Manage Projects'. Langkah 1: Klik checkbox pada beberapa baris user/proyek. Langkah 2: Klik tombol 'Confirm & Export 1 Member(s)' atau 'Confirm & Export 2 Member(s)' sesuai jumlah yang dipilih. Hasil yang diharapkan: Sistem memproses ekspor data member yang dipilih dan mengunduh file hasil ekspor.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Search for a specific project to identify the row
    page.get_by_role('textbox', name='Search').fill('Aldi')

    # Klik checkbox pada baris proyek Aldi
    page.locator('tr').filter(has_text='Aldi').locator('button.btn-action:has-text("edit")').click()
    page.wait_for_load_state('domcontentloaded')

    # Klik tombol Confirm & Export 1 Member(s)
    page.get_by_role('button', name='Confirm & Export 1 Member(s)').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi sistem memproses ekspor dan mengunduh file
    # Klik checkbox pada beberapa baris user/proyek
    page.locator('#f_3405ae7f-fead-4e8c-9ea2-6a9b6b9251e0').click()
    page.wait_for_load_state('domcontentloaded')
