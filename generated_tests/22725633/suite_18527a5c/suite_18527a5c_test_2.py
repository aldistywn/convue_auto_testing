# Auto-generated test case
# Duplicate Project Name — Verifikasi munculnya notifikasi 'Name already exist' saat membuat project dengan nama yang sama
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Mengisi nama project yang sudah ada
    page.get_by_role('textbox', name='Name').fill('Existing Project Name')

    # Verifikasi munculnya notifikasi 'Name already exist'
