# Auto-generated test case
# Navigate to Project Detail — Memulai dari halaman Manage Projects, klik salah satu proyek untuk navigasi ke halaman detail proyek 20626. Pastikan URL berubah menjadi benar dan konten proyek yang dipilih tampil dengan tepat.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Klik Manage Projects di sidebar
    page.locator("a:nth-child(2) > .q-item__section i").first.click()
    page.wait_for_load_state('domcontentloaded')

    # Cari proyek 20626 menggunakan kolom search
    page.get_by_role('textbox', name='Search').fill('20626')

    # Klik salah satu proyek 20626
    page.locator('tr').filter(has_text='20626').locator('a:nth-child(2) > .q-item__section i').click()
    page.wait_for_load_state('domcontentloaded')

    # Pastikan URL berubah menjadi benar
    # Pastikan konten proyek yang dipilih tampil dengan tepat
