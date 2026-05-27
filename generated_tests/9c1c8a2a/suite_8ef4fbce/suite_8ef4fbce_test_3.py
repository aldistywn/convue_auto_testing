# Auto-generated test case
# Login with Unregistered Email — Kondisi awal: User berada di halaman login. Langkah 1: Masukkan email yang tidak terdaftar ke dalam field 'Email'. Langkah 2: Masukkan password sembarang ke dalam field 'Password'. Langkah 3: Klik tombol 'Login'. Hasil yang diharapkan: Sistem menampilkan pesan alert 'Failed, Username and password not valid.' dan akses ke dashboard ditolak.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Masukkan email yang tidak terdaftar ke dalam field 'Email'
    page.get_by_role('textbox', name='Email').fill('unregistered@email.com')

    # Masukkan password sembarang ke dalam field 'Password'
    page.get_by_role('textbox', name='Password').fill('randompassword123')

    # Klik tombol 'Login'
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Sistem menampilkan pesan alert 'Failed, Username and password not valid.'
