# Auto-generated test case
# Successful Login — Kondisi awal: User berada di halaman login. Langkah 1: Masukkan email valid ke dalam field 'Email'. Langkah 2: Masukkan password valid ke dalam field 'Password'. Langkah 3: Klik tombol 'Login'. Hasil yang diharapkan: Sistem melakukan otentikasi dan mengarahkan user ke dashboard_page dengan sukses.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Masukkan email valid ke dalam field 'Email'
    page.get_by_role('textbox', name='Email').fill('valid@email.com')

    # Masukkan password valid ke dalam field 'Password'
    page.get_by_role('textbox', name='Password').fill('validpassword')

    # Klik tombol 'Login'
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Sistem melakukan otentikasi dan mengarahkan user ke dashboard_page dengan sukses
