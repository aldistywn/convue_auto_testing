# Auto-generated test case
# Project Name Search — Memasukkan kata kunci pada input 'Search' untuk mencari proyek tertentu. Pastikan daftar proyek terfilter secara dinamis sesuai dengan nama yang dicari.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Memasukkan kata kunci pada input 'Search' untuk mencari proyek tertentu
    page.get_by_role('textbox', name='Search').fill('proyek tertentu')

    # Pastikan daftar proyek terfilter secara dinamis sesuai dengan nama yang dicari
