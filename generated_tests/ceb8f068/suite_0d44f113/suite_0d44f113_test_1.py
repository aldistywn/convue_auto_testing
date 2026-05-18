# Auto-generated test case
# copy project — klik icon fa-gear, klik manage project lalu tekan copy untuk project milik aldi
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # klik icon fa-gear
    page.locator('i.fa-gear').click()
    page.wait_for_load_state('domcontentloaded')

    # klik manage project
    page.locator('a.q-item:has-text('Manage Projects')').click()
    page.wait_for_load_state('domcontentloaded')

    # tekan copy untuk project milik aldi
    page.locator('tr').filter(has_text='aldi').locator('button.btn-action:has(i.fa-copy)').click()
    page.wait_for_load_state('domcontentloaded')
