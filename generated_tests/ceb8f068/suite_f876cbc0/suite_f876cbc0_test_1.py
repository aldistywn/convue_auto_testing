# Auto-generated test case
# Delete Aldi — Klik manage project lalu delete project Aldi
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik manage project
    page.get_by_role('link', name='Manage Projects').click()
    page.wait_for_load_state('domcontentloaded')

    # delete project Aldi
    page.locator('tr').filter(has_text='Aldi').locator('button.btn-action:has-text("delete")').click()
    page.wait_for_load_state('domcontentloaded')
