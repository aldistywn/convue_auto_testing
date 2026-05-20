# Auto-generated test case
# Edit Project Details — Memastikan tombol edit dapat mengubah informasi project dan memicu notifikasi 'User Project Successfully Changed'.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Klik tombol edit pada project Aldi
    page.locator('tr').filter(has_text='Aldi').locator('button.btn-action:has-text("edit")').click()
    page.wait_for_load_state('domcontentloaded')

    # Mengubah informasi nama project
    page.get_by_role('textbox', name='Name').fill('Informasi Project Baru')

    # Verifikasi muncul notifikasi User Project Successfully Changed
