# Auto-generated test case
# Link Interaction Chain — Test clicking multiple links sequentially
# Type: functional  Priority: medium

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/dashboard/0/1/standard")
    page.wait_for_load_state('networkidle')

    # Click link: 2.79 GB
    page.get_by_role('link', name='2.79 GB').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for page to load
    # Click link: envelope
    page.locator('button.btn-action:has(i.fa-envelope)').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for page to load
    # Click link: comments
    page.locator('button.btn-action:has(i.fa-comments)').click()
    page.wait_for_load_state('domcontentloaded')

    # Wait for page to load
