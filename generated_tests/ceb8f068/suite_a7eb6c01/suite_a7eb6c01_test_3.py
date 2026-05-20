# Auto-generated test case
# Forgot Password Flow — Memastikan link Forgot Password mengarahkan pengguna ke halaman pemulihan.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik link Forgot Password?
    page.get_by_role('link', name='Forgot Password?').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi pengguna diarahkan ke halaman pemulihan
