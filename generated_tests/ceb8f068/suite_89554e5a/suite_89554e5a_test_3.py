# Auto-generated test case
# Search Project by Name — Menguji fitur pencarian project menggunakan input field Name.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Fill the Name input field to search for a project
    page.get_by_role('textbox', name='Name').fill('Project Name')
