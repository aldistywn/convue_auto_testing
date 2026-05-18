# Auto-generated test case
# open user ftp — klik manage project lalu tekan user FTP untuk project milik aldi
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20577")
    page.wait_for_load_state('networkidle')

    # klik manage project
    page.get_by_role('link', name='Manage Projects').click()
    page.wait_for_load_state('domcontentloaded')

    # tekan user FTP untuk project milik aldi
    page.locator('tr').filter(has_text='aldi').locator('button.btn-action:has(i.fa-copy)').click()
    page.wait_for_load_state('domcontentloaded')
