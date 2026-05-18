# Auto-generated test case
# login — login dengen username aaaa dan password 12345
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/dashboard/0/1/standard")
    page.wait_for_load_state('networkidle')

    # Input username aaaa
    page.locator('input[name="username"]').fill('aaaa')

    # Input password 12345
    page.locator('input[name="password"]').fill('12345')

    # Klik tombol login
    page.locator('button[type="submit"]').click()
    page.wait_for_load_state('domcontentloaded')
