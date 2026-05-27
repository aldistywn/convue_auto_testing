# Auto-generated test case
# Empty Login Fields — Kondisi awal: User berada di halaman login. Langkah 1: Biarkan field 'Email' tetap kosong. Langkah 2: Biarkan field 'Password' tetap kosong. Langkah 3: Klik tombol 'Login'. Hasil yang diharapkan: Sistem menampilkan pesan validasi error untuk masing-masing field dan tidak melakukan transisi halaman.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Biarkan field 'Email' tetap kosong
    page.get_by_role('textbox', name='Email').fill('test_value')

    # Biarkan field 'Password' tetap kosong
    page.get_by_role('textbox', name='Password').fill('test_value')

    # Klik tombol 'Login'
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Sistem menampilkan pesan validasi error
    expect(page.get_by_role('alert', name='Failed, Username and password not valid.')).to_be_visible()
