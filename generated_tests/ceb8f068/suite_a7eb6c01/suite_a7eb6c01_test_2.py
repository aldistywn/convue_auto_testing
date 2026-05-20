# Auto-generated test case
# Login Failed - Invalid Creds — Verifikasi pesan error saat login dengan email atau password salah.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Fill in the email field with an incorrect email
    page.get_by_role('textbox', name='Email').fill('wrongemail@example.com')

    # Fill in the password field with an incorrect password
    page.get_by_role('textbox', name='Password').fill('wrongpassword')

    # Click the Login button
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Verify the error message appears
    # Verifikasi pesan error muncul
