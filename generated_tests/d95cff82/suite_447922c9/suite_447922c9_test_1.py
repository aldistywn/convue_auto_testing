# Auto-generated test case
# Successful Login Flow — Kondisi awal: User berada di halaman https://stagging.convue.com/. Langkah 1: Masukkan email valid ke dalam [INPUT] 'Email'. Langkah 2: Masukkan password valid ke dalam [INPUT] 'Password'. Langkah 3: Klik tombol [form_submit][BUTTON] 'Login'. Hasil yang diharapkan: Sistem melakukan autentikasi dan mengarahkan user menuju halaman dashboard dengan sukses.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Masukkan email valid ke dalam [INPUT] 'Email'
    page.get_by_role('textbox', name='Email').fill('valid@email.com')

    # Masukkan password valid ke dalam [INPUT] 'Password'
    page.get_by_role('textbox', name='Password').fill('validpassword123')

    # Klik tombol [form_submit][BUTTON] 'Login'
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')

    # Hasil yang diharapkan: Sistem melakukan autentikasi dan mengarahkan user menuju halaman dashboard dengan sukses
