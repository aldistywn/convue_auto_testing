# Auto-generated test case
# edit phone number — klik menu view profile, ganti phone number menjadi 081234567890 lalu klik tombol Update dan verifikasi pesan alert muncul
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/account/change_profile")
    page.wait_for_load_state('networkidle')

    # Navigate to user via sidebar
    page.locator('div:nth-child(5) > .q-item__section').click()
    page.wait_for_load_state('domcontentloaded')

    # klik menu view profile
    page.get_by_role('link', name='View Profile').click()
    page.wait_for_load_state('domcontentloaded')

    # ganti phone number menjadi 081234567890
    page.get_by_role('textbox', name='Phone Number').fill('081234567890')

    # klik tombol Update
    page.get_by_role('button', name='Update').click()
    page.wait_for_load_state('domcontentloaded')

    # verifikasi pesan alert muncul
