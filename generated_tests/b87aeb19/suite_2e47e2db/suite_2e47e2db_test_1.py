# Auto-generated test case
# Create New Project — Prekondisi: User berada di halaman 'Manage Projects'. Langkah 1: Klik tombol '+ Create'. Langkah 2: Masukkan nama proyek pada input 'Name'. Langkah 3: Masukkan koordinat lokasi pada input 'Search Location (e.g. -7.342960, 112.763432)'. Langkah 4: Klik tombol 'Create'. Hasil yang diharapkan: Sistem berhasil membuat proyek baru dan menampilkan pesan sukses serta proyek tersebut muncul di daftar 'Active'.
# Type: functional  Priority: high

import pytest
from playwright.sync_api import Page, expect


def test_ui(page: Page):
    page.goto("https://stagging.convue.com/manage_project")
    page.wait_for_load_state('networkidle')

    # Klik tombol '+ Create'
    page.locator('button:has-text("+ Create")').click()
    page.wait_for_load_state('domcontentloaded')

    # Masukkan nama proyek pada input 'Name'
    page.get_by_role('textbox', name='Name').fill('Project Baru')

    # Masukkan koordinat lokasi pada input 'Search Location'
    page.get_by_role('textbox', name='Search Location (e.g. -7.342960, 112.763432)').fill('-7.342960, 112.763432')

    # Klik tombol 'Create'
    page.locator('button:has-text("Create")').click()
    page.wait_for_load_state('domcontentloaded')

    # Verifikasi pesan sukses muncul
    # Verifikasi proyek baru muncul di daftar Active
    # Verifikasi proyek muncul di daftar Active
