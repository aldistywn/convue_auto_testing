# Auto-generated test case
# Set Project Members — Menguji penambahan atau pengaturan anggota project melalui tombol users.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Verify User Project Successfully Changed is visible
    expect(page.get_by_role('alert', name='User Project Successfully Changed')).to_be_visible()
