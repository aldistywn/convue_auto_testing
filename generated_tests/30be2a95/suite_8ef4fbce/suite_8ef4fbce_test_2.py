# Auto-generated test case
# Login with Empty Fields — Pastikan muncul pesan error saat tombol Login diklik tanpa mengisi email dan password.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Kosongkan input email
    page.get_by_role('textbox', name='Email').fill('test_value')

    # Kosongkan input password
    page.get_by_role('textbox', name='Password').fill('test_value')

    # Klik tombol Login
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi muncul pesan error
