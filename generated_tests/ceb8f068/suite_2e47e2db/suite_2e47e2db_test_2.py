# Auto-generated test case
# Search Project — Menguji fungsi pencarian project menggunakan input search untuk memastikan hasil yang relevan muncul.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Mengisi input search dengan nama project
    page.get_by_role('textbox', name='Search').fill('Project Name')

    # Klik tombol search
    page.locator('button.btn-action:has(i.fa-search)').click()
    page.wait_for_load_state('domcontentloaded')

    # Memastikan hasil yang relevan muncul
