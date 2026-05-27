# Auto-generated test case
# Copy Project Success — Prekondisi: User berada di halaman 'Manage Projects'. Langkah 1: Klik tombol 'copy' pada baris proyek tertentu. Langkah 2: Masukkan nama baru pada input 'Name' di halaman copy. Langkah 3: Klik tombol 'Create'. Langkah 4: Klik tombol 'Confirm' untuk memvalidasi proses copy. Hasil yang diharapkan: Proyek duplikat berhasil dibuat dengan nama baru namun memiliki data yang sama dengan proyek asal.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Klik tombol 'copy' pada baris proyek tertentu
    page.locator('tr').filter(has_text='Project').locator('button.btn-action:has(i.fa-copy)').click()
    page.wait_for_load_state('domcontentloaded')

    # Masukkan nama baru pada input 'Name' di halaman copy
    page.get_by_role('textbox', name='Name').fill('Project Baru')

    # Klik tombol 'Create'
    page.get_by_role('button', name='Create').click()
    page.wait_for_load_state('domcontentloaded')

    # Klik tombol 'Confirm' untuk memvalidasi proses copy
    page.get_by_role('button', name='Confirm').click()
    page.wait_for_load_state('domcontentloaded')

    # Hasil yang diharapkan: Proyek duplikat berhasil dibuat dengan nama baru namun memiliki data yang sama dengan proyek asal
    # Hasil yang diharapkan: Proyek duplikat berhasil dibuat dengan nama baru namun memiliki data yang sama dengan proyek asal
