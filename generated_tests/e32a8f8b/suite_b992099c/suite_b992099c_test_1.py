# Auto-generated test case
# View User FTP — klik icon fa-gear, klik manage project lalu tekan View User FTP milik aldi
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20622")
    page.wait_for_load_state('networkidle')

    # klik icon fa-gear
    page.locator('i.fa-gear').click()
    page.wait_for_load_state('domcontentloaded')

    # klik manage project
    page.get_by_role('link', name='Manage Projects').click()
    page.wait_for_load_state('domcontentloaded')

    # tekan View User FTP milik aldi
    page.locator('tr').filter(has_text='aldi').locator('button.btn-action:has(i.fa-ftp)').click()
    page.wait_for_load_state('domcontentloaded')
