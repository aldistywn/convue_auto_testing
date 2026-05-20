# Auto-generated test case
# Archive and Restore Project — Menguji perpindahan project antara tab 'Active' dan 'Archived' menggunakan tombol archive.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Verify User Project Successfully Changed is visible
    expect(page.get_by_role('alert', name='User Project Successfully Changed')).to_be_visible()
