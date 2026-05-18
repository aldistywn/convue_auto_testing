# Auto-generated test case
# edit name — klik menu view profile, ganti first name menjadi Aldi, last name menjadi Mahendra lalu klik tombol Update dan verifikasi pesan berhasil muncul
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

    # ganti first name menjadi Aldi
    page.get_by_role('textbox', name='First Name').fill('Aldi')

    # ganti last name menjadi Mahendra
    page.get_by_role('textbox', name='Last Name').fill('Mahendra')

    # klik tombol Update
    page.get_by_role('button', name='Update').click()
    page.wait_for_load_state('domcontentloaded')

    # verifikasi pesan berhasil muncul
    expect(page.locator('text=Successfully Updated')).to_be_visible()
