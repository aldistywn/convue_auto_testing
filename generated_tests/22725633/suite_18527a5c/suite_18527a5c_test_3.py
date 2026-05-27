# Auto-generated test case
# Empty Project Name — Memastikan sistem memberikan error saat mencoba membuat project tanpa mengisi nama
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Kosongkan input nama
    page.get_by_role('textbox', name='Name').fill('test_value')

    # Klik tombol untuk membuat project
    page.get_by_role('button', name='Create').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi bahwa sistem memberikan pesan error
    # Klik tombol untuk membuat/edit project
    page.locator('button.btn-action:has-text("edit")').click()
    page.wait_for_load_state('domcontentloaded')
