# Auto-generated test case
# Navigation — Test clicking navigation links
# Type: functional  Priority: medium

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/dashboard/0/1/standard")
    page.wait_for_load_state('networkidle')

    # Click link: 2.79 GB
    page.get_by_role('link', name='2.79 GB').click()
    page.wait_for_load_state('domcontentloaded')
