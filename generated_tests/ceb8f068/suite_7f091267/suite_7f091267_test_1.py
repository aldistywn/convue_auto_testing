# Auto-generated test case
# open view user ftp — klik icon fa-gear pada sidebar, klik manage project lalu tekan view user FTP untuk project milik dika
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # klik icon fa-gear pada sidebar
    page.locator('locator("a:nth-child(2) > .q-item__section i").first').click()
    page.wait_for_load_state('domcontentloaded')

    # klik manage project
    page.get_by_role('link', name='Manage Projects').click()
    page.wait_for_load_state('domcontentloaded')

    # tekan view user FTP untuk project milik dika
    page.locator('tr').filter(has_text='dika').locator('button.btn-action:has(i.fa-ftp)').click()
    page.wait_for_load_state('domcontentloaded')
