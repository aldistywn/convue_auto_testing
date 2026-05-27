# Auto-generated test case
# Successful Password Reset Request — Precondition: User berada di halaman Forgot Password. Langkah 1: Masukkan email yang terdaftar pada field 'Email'. Langkah 2: Klik tombol 'Reset Password'. Langkah 3: Tunggu respon dari sistem. Hasil yang diharapkan: Sistem menampilkan notifikasi sukses bahwa instruksi reset password telah dikirim ke email user.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Verify Failed, User not found. is visible
    expect(page.get_by_role('alert', name='Failed, User not found.')).to_be_visible()

    # Click Forgot Password?
    page.get_by_role('link', name='Forgot Password?').click()
    page.wait_for_load_state('domcontentloaded')

    # Fill Password
    page.get_by_role('textbox', name='Password').fill('test_Please input your Password')

    # Fill Email
    page.get_by_role('textbox', name='Email').fill('test_Please input your Email')

    # Fill Email
    page.get_by_role('textbox', name='Email').fill('test_Please input your Email')

    # Click Reset Password
    page.get_by_role('button', name='Reset Password').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for action to complete
