# Auto-generated test case
# Create New Project — Verifikasi pembuatan project baru melalui tombol Create dan pengisian form yang tersedia.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Klik tombol Create
    page.get_by_role('button', name='Create').click()
    page.wait_for_load_state('domcontentloaded')

    # Isi field Name
    page.get_by_role('textbox', name='Name').fill('Project Baru')

    # Isi field Search Location
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('-7.342960, 112.763432')

    # Verifikasi pembuatan project berhasil
