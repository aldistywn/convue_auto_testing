# Auto-generated test case
# Navigation — Test clicking navigation links
# Type: functional  Priority: medium

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20627")
    page.wait_for_load_state('networkidle')

    # Click link: 3.86 GB
    page.get_by_role('link', name='3.86 GB').click()
    page.wait_for_load_state('domcontentloaded')
