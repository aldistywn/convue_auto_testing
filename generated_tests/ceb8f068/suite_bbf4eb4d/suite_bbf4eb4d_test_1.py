# Auto-generated test case
# set member project — klik icon fa-gear, klik manage project lalu tekan set member(s) untuk project milik aldi
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # klik icon fa-gear
    page.locator('locator("a:nth-child(2) > .q-item__section i").first').click()
    page.wait_for_load_state('domcontentloaded')

    # klik manage project
    page.locator('a.q-item:has-text('Manage Projects')').click()
    page.wait_for_load_state('domcontentloaded')

    # tekan set member(s) untuk project milik aldi
    page.locator('tr').filter(has_text='aldi').locator('button.btn-action:has(i.fa-users)').click()
    page.wait_for_load_state('domcontentloaded')
