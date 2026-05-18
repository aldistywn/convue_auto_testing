"""
Tests for Snapshot Storage Management System

Tests session management, snapshot storage, filtering, and export/import.
"""

import pytest
import json
import tempfile
import shutil
from pathlib import Path
from datetime import datetime
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from utils.snapshot_storage import SnapshotStorage, SnapshotMetadata, SessionMetadata


@pytest.fixture
def temp_storage():
    """Create temporary storage directory"""
    temp_dir = tempfile.mkdtemp()
    storage = SnapshotStorage(storage_dir=temp_dir)
    yield storage
    # Cleanup
    shutil.rmtree(temp_dir)


@pytest.fixture
def sample_snapshot_data():
    """Sample snapshot data for testing"""
    return {
        "elements": [
            {
                "selector": "button",
                "role": "button",
                "text": "Login",
                "is_visible": True
            },
            {
                "selector": "input[type='email']",
                "role": "textbox",
                "text": "",
                "is_visible": True
            }
        ],
        "page_structure": {
            "headings": 1,
            "buttons": 1,
            "inputs": 1,
            "links": 0
        }
    }


class TestSessionManagement:
    """Test session creation and management"""

    def test_create_session(self, temp_storage):
        """Test creating a new session"""
        session = temp_storage.create_session(
            session_id="test_session_1",
            name="Test Session",
            browser_type="chromium"
        )
        
        assert session.session_id == "test_session_1"
        assert session.name == "Test Session"
        assert session.browser_type == "chromium"
        assert session.total_snapshots == 0
        assert len(session.snapshot_ids) == 0

    def test_get_session(self, temp_storage):
        """Test retrieving a session"""
        temp_storage.create_session("session_1", "Test Session")
        session = temp_storage.get_session("session_1")
        
        assert session is not None
        assert session.session_id == "session_1"
        assert session.name == "Test Session"

    def test_get_nonexistent_session(self, temp_storage):
        """Test retrieving nonexistent session"""
        session = temp_storage.get_session("nonexistent")
        assert session is None

    def test_list_sessions(self, temp_storage):
        """Test listing all sessions"""
        temp_storage.create_session("session_1", "Session 1")
        temp_storage.create_session("session_2", "Session 2")
        
        sessions = temp_storage.list_sessions()
        assert len(sessions) == 2
        assert any(s.session_id == "session_1" for s in sessions)
        assert any(s.session_id == "session_2" for s in sessions)

    def test_delete_session(self, temp_storage):
        """Test deleting a session"""
        temp_storage.create_session("session_1", "Session 1")
        assert temp_storage.get_session("session_1") is not None
        
        result = temp_storage.delete_session("session_1", archive=False)
        assert result is True
        assert temp_storage.get_session("session_1") is None

    def test_delete_session_archive(self, temp_storage):
        """Test archiving a session on delete"""
        temp_storage.create_session("session_1", "Session 1")
        
        result = temp_storage.delete_session("session_1", archive=True)
        assert result is True
        
        # Check that archived directory has content
        archived_items = list(temp_storage.archived_dir.glob('*'))
        assert len(archived_items) > 0


class TestSnapshotStorage:
    """Test snapshot storage operations"""

    def test_save_snapshot_json(self, temp_storage, sample_snapshot_data):
        """Test saving snapshot in JSON format"""
        session = temp_storage.create_session("session_1", "Test Session")
        
        metadata = SnapshotMetadata(
            snapshot_id="snap_001",
            url="https://example.com",
            timestamp=datetime.now().isoformat(),
            page_number=1,
            element_count=2,
            page_hash="abc123",
            session_id="session_1"
        )
        
        path = temp_storage.save_snapshot(
            sample_snapshot_data,
            metadata,
            session_id="session_1",
            format="json"
        )
        
        assert path.exists()
        assert path.name == "snap_001.json"

    def test_save_snapshot_gz(self, temp_storage, sample_snapshot_data):
        """Test saving snapshot in compressed format"""
        session = temp_storage.create_session("session_1", "Test Session")
        
        metadata = SnapshotMetadata(
            snapshot_id="snap_001",
            url="https://example.com",
            timestamp=datetime.now().isoformat(),
            page_number=1,
            element_count=2,
            page_hash="abc123"
        )
        
        path = temp_storage.save_snapshot(
            sample_snapshot_data,
            metadata,
            session_id="session_1",
            format="gz"
        )
        
        assert path.exists()
        assert path.name == "snap_001.json.gz"

    def test_load_snapshot(self, temp_storage, sample_snapshot_data):
        """Test loading a saved snapshot"""
        temp_storage.create_session("session_1", "Test Session")
        
        metadata = SnapshotMetadata(
            snapshot_id="snap_001",
            url="https://example.com",
            timestamp=datetime.now().isoformat(),
            page_number=1,
            element_count=2,
            page_hash="abc123"
        )
        
        temp_storage.save_snapshot(
            sample_snapshot_data,
            metadata,
            session_id="session_1",
            format="json"
        )
        
        loaded = temp_storage.load_snapshot("snap_001", session_id="session_1")
        
        assert loaded is not None
        assert "metadata" in loaded
        assert "snapshot" in loaded
        assert loaded["snapshot"]["elements"] == sample_snapshot_data["elements"]

    def test_load_nonexistent_snapshot(self, temp_storage):
        """Test loading nonexistent snapshot"""
        loaded = temp_storage.load_snapshot("nonexistent", session_id="session_1")
        assert loaded is None

    def test_append_to_jsonl(self, temp_storage, sample_snapshot_data):
        """Test appending snapshots to JSONL file"""
        temp_storage.create_session("session_1", "Test Session")
        
        for i in range(3):
            metadata = SnapshotMetadata(
                snapshot_id=f"snap_{i:03d}",
                url=f"https://example.com/page{i}",
                timestamp=datetime.now().isoformat(),
                page_number=i,
                element_count=2,
                page_hash=f"hash{i}"
            )
            
            temp_storage.append_to_jsonl(
                f"snap_{i:03d}",
                sample_snapshot_data,
                metadata,
                "session_1"
            )
        
        jsonl_file = temp_storage.sessions_dir / "session_1" / "session_1_snapshots.jsonl"
        assert jsonl_file.exists()
        
        with open(jsonl_file, 'r') as f:
            lines = f.readlines()
        
        assert len(lines) == 3
        # Verify each line is valid JSON
        for line in lines:
            data = json.loads(line)
            assert "metadata" in data
            assert "snapshot" in data


class TestSnapshotFiltering:
    """Test snapshot filtering and querying"""

    def test_list_snapshots(self, temp_storage, sample_snapshot_data):
        """Test listing snapshots in a session"""
        temp_storage.create_session("session_1", "Test Session")
        
        for i in range(3):
            metadata = SnapshotMetadata(
                snapshot_id=f"snap_{i:03d}",
                url=f"https://example.com/page{i}",
                timestamp=datetime.now().isoformat(),
                page_number=i,
                element_count=2 + i,
                page_hash=f"hash{i}"
            )
            
            temp_storage.save_snapshot(
                sample_snapshot_data,
                metadata,
                session_id="session_1"
            )
        
        snapshots = temp_storage.list_snapshots("session_1")
        assert len(snapshots) == 3

    def test_filter_snapshots_by_url(self, temp_storage, sample_snapshot_data):
        """Test filtering snapshots by URL pattern"""
        temp_storage.create_session("session_1", "Test Session")
        
        urls = [
            "https://example.com/login",
            "https://example.com/dashboard",
            "https://other.com/page"
        ]
        
        for i, url in enumerate(urls):
            metadata = SnapshotMetadata(
                snapshot_id=f"snap_{i:03d}",
                url=url,
                timestamp=datetime.now().isoformat(),
                page_number=i,
                element_count=2,
                page_hash=f"hash{i}"
            )
            
            temp_storage.save_snapshot(
                sample_snapshot_data,
                metadata,
                session_id="session_1"
            )
        
        filtered = temp_storage.filter_snapshots(
            "session_1",
            url_pattern="example.com"
        )
        
        assert len(filtered) == 2

    def test_filter_snapshots_by_element_count(self, temp_storage, sample_snapshot_data):
        """Test filtering snapshots by minimum element count"""
        temp_storage.create_session("session_1", "Test Session")
        
        for i in range(5):
            metadata = SnapshotMetadata(
                snapshot_id=f"snap_{i:03d}",
                url="https://example.com",
                timestamp=datetime.now().isoformat(),
                page_number=i,
                element_count=5 + i,  # 5, 6, 7, 8, 9
                page_hash=f"hash{i}"
            )
            
            temp_storage.save_snapshot(
                sample_snapshot_data,
                metadata,
                session_id="session_1"
            )
        
        # Filter for snapshots with at least 7 elements
        filtered = temp_storage.filter_snapshots(
            "session_1",
            min_elements=7
        )
        
        assert len(filtered) == 3


class TestSessionStatistics:
    """Test session statistics and information"""

    def test_get_session_stats(self, temp_storage, sample_snapshot_data):
        """Test getting session statistics"""
        temp_storage.create_session("session_1", "Test Session")
        
        urls = [
            "https://example.com/page1",
            "https://example.com/page1",  # Duplicate URL
            "https://example.com/page2"
        ]
        
        for i, url in enumerate(urls):
            metadata = SnapshotMetadata(
                snapshot_id=f"snap_{i:03d}",
                url=url,
                timestamp=datetime.now().isoformat(),
                page_number=i,
                element_count=5 + i,
                page_hash=f"hash{i}"
            )
            
            temp_storage.save_snapshot(
                sample_snapshot_data,
                metadata,
                session_id="session_1"
            )
        
        stats = temp_storage.get_session_stats("session_1")
        
        assert stats["total_snapshots"] == 3
        assert stats["total_elements"] == 5 + 6 + 7
        assert stats["unique_urls"] == 2

    def test_get_storage_info(self, temp_storage, sample_snapshot_data):
        """Test getting storage information"""
        temp_storage.create_session("session_1", "Session 1")
        temp_storage.create_session("session_2", "Session 2")
        
        metadata = SnapshotMetadata(
            snapshot_id="snap_001",
            url="https://example.com",
            timestamp=datetime.now().isoformat(),
            page_number=1,
            element_count=2,
            page_hash="hash1"
        )
        
        temp_storage.save_snapshot(
            sample_snapshot_data,
            metadata,
            session_id="session_1"
        )
        
        info = temp_storage.get_storage_info()
        
        assert info["total_sessions"] == 2
        assert info["total_snapshots"] >= 1
        assert info["storage_size_mb"] >= 0


class TestExportImport:
    """Test session export and import"""

    def test_export_session_jsonl(self, temp_storage, sample_snapshot_data):
        """Test exporting session to JSONL format"""
        temp_storage.create_session("session_1", "Test Session")
        
        for i in range(2):
            metadata = SnapshotMetadata(
                snapshot_id=f"snap_{i:03d}",
                url=f"https://example.com/page{i}",
                timestamp=datetime.now().isoformat(),
                page_number=i,
                element_count=2,
                page_hash=f"hash{i}"
            )
            
            temp_storage.save_snapshot(
                sample_snapshot_data,
                metadata,
                session_id="session_1"
            )
        
        export_file = os.path.join(temp_storage.storage_dir, "export.jsonl")
        result = temp_storage.export_session("session_1", export_file, format="jsonl")
        
        assert result is not None
        assert Path(export_file).exists()
        
        # Verify content
        with open(export_file, 'r') as f:
            lines = f.readlines()
        
        assert len(lines) == 2

    def test_export_session_json(self, temp_storage, sample_snapshot_data):
        """Test exporting session to JSON format"""
        temp_storage.create_session("session_1", "Test Session")
        
        metadata = SnapshotMetadata(
            snapshot_id="snap_001",
            url="https://example.com",
            timestamp=datetime.now().isoformat(),
            page_number=1,
            element_count=2,
            page_hash="hash1"
        )
        
        temp_storage.save_snapshot(
            sample_snapshot_data,
            metadata,
            session_id="session_1"
        )
        
        export_file = os.path.join(temp_storage.storage_dir, "export.json")
        result = temp_storage.export_session("session_1", export_file, format="json")
        
        assert result is not None
        assert Path(export_file).exists()
        
        with open(export_file, 'r') as f:
            data = json.load(f)
        
        assert "session" in data
        assert "snapshots" in data

    def test_import_session_json(self, temp_storage, sample_snapshot_data):
        """Test importing a session from JSON file"""
        # First create and export a session
        temp_storage.create_session("original", "Original Session")
        metadata = SnapshotMetadata(
            snapshot_id="snap_001",
            url="https://example.com",
            timestamp=datetime.now().isoformat(),
            page_number=1,
            element_count=2,
            page_hash="hash1"
        )
        
        temp_storage.save_snapshot(
            sample_snapshot_data,
            metadata,
            session_id="original"
        )
        
        export_file = os.path.join(temp_storage.storage_dir, "export.json")
        temp_storage.export_session("original", export_file, format="json")
        
        # Now import into a new storage
        new_storage = SnapshotStorage(storage_dir=os.path.join(
            temp_storage.storage_dir, "new_storage"
        ))
        
        imported_session_id = new_storage.import_session(export_file)
        
        assert imported_session_id is not None
        assert new_storage.get_session(imported_session_id) is not None
        
        snapshots = new_storage.list_snapshots(imported_session_id)
        assert len(snapshots) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
