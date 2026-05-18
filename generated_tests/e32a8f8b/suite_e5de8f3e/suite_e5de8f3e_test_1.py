# Auto-generated test case
# set workday project — klik icon fa-gear, klik manage project lalu tekan set workday milik dika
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
    page.locator('getByRole("link", { name: "Manage Projects" })').click()
    page.wait_for_load_state('domcontentloaded')

    # tekan set workday milik dika
    page.locator('tr').filter(has_text='Dika').locator('button.btn-action:has(i.fa-calendar)').click()
    page.wait_for_load_state('domcontentloaded')
