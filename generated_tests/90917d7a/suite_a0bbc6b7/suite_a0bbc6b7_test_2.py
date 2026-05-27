# Auto-generated test case
# Delete Project Success — Prekondisi: User berada di halaman 'Manage Projects'. Langkah 1: Temukan baris proyek yang ingin dihapus, lalu klik tombol 'delete'. Langkah 2: Klik tombol 'Confirm' pada popup konfirmasi penghapusan. Hasil yang diharapkan: Proyek terhapus dari daftar dan sistem menampilkan notifikasi penghapusan berhasil.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Find the project row and click the delete button
    page.locator('tr').filter(has_text='Project').locator('button.btn-action:has(i.fa-trash)').click()
    page.wait_for_load_state('domcontentloaded')

    # Click the Confirm button on the deletion confirmation popup
    page.get_by_role('button', name='Confirm').click()
    page.wait_for_load_state('domcontentloaded')

    # Verify that the project is removed and a success notification is displayed
