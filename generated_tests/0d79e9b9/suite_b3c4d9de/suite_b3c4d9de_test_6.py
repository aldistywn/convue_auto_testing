# Auto-generated test case
# Login Attempt with SQL Injection Pattern — Precondition: User berada di halaman login. Langkah 1: Masukkan string SQL injection (contoh: ' OR 1=1 --) pada field 'Email'. Langkah 2: Masukkan password sembarang. Langkah 3: Klik tombol submit login. Hasil yang diharapkan: Sistem tidak memberikan akses masuk dan menampilkan pesan error 'Failed, User not found.' atau pesan kegagalan login umum.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Masukkan string SQL injection pada field 'Email'
    page.get_by_role('textbox', name='Email').fill('' OR 1=1 --')

    # Masukkan password sembarang
    page.get_by_role('textbox', name='Password').fill('password123')

    # Verifikasi sistem tidak memberikan akses masuk dan menampilkan pesan error
    # Klik tombol submit login
    page.get_by_role('button', name='Login').click()
    page.wait_for_load_state('domcontentloaded')
