# Auto-generated test case
# edit name — Ubah profile: ganti first name menjadi John, last name menjadi Doe, lalu klik tombol Save dan verifikasi data tersimpan
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/account/change_profile")
    page.wait_for_load_state('networkidle')

    # Navigate to user via sidebar
    page.locator('div:nth-child(5) > .q-item__section').click()
    page.wait_for_load_state('domcontentloaded')

    # ganti first name menjadi John
    page.get_by_role('textbox', name='First Name').fill('John')

    # ganti last name menjadi Doe
    page.get_by_role('textbox', name='Last Name').fill('Doe')

    # klik tombol Save
    page.locator('text=Save').click()
    page.wait_for_load_state('domcontentloaded')

    # verifikasi data tersimpan
