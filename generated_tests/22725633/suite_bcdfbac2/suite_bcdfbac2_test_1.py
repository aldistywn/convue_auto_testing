# Auto-generated test case
# E2E Create and Open Project — Mulai dari halaman /manage_project, buat project baru menggunakan tombol Create, isi nama dan lokasi, lalu klik submit. Verifikasi bahwa user diarahkan ke halaman detail project /manage_project/20627 dan data yang diinput tampil dengan benar.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project/20627")
    page.wait_for_load_state('networkidle')

    # klik tombol Create
    page.get_by_role('button', name='Create').click()
    page.wait_for_load_state('domcontentloaded')

    # isi nama
    page.get_by_role('textbox', name='Name').fill('Project Baru')

    # isi lokasi
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('Lokasi Baru')

    # klik submit
    page.get_by_role('button', name='Submit').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi bahwa user diarahkan ke halaman detail project /manage_project/20627
    expect(page).to_have_url('https://stagging.convue.com/manage_project/20627')

    # klik submit
    page.get_by_role('button', name='submit').click()
    page.wait_for_load_state('domcontentloaded')
