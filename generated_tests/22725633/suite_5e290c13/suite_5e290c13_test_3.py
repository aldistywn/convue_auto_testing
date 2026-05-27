# Auto-generated test case
# Project Search — Menguji fungsi pencarian project menggunakan input Search untuk memfilter daftar project.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20627")
    page.wait_for_load_state('networkidle')

    # Mengisi input Search untuk memfilter daftar project
    page.get_by_role('textbox', name='Search').fill('project name')
