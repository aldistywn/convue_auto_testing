# Auto-generated test case
# Create Project Flow — Menguji pembuatan proyek baru menggunakan tombol Create dan pengisian form yang tersedia.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik tombol Create untuk membuat proyek baru
    page.get_by_role('button', name='Create').click()
    page.wait_for_load_state('domcontentloaded')

    # Mengisi nama proyek pada form yang tersedia
    page.get_by_role('textbox', name='Name').fill('New Project')

    # Mengisi lokasi proyek pada form yang tersedia
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('-7.342960, 112.763432')
