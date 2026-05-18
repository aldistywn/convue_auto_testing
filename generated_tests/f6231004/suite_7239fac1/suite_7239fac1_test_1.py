# Auto-generated test case
# edit password — klik menu view profile, isi current password dengan ayudya12 dan new password dengan 12345 lalu klik tombol change dan verifikasi pesan berhasil muncul
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/account/change_profile")
    page.wait_for_load_state('networkidle')

    # klik menu view profile
    page.get_by_role('link', name='View Profile').click()
    page.wait_for_load_state('domcontentloaded')

    # isi current password dengan ayudya12
    page.get_by_role('textbox', name='Current Password').fill('ayudya12')

    # isi new password dengan 12345
    page.get_by_role('textbox', name='New Password').fill('12345')

    # klik tombol change
    page.get_by_role('button', name='Change').click()
    page.wait_for_load_state('domcontentloaded')

    # verifikasi pesan berhasil muncul
