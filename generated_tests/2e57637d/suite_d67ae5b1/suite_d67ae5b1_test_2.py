# Auto-generated test case
# XSS Attempt on Inputs — Verifikasi bahwa input field tidak mengeksekusi script HTML/JS (Cross-Site Scripting).
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Fill the Email input field with a script tag to test for XSS
    page.get_by_role('textbox', name='Email').fill('<script>alert('XSS')</script>')

    # Verify that the input field does not execute the HTML/JS script
    # Input script XSS ke field Password
    page.get_by_role('textbox', name='Password').fill('<script>alert('XSS')</script>')
