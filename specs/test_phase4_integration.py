"""
Phase 4: Web UI & Orchestration - Integration Tests

Tests all HTTP endpoints and verifies integration with Phases 1-3.
"""
import pytest
import json
import sys
import os
import shutil
import io
import ssl
import urllib.error
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import ui_server
from utils.snapshot_storage import SnapshotStorage


@pytest.fixture
def isolated_app(tmp_path):
    """Use temporary storage for tests so we don't touch real project data."""
    original_storage = ui_server.storage
    original_generated_dir = ui_server.GENERATED_TESTS_DIR

    temp_storage = SnapshotStorage(str(tmp_path / "snapshots"))
    temp_generated_dir = tmp_path / "generated_tests"
    temp_generated_dir.mkdir(parents=True, exist_ok=True)

    ui_server.storage = temp_storage
    ui_server.GENERATED_TESTS_DIR = str(temp_generated_dir)
    ui_server.active_sessions.clear()
    ui_server.generated_suites.clear()

    yield ui_server.app

    ui_server.storage = original_storage
    ui_server.GENERATED_TESTS_DIR = original_generated_dir
    ui_server.active_sessions.clear()
    ui_server.generated_suites.clear()


@pytest.fixture
def client(isolated_app):
    """Create test client"""
    isolated_app.config['TESTING'] = True
    with isolated_app.test_client() as client:
        yield client


@pytest.fixture
def cleanup(tmp_path):
    """Cleanup after tests"""
    yield
    ui_server.active_sessions.clear()
    ui_server.generated_suites.clear()
    ui_server.storage.session_index.clear()
    ui_server.storage._save_index()
    for session_dir in ui_server.storage.sessions_dir.iterdir():
        if session_dir.is_dir():
            shutil.rmtree(session_dir)
    generated_root = tmp_path / "generated_tests"
    if generated_root.exists():
        for item in generated_root.iterdir():
            if item.is_dir():
                shutil.rmtree(item)
            elif item.is_file():
                item.unlink()


class TestRecordingEndpoints:
    """Test recording endpoints"""
    
    def test_recording_start(self, client):
        """POST /api/recording/start - Create recording session"""
        response = client.post('/api/recording/start', json={
            'url': 'http://localhost/app',
            'name': 'Test Recording',
            'description': 'Testing recorder'
        })
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert 'session_id' in data
        assert data['status'] == 'recording'
        assert 'timestamp' in data
    
    def test_recording_start_no_url(self, client):
        """POST /api/recording/start - Fails without URL"""
        response = client.post('/api/recording/start', json={
            'name': 'Test Recording'
        })
        assert response.status_code == 400
        data = json.loads(response.data)
        assert data['success'] is False
        assert 'URL is required' in data['error']
    
    def test_recording_start_creates_session_in_memory(self, client, cleanup):
        """Recording start creates session in active_sessions"""
        response = client.post('/api/recording/start', json={
            'url': 'http://localhost/app',
            'name': 'Test'
        })
        data = json.loads(response.data)
        session_id = data['session_id']
        assert session_id in ui_server.active_sessions
        assert ui_server.active_sessions[session_id]['status'] == 'recording'
        assert ui_server.storage.get_session(session_id) is not None
    
    def test_recording_stop(self, client, cleanup):
        """POST /api/recording/stop - Stop recording session"""
        # Start recording
        start_resp = client.post('/api/recording/start', json={
            'url': 'http://localhost/app',
            'name': 'Test'
        })
        session_id = json.loads(start_resp.data)['session_id']
        
        # Stop recording
        response = client.post('/api/recording/stop', json={
            'session_id': session_id
        })
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['session_id'] == session_id
        assert data['status'] == 'completed'
        assert 'end_time' in data
    
    def test_recording_stop_invalid_session(self, client):
        """POST /api/recording/stop - Fails with invalid session"""
        response = client.post('/api/recording/stop', json={
            'session_id': 'invalid'
        })
        assert response.status_code == 400
        data = json.loads(response.data)
        assert data['success'] is False
    
    def test_recording_sessions_list(self, client, cleanup):
        """GET /api/recording/sessions - List all sessions"""
        # Create two sessions
        client.post('/api/recording/start', json={
            'url': 'http://localhost/app1',
            'name': 'Session 1'
        })
        client.post('/api/recording/start', json={
            'url': 'http://localhost/app2',
            'name': 'Session 2'
        })
        
        response = client.get('/api/recording/sessions')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert len(data['sessions']) == 2
        assert data['total'] == 2


class TestSnapshotEndpoints:
    """Test snapshot management endpoints"""
    
    def test_snapshots_get(self, client, cleanup):
        """GET /api/snapshots/{session_id} - Get snapshots"""
        # Start recording
        start_resp = client.post('/api/recording/start', json={
            'url': 'http://localhost/app',
            'name': 'Test'
        })
        session_id = json.loads(start_resp.data)['session_id']
        
        # Get snapshots
        response = client.get(f'/api/snapshots/{session_id}')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['session_id'] == session_id
        assert 'snapshots' in data
        assert isinstance(data['snapshots'], list)
    
    def test_snapshots_get_invalid_session(self, client):
        """GET /api/snapshots/{session_id} - Fails with invalid session"""
        response = client.get('/api/snapshots/invalid')
        assert response.status_code == 400
        data = json.loads(response.data)
        assert data['success'] is False
    
    def test_snapshot_get(self, client, cleanup):
        """GET /api/snapshot/{snapshot_id} - Get snapshot"""
        response = client.get('/api/snapshot/test_snapshot')
        assert response.status_code == 404
        data = json.loads(response.data)
        assert data['success'] is False
        assert 'not found' in data['error'].lower()

    def test_recording_capture_and_delete_snapshot(self, client, cleanup):
        """Capture a snapshot, list it, fetch it, then delete it"""
        start_resp = client.post('/api/recording/start', json={
            'url': 'http://localhost/app',
            'name': 'Capture Test'
        })
        session_id = json.loads(start_resp.data)['session_id']

        snapshot_payload = {
            'url': 'http://localhost/app/login',
            'timestamp': '2026-05-11T10:00:00',
            'elements': [
                {'selector': 'form', 'tag_name': 'FORM'},
                {'selector': 'input[type="email"]', 'tag_name': 'INPUT', 'attributes': {'type': 'email'}},
                {'selector': 'button[type="submit"]', 'tag_name': 'BUTTON'}
            ],
            'page_structure': {'forms': 1}
        }

        capture_resp = client.post('/api/recording/capture', json={
            'session_id': session_id,
            'url': snapshot_payload['url'],
            'snapshot': snapshot_payload
        })
        assert capture_resp.status_code == 200
        capture_data = json.loads(capture_resp.data)
        assert capture_data['success'] is True
        snapshot_id = capture_data['snapshot_id']

        list_resp = client.get(f'/api/snapshots/{session_id}')
        list_data = json.loads(list_resp.data)
        assert list_resp.status_code == 200
        assert list_data['total'] == 1
        assert list_data['snapshots'][0]['snapshot_id'] == snapshot_id
        assert list_data['snapshots'][0]['elements_count'] == 3
        session_meta = json.loads((ui_server.storage.sessions_dir / session_id / 'metadata.json').read_text())
        assert session_meta['total_snapshots'] == 1

        get_resp = client.get(f'/api/snapshot/{snapshot_id}')
        get_data = json.loads(get_resp.data)
        assert get_resp.status_code == 200
        assert get_data['snapshot']['metadata']['snapshot_id'] == snapshot_id

        delete_resp = client.delete(f'/api/snapshot/{snapshot_id}')
        delete_data = json.loads(delete_resp.data)
        assert delete_resp.status_code == 200
        assert delete_data['success'] is True

        missing_resp = client.get(f'/api/snapshot/{snapshot_id}')
        assert missing_resp.status_code == 404


class TestHealthCheck:
    """Test health check endpoint"""
    
    def test_health_check(self, client, cleanup):
        """GET /api/health - Health check"""
        response = client.get('/api/health')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['status'] == 'healthy'
        assert 'timestamp' in data
        assert 'active_sessions' in data
        assert 'generated_suites' in data
        assert 'total_sessions' in data
        assert 'total_snapshots' in data
        assert data['capabilities']['proxy_recorder'] is True


class TestTemplateAndProxyRoutes:
    """Test template rendering and proxy recorder bridge"""

    def test_dashboard_and_recorder_pages_render(self, client):
        dashboard = client.get('/dashboard')
        recorder = client.get('/recorder')
        assert dashboard.status_code == 200
        assert recorder.status_code == 200
        assert b'Proxy Recorder' in dashboard.data
        assert b'Capture Now' in recorder.data

    def test_docs_route_serves_markdown(self, client):
        response = client.get('/docs/PHASE4_API_REFERENCE.md')
        assert response.status_code == 200
        assert b'Phase 4' in response.data

    def test_proxy_route_injects_bridge(self, client, monkeypatch, cleanup):
        start_resp = client.post('/api/recording/start', json={
            'url': 'http://localhost/app',
            'name': 'Proxy Test'
        })
        session_id = json.loads(start_resp.data)['session_id']

        class FakeResponse:
            def __init__(self):
                self.status = 200
                self.headers = {'Content-Type': 'text/html; charset=utf-8'}

            def read(self):
                return (
                    b'<html><head><title>Demo</title>'
                    b'<link rel="stylesheet" href="/css/app.css">'
                    b'<script src=/js/app.js></script>'
                    b'</head><body><a href="/next">Next</a></body></html>'
                )

            def geturl(self):
                return 'http://localhost/app'

        monkeypatch.setattr(ui_server, '_proxy_fetch', lambda *args, **kwargs: FakeResponse())

        response = client.get(f'/api/recording/proxy?session_id={session_id}&target_url=http%3A%2F%2Flocalhost%2Fapp')
        assert response.status_code == 200
        assert b'recorder:snapshot' in response.data
        assert b'<base href="http://localhost/app">' in response.data
        assert b'/api/recording/proxy?session_id=' in response.data
        assert b'target_url=http%3A%2F%2Flocalhost%2Fcss%2Fapp.css' in response.data
        assert b'target_url=http%3A%2F%2Flocalhost%2Fjs%2Fapp.js' in response.data
        assert b'document.createElement = function' in response.data
        assert b'Node.prototype.appendChild' in response.data

    def test_proxy_fetch_retries_on_ssl_verification_failure(self, client, monkeypatch, cleanup):
        start_resp = client.post('/api/recording/start', json={
            'url': 'https://bad-cert.local',
            'name': 'SSL Retry Test'
        })
        session_id = json.loads(start_resp.data)['session_id']

        class FakeResponse:
            status = 200
            headers = {'Content-Type': 'text/html; charset=utf-8'}

            def read(self):
                return b'<html><head><title>SSL Retry</title></head><body>ok</body></html>'

            def geturl(self):
                return 'https://bad-cert.local'

        class FakeOpener:
            def __init__(self, should_fail):
                self.should_fail = should_fail

            def open(self, request, timeout=20):
                if self.should_fail:
                    raise urllib.error.URLError(ssl.SSLCertVerificationError("verify failed"))
                return FakeResponse()

        monkeypatch.setattr(
            ui_server,
            '_get_session_opener',
            lambda _session_id, insecure=False: FakeOpener(should_fail=not insecure)
        )

        response = client.get(
            f'/api/recording/proxy?session_id={session_id}&target_url=https%3A%2F%2Fbad-cert.local'
        )
        assert response.status_code == 200
        assert b'SSL Retry' in response.data
        assert 'ssl_warning' in ui_server.active_sessions[session_id]


class TestCompleteWorkflow:
    """Test complete recording -> workflow"""
    
    def test_complete_workflow_structure(self, client, cleanup):
        """Test complete workflow from start to stop"""
        # 1. Start recording
        start_resp = client.post('/api/recording/start', json={
            'url': 'http://localhost/app',
            'name': 'Integration Test',
            'description': 'Testing workflow'
        })
        assert start_resp.status_code == 200
        start_data = json.loads(start_resp.data)
        assert start_data['success'] is True
        session_id = start_data['session_id']
        
        # 2. List sessions
        list_resp = client.get('/api/recording/sessions')
        assert list_resp.status_code == 200
        list_data = json.loads(list_resp.data)
        assert list_data['success'] is True
        assert len(list_data['sessions']) > 0
        
        # 3. Get snapshots (empty)
        snap_resp = client.get(f'/api/snapshots/{session_id}')
        assert snap_resp.status_code == 200
        snap_data = json.loads(snap_resp.data)
        assert snap_data['success'] is True
        assert snap_data['total'] == 0
        
        # 4. Stop recording
        stop_resp = client.post('/api/recording/stop', json={
            'session_id': session_id
        })
        assert stop_resp.status_code == 200
        stop_data = json.loads(stop_resp.data)
        assert stop_data['success'] is True
        assert stop_data['status'] == 'completed'
        
        # 5. Health check
        health_resp = client.get('/api/health')
        assert health_resp.status_code == 200
        health_data = json.loads(health_resp.data)
        assert health_data['success'] is True
    
    def test_multiple_sessions_workflow(self, client, cleanup):
        """Test handling multiple recording sessions"""
        # Create 3 sessions
        session_ids = []
        for i in range(3):
            resp = client.post('/api/recording/start', json={
                'url': f'http://localhost/app{i}',
                'name': f'Session {i}'
            })
            assert resp.status_code == 200
            data = json.loads(resp.data)
            session_ids.append(data['session_id'])
        
        # Verify all sessions exist
        list_resp = client.get('/api/recording/sessions')
        list_data = json.loads(list_resp.data)
        assert len(list_data['sessions']) == 3
        
        # Stop all sessions
        for session_id in session_ids:
            resp = client.post('/api/recording/stop', json={
                'session_id': session_id
            })
            assert resp.status_code == 200

    def test_generate_and_export_suite_workflow(self, client, cleanup):
        """Capture snapshot, generate suite, list it, inspect it, and export it"""
        start_resp = client.post('/api/recording/start', json={
            'url': 'http://localhost/login',
            'name': 'Generation Flow'
        })
        session_id = json.loads(start_resp.data)['session_id']

        snapshot_payload = {
            'url': 'http://localhost/login',
            'timestamp': '2026-05-11T10:05:00',
            'elements': [
                {'selector': 'form', 'tag_name': 'FORM'},
                {'selector': 'input[type="email"]', 'tag_name': 'INPUT', 'attributes': {'type': 'email'}, 'accessible_name': 'Email'},
                {'selector': 'input[type="password"]', 'tag_name': 'INPUT', 'attributes': {'type': 'password'}, 'accessible_name': 'Password'},
                {'selector': 'button[type="submit"]', 'tag_name': 'BUTTON', 'text_content': 'Submit', 'role': 'button'}
            ],
            'page_structure': {'forms': 1}
        }

        capture_resp = client.post('/api/recording/capture', json={
            'session_id': session_id,
            'url': snapshot_payload['url'],
            'snapshot': snapshot_payload
        })
        snapshot_id = json.loads(capture_resp.data)['snapshot_id']

        generate_resp = client.post('/api/generate/test-cases', json={
            'session_id': session_id,
            'snapshot_ids': [snapshot_id],
            'options': {'framework': 'playwright', 'language': 'javascript'}
        })
        generate_data = json.loads(generate_resp.data)
        assert generate_resp.status_code == 200
        assert generate_data['success'] is True
        suite_id = generate_data['suite_id']
        assert len(generate_data['test_cases']) > 0

        suites_resp = client.get('/api/generated-tests')
        suites_data = json.loads(suites_resp.data)
        assert suites_resp.status_code == 200
        assert any(s['suite_id'] == suite_id for s in suites_data['suites'])

        detail_resp = client.get(f'/api/generated-tests/{suite_id}')
        detail_data = json.loads(detail_resp.data)
        assert detail_resp.status_code == 200
        assert detail_data['suite_id'] == suite_id
        assert len(detail_data['tests']) > 0
        assert detail_data['tests'][0]['code']

        export_resp = client.post('/api/generated-tests/export', json={'suite_id': suite_id, 'format': 'zip'})
        assert export_resp.status_code == 200
        assert export_resp.mimetype == 'application/zip'


class TestErrorHandling:
    """Test error handling and edge cases"""
    
    def test_malformed_json(self, client):
        """Test handling of malformed JSON"""
        response = client.post('/api/recording/start',
            data='invalid json',
            content_type='application/json'
        )
        assert response.status_code in [400, 500]
    
    def test_missing_required_fields(self, client):
        """Test validation of required fields"""
        response = client.post('/api/recording/start', json={})
        assert response.status_code == 400
        data = json.loads(response.data)
        assert data['success'] is False
    
    def test_empty_session_id(self, client):
        """Test handling of empty session ID"""
        response = client.post('/api/recording/stop', json={
            'session_id': ''
        })
        assert response.status_code == 400
    
    def test_concurrent_operations(self, client, cleanup):
        """Test handling concurrent recording sessions"""
        responses = []
        for i in range(5):
            resp = client.post('/api/recording/start', json={
                'url': f'http://localhost/app{i}',
                'name': f'Concurrent {i}'
            })
            responses.append(resp)
        
        # All should succeed
        for resp in responses:
            assert resp.status_code == 200
        
        # Verify all created
        list_resp = client.get('/api/recording/sessions')
        list_data = json.loads(list_resp.data)
        assert len(list_data['sessions']) == 5


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
