# Auto-generated test case
# Create Project — Menguji fungsi tombol Create untuk membuat project baru melalui form submit.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # klik tombol Create
    page.get_by_role('button', name='Create').click()
    page.wait_for_load_state('domcontentloaded')
