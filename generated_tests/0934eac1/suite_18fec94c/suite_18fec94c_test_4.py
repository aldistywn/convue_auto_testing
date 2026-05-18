# Auto-generated test case
# Button & Link Interaction — Test clicking various buttons and links on page
# Type: functional  Priority: medium

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/dashboard/0/1/standard")
    page.wait_for_load_state('networkidle')

    # Click Standard Layout
    page.get_by_role('button', name='Standard Layout').click()
    page.wait_for_load_state('domcontentloaded')

    # Click chat
    page.locator('button.btn-action:has-text("chat")').click()
    page.wait_for_load_state('domcontentloaded')

    # Click align left
    page.locator('button.btn-action:has(i.fa-align-left)').click()
    page.wait_for_load_state('domcontentloaded')

    # Click 2.79 GB
    page.get_by_role('link', name='2.79 GB').click()
    page.wait_for_load_state('domcontentloaded')
