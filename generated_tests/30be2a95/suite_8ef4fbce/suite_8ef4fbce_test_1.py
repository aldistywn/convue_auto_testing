# Auto-generated test case
# Successful Login — Verifikasi pengguna dapat login dengan email dan password yang valid.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Isi email yang valid
    page.get_by_role('textbox', name='Email').fill('valid_email@example.com')

    # Isi password yang valid
    page.get_by_role('textbox', name='Password').fill('valid_password')

    # Klik tombol Login
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi pengguna berhasil login
