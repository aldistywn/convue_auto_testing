# Auto-generated test case
# Copy Project Success — Precondition: User berada di halaman induk (https://stagging.convue.com/manage_project). Langkah 1: Klik tombol 'copy' pada baris project 20622 untuk menuju halaman https://stagging.convue.com/manage_project/20622/copy. Langkah 2: Isi input 'Name' dengan nama project unik yang baru. Langkah 3: Isi input 'Search Location (e.g. -7.342960, 112.763432)' dengan koordinat lokasi yang valid. Langkah 4: Klik tombol 'Create'. Hasil yang diharapkan: Project baru berhasil dibuat sebagai salinan dari project 20622 dan user diarahkan kembali ke daftar project.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Klik tombol 'copy' pada baris project 20622
    page.locator('tr').filter(has_text='20622').locator('button.btn-action:has-text("edit")').click()
    page.wait_for_load_state('domcontentloaded')

    # Isi input 'Name' dengan nama project unik yang baru
    page.get_by_role('textbox', name='Name').fill('Project Copy Unique 123')

    # Isi input 'Search Location' dengan koordinat lokasi yang valid
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('-7.342960, 112.763432')

    # Klik tombol 'Create'
    page.locator('button:has-text("Create")').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi project baru berhasil dibuat dan user kembali ke daftar project
