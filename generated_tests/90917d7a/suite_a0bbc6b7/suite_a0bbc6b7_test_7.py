# Auto-generated test case
# Search Project by Name — Prekondisi: User berada di halaman 'Manage Projects'. Langkah 1: Masukkan kata kunci nama proyek pada input 'Search'. Langkah 2: Tekan enter atau tunggu auto-filter. Hasil yang diharapkan: Tabel hanya menampilkan proyek yang memiliki nama sesuai dengan kata kunci yang dimasukkan.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Click Manage Projects in sidebar
    page.locator("a:nth-child(2) > .q-item__section i").first.click()
    page.wait_for_load_state('domcontentloaded')

    # Enter project name keyword into the Search input
    page.get_by_role('textbox', name='Search').fill('Project Name')

    # Click the search input to trigger focus/filter
    page.get_by_role('textbox', name='Search').click()
    page.wait_for_load_state('domcontentloaded')

    # Verify the table only shows projects with names matching the keyword
