# Auto-generated test case
# Reset Password with Empty Email — Precondition: User berada di halaman Forgot Password. Langkah 1: Kosongkan field 'Email'. Langkah 2: Klik tombol 'Reset Password'. Langkah 3: Verifikasi validasi input. Hasil yang diharapkan: Muncul pesan error yang menyatakan bahwa email harus diisi sebelum melakukan submit.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Kosongkan field 'Email'
    page.get_by_role('textbox', name='Email').fill('test_value')

    # Klik tombol 'Reset Password'
    page.get_by_role('button', name='Reset Password').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi validasi input
