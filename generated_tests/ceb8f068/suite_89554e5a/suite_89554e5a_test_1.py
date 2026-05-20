# Auto-generated test case
# Smoke Test Project Page — Memastikan halaman manage project terbuka dengan benar dan elemen utama terlihat.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20626")
    page.wait_for_load_state('networkidle')

    # Klik menu Manage Projects
    page.get_by_role('link', name='Manage Projects').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi elemen utama halaman Manage Projects terlihat
