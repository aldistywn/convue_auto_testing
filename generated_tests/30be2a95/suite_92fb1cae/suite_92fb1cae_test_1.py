# Auto-generated test case
# login tanpa password — login dengan email setyawanaldy06@gmail.com dan password kosong
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # fill email with setyawanaldy06@gmail.com
    page.get_by_role('textbox', name='Email').fill('setyawanaldy06@gmail.com')

    # leave password empty
    page.get_by_role('textbox', name='Password').fill('test_value')

    # click login button
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')
