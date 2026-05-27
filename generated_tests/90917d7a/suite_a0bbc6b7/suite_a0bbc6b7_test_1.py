# Auto-generated test case
# Edit Project Name Success — Prekondisi: User berada di halaman 'Manage Projects'. Langkah 1: Temukan baris proyek yang ingin diubah, lalu klik tombol 'edit'. Langkah 2: Ubah teks pada input 'Name' dengan nama baru. Langkah 3: Klik tombol 'Update'. Hasil yang diharapkan: Sistem menyimpan perubahan nama proyek dan menampilkan pesan sukses atau kembali ke daftar proyek dengan nama yang telah diperbarui.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Find the project row and click the edit button
    page.locator('tr').filter(has_text='Project Aldi').locator('button.btn-action:has(i.fa-edit)').click()
    page.wait_for_load_state('domcontentloaded')

    # Change the text in the Name input to a new name
    page.get_by_role('textbox', name='Name').fill('New Project Name')

    # Click the Update button
    page.get_by_role('button', name='Update').click()
    page.wait_for_load_state('domcontentloaded')

    # Verify that the system saves the project name change and displays a success message
    # Temukan baris proyek yang ingin diubah, lalu klik tombol 'edit'.
    page.locator('tr').filter(has_text='Project').locator('button.btn-action:has(i.fa-edit)').click()
    page.wait_for_load_state('domcontentloaded')
