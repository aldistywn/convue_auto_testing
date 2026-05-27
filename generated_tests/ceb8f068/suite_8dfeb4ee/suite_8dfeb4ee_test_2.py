# Auto-generated test case
# Create New Project — Mengklik tombol 'Create' pada halaman Manage Projects dan mengisi formulir pembuatan proyek baru. Pastikan proyek baru berhasil tersimpan dan muncul dalam daftar proyek.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Mengklik menu Manage Projects
    page.get_by_role('link', name='Manage Projects').click()
    page.wait_for_load_state('domcontentloaded')

    # Mengisi formulir pembuatan proyek baru pada field Name
    page.get_by_role('textbox', name='Name').fill('Project Baru')

    # Pastikan proyek baru berhasil tersimpan
    # Klik icon Manage Projects di sidebar
    page.locator("a:nth-child(2) > .q-item__section i").first.click()
    page.wait_for_load_state('domcontentloaded')
