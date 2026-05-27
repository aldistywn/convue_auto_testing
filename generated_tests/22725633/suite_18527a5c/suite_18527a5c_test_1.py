# Auto-generated test case
# Project Creation Success — Memastikan project baru dapat dibuat dengan mengisi nama dan lokasi secara valid
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Mengisi nama project secara valid
    page.get_by_role('textbox', name='Name').fill('Valid Project Name')

    # Mengisi lokasi project secara valid
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('-7.342960, 112.763432')
