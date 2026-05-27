# Auto-generated test case
# Archive Project Success — Prekondisi: User berada di halaman 'Manage Projects'. Langkah 1: Temukan baris proyek aktif, lalu klik tombol 'archive'. Langkah 2: Klik tombol 'Confirm' pada popup konfirmasi arsip. Langkah 3: Klik tab 'Archived'. Hasil yang diharapkan: Proyek yang diarsipkan berpindah dari tab 'Active' ke tab 'Archived'.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Klik tombol archive pada baris proyek aktif
    page.locator('tr').filter(has_text='Active').locator('button.btn-action:has(i.fa-archive)').click()
    page.wait_for_load_state('domcontentloaded')

    # Klik tombol Confirm pada popup konfirmasi arsip
    page.get_by_role('button', name='Confirm').click()
    page.wait_for_load_state('domcontentloaded')

    # Klik tab Archived
    page.locator('div:has-text("Archived")').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi proyek yang diarsipkan muncul di tab Archived
    # Klik tab 'Archived'
    page.get_by_role('tab', name='Archived').click()
    page.wait_for_load_state('domcontentloaded')

    # Hasil yang diharapkan: Proyek yang diarsipkan berpindah dari tab 'Active' ke tab 'Archived'
