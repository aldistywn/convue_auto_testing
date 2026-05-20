# Auto-generated test case
# set location — klik icon fa-gear pada sidebar, klik manage project, tekan Set Location untuk project milik dika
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
    page.locator("a.q-item:has-text('Manage Projects')").click()
    page.wait_for_load_state('domcontentloaded')

    # tekan Set Location untuk project milik dika
    page.locator('tr').filter(has_text='dika').locator('button.btn-action:has(i.fa-map-marker)').click()
    page.wait_for_load_state('domcontentloaded')
