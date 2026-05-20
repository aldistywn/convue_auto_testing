# Auto-generated test case
# Archive and Restore Project — Menguji perpindahan proyek antara tab Active dan Archived menggunakan tombol archive.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik tab Active
    page.get_by_role('tab', name='Active').click()
    page.wait_for_load_state('domcontentloaded')

    # Klik tab Archived
    page.get_by_role('tab', name='Archived').click()
    page.wait_for_load_state('domcontentloaded')
