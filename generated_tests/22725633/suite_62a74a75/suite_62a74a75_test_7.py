# Auto-generated test case
# Button & Link Interaction — Test clicking various buttons and links on page
# Type: functional  Priority: medium

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20627")
    page.wait_for_load_state('networkidle')

    # Click Back
    page.get_by_role('button', name='Back').click()
    page.wait_for_load_state('domcontentloaded')

    # Click Create
    page.get_by_role('button', name='Create').click()
    page.wait_for_load_state('domcontentloaded')

    # Click chat
    page.locator('button.btn-action:has-text("chat")').click()
    page.wait_for_load_state('domcontentloaded')

    # Click align left
    page.locator('button.btn-action:has(i.fa-align-left)').click()
    page.wait_for_load_state('domcontentloaded')
