# Auto-generated test case
# Forgot Password Navigation — Precondition: User berada di halaman login. Langkah 1: Cari dan klik link 'Forgot Password?'. Langkah 2: Pastikan halaman berpindah ke form reset password. Langkah 3: Verifikasi keberadaan field 'Email' untuk proses reset. Hasil yang diharapkan: User berhasil diarahkan ke halaman reset password dan tombol 'Reset Password' terlihat di layar.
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

    # Click Reset Password
    page.get_by_role('button', name='Reset Password').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for action to complete
    # Fill Email
    page.get_by_role('textbox', name='Email').fill('test_Please input your Email')

    # Fill Email
    page.get_by_role('textbox', name='Email').fill('test_Please input your Email')

    # Verify expected result
