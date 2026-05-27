# Auto-generated test case
# Navigation from Home to Login — Precondition: User berada di landing page https://stagging.convue.com/. Langkah 1: Cari elemen link 'Login'. Langkah 2: Klik link 'Login'. Langkah 3: Verifikasi URL berubah menjadi halaman login. Hasil yang diharapkan: User berpindah halaman dengan lancar dan form login muncul sepenuhnya.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Klik link 'Login'
    page.get_by_role('link', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi URL berubah menjadi halaman login
    # Verifikasi URL berubah menjadi halaman login dan form login muncul
