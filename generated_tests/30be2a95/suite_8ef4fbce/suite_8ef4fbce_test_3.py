# Auto-generated test case
# Invalid Credentials Login — Verifikasi sistem menolak login dengan kombinasi email atau password yang salah.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Input email yang salah
    page.get_by_role('textbox', name='Email').fill('wrongemail@example.com')

    # Input password yang salah
    page.get_by_role('textbox', name='Password').fill('wrongpassword')

    # Klik tombol Login
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi sistem menolak login
    # Verifikasi sistem menolak login dengan kombinasi email atau password yang salah
