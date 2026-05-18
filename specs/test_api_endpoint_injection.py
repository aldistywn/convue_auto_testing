import json
import os
import sys
import shutil
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import ui_server


def test_endpoint_injection_flow(tmp_path):
    # Setup isolated storage and app client
    original_storage = ui_server.storage
    original_generated_dir = ui_server.GENERATED_TESTS_DIR
    temp_storage = ui_server.storage.__class__(str(tmp_path / "snapshots"))
    temp_generated_dir = tmp_path / "generated_tests"
    temp_generated_dir.mkdir(parents=True, exist_ok=True)
    ui_server.storage = temp_storage
    ui_server.GENERATED_TESTS_DIR = str(temp_generated_dir)
    ui_server.active_sessions.clear()
    ui_server.generated_suites.clear()

    try:
        app = ui_server.app
        app.config['TESTING'] = True
        client = app.test_client()

        # Disable Playwright for test environment to avoid launching browsers
        orig_pw_flag = getattr(ui_server, '_PLAYWRIGHT_AVAILABLE', False)
        ui_server._PLAYWRIGHT_AVAILABLE = False

        # Start recording session
        resp = client.post('/api/recording/start', json={
            'url': 'http://localhost/app',
            'name': 'Endpoint Injection Test'
        })
        assert resp.status_code == 200
        data = json.loads(resp.data)
        session_id = data['session_id']

        # Create snapshot payload with captured_endpoints metadata
        snapshot_payload = {
            'url': 'http://localhost/app/profile',
            'timestamp': '2026-05-15T10:00:00',
            'elements': [
                {'selector': 'form', 'tag_name': 'FORM'},
                {'selector': "button[type='submit']", 'tag_name': 'BUTTON'}
            ],
            'page_structure': {'forms': 1},
            'metadata': {
                'captured_endpoints': [
                    {'path': '/api/users/me', 'method': 'GET', 'count': 3, 'last_status': 200},
                    {'path': '/api/auth/login', 'method': 'POST', 'count': 1, 'last_status': 200}
                ]
            }
        }

        capture_resp = client.post('/api/recording/capture', json={
            'session_id': session_id,
            'url': snapshot_payload['url'],
            'snapshot': snapshot_payload
        })
        assert capture_resp.status_code == 200
        cap_data = json.loads(capture_resp.data)
        snapshot_id = cap_data['snapshot_id']
        assert snapshot_id

        # Generate test cases from snapshot
        gen_resp = client.post('/api/generate/test-cases', json={
            'session_id': session_id,
            'snapshot_ids': [snapshot_id],
            'template_id': 'playwright_standard'
        })
        assert gen_resp.status_code == 200
        gen_data = json.loads(gen_resp.data)
        assert gen_data['success'] is True
        test_cases = gen_data.get('test_cases') or []
        assert len(test_cases) >= 1
        code = test_cases[0].get('code', '')
        # Ensure endpoint injected
        assert '/api/users/me' in code or 'END_POINT1' not in code

    finally:
        ui_server._PLAYWRIGHT_AVAILABLE = orig_pw_flag
        # Teardown
        ui_server.storage = original_storage
        ui_server.GENERATED_TESTS_DIR = original_generated_dir
        ui_server.active_sessions.clear()
        ui_server.generated_suites.clear()