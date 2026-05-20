# Auto-generated test case
# SQL Injection Attempt — Verifikasi keamanan input email dan password terhadap percobaan SQL injection.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Input SQL injection payload ke field Email
    page.get_by_role('textbox', name='Email').fill('' OR '1'='1')

    # Input SQL injection payload ke field Password
    page.get_by_role('textbox', name='Password').fill('' OR '1'='1')

    # Verifikasi keamanan sistem terhadap percobaan SQL injection
