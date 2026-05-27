# Auto-generated test case
# Reset Password with Unregistered Email — Precondition: User berada di halaman Forgot Password. Langkah 1: Masukkan alamat email yang tidak terdaftar dalam sistem pada field 'Email'. Langkah 2: Klik tombol 'Reset Password'. Langkah 3: Amati pesan error yang muncul. Hasil yang diharapkan: Sistem menampilkan pesan 'Failed, User not found.' dan tidak mengirimkan email reset.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Click Forgot Password?
    page.get_by_role('link', name='Forgot Password?').click()
    page.wait_for_load_state('domcontentloaded')

    # Fill Password
    page.get_by_role('textbox', name='Password').fill('test_Please input your Password')

    # Fill Email
    page.get_by_role('textbox', name='Email').fill('test_Please input your Email')

    # Fill Email
    page.get_by_role('textbox', name='Email').fill('test_Please input your Email')

    # Verify Failed, User not found. is visible
    expect(page.get_by_role('alert', name='Failed, User not found.')).to_be_visible()
