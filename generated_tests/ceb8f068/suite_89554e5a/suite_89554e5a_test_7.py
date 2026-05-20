# Auto-generated test case
# Upload Data File — Menguji fungsi upload data file menggunakan tombol upload.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik tombol upload untuk mengunggah data file
    page.locator('button.btn-action:has(i.fa-upload)').click()
    page.wait_for_load_state('domcontentloaded')
