# Auto-generated test case
# Update Project Location Success — Prekondisi: User berada di halaman 'Manage Projects'. Langkah 1: Klik tombol 'map marker alt' pada baris proyek. Langkah 2: Masukkan koordinat baru pada input 'Search Location (e.g. -7.342960, 112.763432)'. Langkah 3: Klik tombol 'Update'. Langkah 4: Klik tombol 'Confirm' untuk menyimpan perubahan. Hasil yang diharapkan: Lokasi proyek diperbarui dan posisi pin pada peta berubah sesuai koordinat baru.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Klik tombol 'map marker alt' pada baris proyek
    page.locator('button.btn-action:has(i.fa-map-marker-alt)').click()
    page.wait_for_load_state('domcontentloaded')

    # Masukkan koordinat baru pada input 'Search Location (e.g. -7.342960, 112.763432)'
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('-7.342960, 112.763432')

    # Klik tombol 'Update'
    page.get_by_role('button', name='Update').click()
    page.wait_for_load_state('domcontentloaded')

    # Klik tombol 'Confirm' untuk menyimpan perubahan
    page.get_by_role('button', name='Confirm').click()
    page.wait_for_load_state('domcontentloaded')

    # Lokasi proyek diperbarui dan posisi pin pada peta berubah sesuai koordinat baru
    # Hasil yang diharapkan: Lokasi proyek diperbarui dan posisi pin pada peta berubah sesuai koordinat baru
