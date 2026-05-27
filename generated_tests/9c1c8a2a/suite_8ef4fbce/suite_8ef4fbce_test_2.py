# Auto-generated test case
# Login with Invalid Password — Kondisi awal: User berada di halaman login. Langkah 1: Masukkan email terdaftar ke dalam field 'Email'. Langkah 2: Masukkan password yang salah ke dalam field 'Password'. Langkah 3: Klik tombol 'Login'. Hasil yang diharapkan: Sistem menampilkan pesan alert 'Failed, Username and password not valid.' dan user tetap berada di halaman login.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Masukkan email terdaftar ke dalam field 'Email'
    page.get_by_role('textbox', name='Email').fill('registered_email@example.com')

    # Masukkan password yang salah ke dalam field 'Password'
    page.get_by_role('textbox', name='Password').fill('wrongpassword123')

    # Klik tombol 'Login'
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Sistem menampilkan pesan alert 'Failed, Username and password not valid.'
