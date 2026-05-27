# Auto-generated test case
# Create Project — Memastikan user dapat membuat project baru melalui tombol Create setelah mengisi form Name dan Location.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20627")
    page.wait_for_load_state('networkidle')

    # Mengisi form Name
    page.get_by_role('textbox', name='Name').fill('New Project')

    # Mengisi form Location
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('Location Value')

    # Klik tombol Create
    page.get_by_role('button', name='Create').click()
    page.wait_for_load_state('domcontentloaded')
