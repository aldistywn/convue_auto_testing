# Auto-generated test case
# Redirect from Dashboard when Unauthenticated — Kondisi awal: User belum login. Langkah 1: Masukkan URL https://stagging.convue.com/dashboard/ secara langsung di browser. Langkah 2: Tekan Enter. Hasil yang diharapkan: Sistem mendeteksi user belum terautentikasi dan mengalihkan user kembali ke halaman Login.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/")
    page.wait_for_load_state('networkidle')

    # Masukkan URL https://stagging.convue.com/dashboard/ secara langsung di browser
    page.locator('addressbar').fill('https://stagging.convue.com/dashboard/')

    # Tekan Enter
    page.keyboard.press('Enter').click()
    page.wait_for_load_state('domcontentloaded')

    # Sistem mendeteksi user belum terautentikasi dan mengalihkan user kembali ke halaman Login
    # Masukkan URL https://stagging.convue.com/dashboard/ secara langsung di browser
    page.goto('https://stagging.convue.com/dashboard/').fill('test_value')

    # Sistem mendeteksi user belum terautentikasi dan mengalihkan user kembali ke halaman Login
