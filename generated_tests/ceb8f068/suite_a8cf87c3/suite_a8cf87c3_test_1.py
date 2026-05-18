# Auto-generated test case
# test fix — hapus dika, edit aldi, upload ftp untuk aldi
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # hapus dika
    page.locator('tr').filter(has_text='dika').locator('button.btn-action:has(i.fa-trash)').click()
    page.wait_for_load_state('domcontentloaded')

    # edit aldi
    page.locator('tr').filter(has_text='aldi').locator('button.btn-action:has(i.fa-edit)').click()
    page.wait_for_load_state('domcontentloaded')

    # upload ftp untuk aldi
    page.locator('tr').filter(has_text='aldi').locator('button.btn-action:has(i.fa-upload)').click()
    page.wait_for_load_state('domcontentloaded')
