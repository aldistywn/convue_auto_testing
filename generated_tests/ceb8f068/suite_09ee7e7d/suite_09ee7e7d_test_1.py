# Auto-generated test case
# Delete Dika Project — Klik icon fa-gear, klik manage project lalu tekan delete untuk project milik dika
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik icon fa-gear
    page.locator("a:nth-child(2) > .q-item__section i").first.click()
    page.wait_for_load_state('domcontentloaded')

    # klik manage project
    page.get_by_role('link', name='Manage Projects').click()
    page.wait_for_load_state('domcontentloaded')

    # tekan delete untuk project milik dika
    page.locator('tr').filter(has_text='Dika').locator('button.btn-action:has-text("delete")').click()
    page.wait_for_load_state('domcontentloaded')
