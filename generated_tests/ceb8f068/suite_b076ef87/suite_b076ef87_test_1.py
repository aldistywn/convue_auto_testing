# Auto-generated test case
# login — login dengen username aaaa, password 12345
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # fill username aaaa
    page.get_by_role('textbox', name='Email').fill('aaaa')

    # fill password 12345
    page.get_by_role('textbox', name='Password').fill('12345')

    # click login button
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')
