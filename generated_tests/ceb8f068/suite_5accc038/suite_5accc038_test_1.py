# Auto-generated test case
# set workday — Klik icon settings pada sidebar, klik manage project lalu tekan set workday untuk project milik aldi
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik icon settings pada sidebar
    page.locator('locator("a:nth-child(2) > .q-item__section i").first').click()
    page.wait_for_load_state('domcontentloaded')

    # klik manage project
    page.get_by_role('link', name='Manage Projects').click()
    page.wait_for_load_state('domcontentloaded')

    # tekan set workday untuk project milik aldi
    page.locator('tr').filter(has_text='aldi').locator('button.btn-action:has(i.fa-calendar)').click()
    page.wait_for_load_state('domcontentloaded')
