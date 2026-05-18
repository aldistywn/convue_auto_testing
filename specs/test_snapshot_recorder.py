"""
Test script for Snapshot Recorder
Validates that snapshots are captured correctly with all element metadata
"""

import pytest
import sys
import os
from pathlib import Path

# Setup path
current_dir = os.path.dirname(os.path.abspath(__file__))
auto_testing_dir = os.path.dirname(current_dir)
sys.path.insert(0, auto_testing_dir)

from playwright.sync_api import sync_playwright
from utils.snapshot_recorder import SnapshotRecorder, record_page_snapshots


class TestSnapshotRecorder:
    """Test snapshot recorder functionality."""
    
    @pytest.fixture
    def browser_context(self):
        """Create browser context for testing."""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            yield context
            context.close()
            browser.close()
    
    def test_snapshot_recorder_initialization(self):
        """Test that recorder initializes correctly."""
        recorder = SnapshotRecorder(storage_dir="./test_snapshots")
        
        assert recorder.storage_dir.exists()
        assert isinstance(recorder.current_session, list)
        assert len(recorder.current_session) == 0
    
    def test_capture_simple_page(self, browser_context):
        """Test capturing a simple HTML page."""
        page = browser_context.new_page()
        
        # Create simple HTML
        page.set_content("""
            <html>
            <head><title>Test Page</title></head>
            <body>
                <h1>Welcome</h1>
                <button id="submit-btn">Submit</button>
                <input type="text" placeholder="Enter name" />
                <a href="/profile">View Profile</a>
            </body>
            </html>
        """)
        
        # Capture snapshot
        recorder = record_page_snapshots(page, snapshot_dir="./test_snapshots")
        snapshot = recorder.capture_page_snapshot(page)
        
        # Validate snapshot
        assert snapshot.title == "Test Page"
        assert len(snapshot.elements) > 0
        assert snapshot.page_structure is not None
        
        # Check captured elements
        element_selectors = [e.selector for e in snapshot.elements]
        assert any("submit" in s.lower() or "button" in s.lower() for s in element_selectors)
    
    def test_element_metadata_extraction(self, browser_context):
        """Test that element metadata is extracted correctly."""
        page = browser_context.new_page()
        
        page.set_content("""
            <html>
            <body>
                <button id="test-btn" class="primary" data-testid="submit-button">
                    Click Me
                </button>
                <input type="email" name="email" placeholder="Enter email" />
            </body>
            </html>
        """)
        
        recorder = SnapshotRecorder()
        snapshot = recorder.capture_page_snapshot(page)
        
        # Find button element
        button_element = next(
            (e for e in snapshot.elements if e.tag_name == "BUTTON"),
            None
        )
        
        if button_element:
            assert button_element.accessible_name or button_element.text_content
            assert "id" in button_element.attributes or button_element.attributes.get("id")
            assert button_element.is_visible
            assert button_element.is_enabled

    def test_capture_quasar_sidebar_section(self, browser_context):
        """Test that Quasar sidebar sections are captured with usable locators."""
        page = browser_context.new_page()

        page.set_content("""
            <html>
            <body>
                <aside class="sidebar">
                    <div>
                        <div class="q-item__section q-item__section--main">Dashboard</div>
                    </div>
                    <div>
                        <div class="q-item__section q-item__section--main">Reports</div>
                    </div>
                </aside>
            </body>
            </html>
        """)

        recorder = SnapshotRecorder(storage_dir="./test_snapshots")
        snapshot = recorder.capture_page_snapshot(page)

        sidebar_elements = [
            element for element in snapshot.elements
            if element.selector and ".q-item__section" in element.selector
        ]

        assert sidebar_elements
        assert any(
            element.pw.get("css", "").startswith("locator(") and ".q-item__section" in element.pw.get("css", "")
            for element in sidebar_elements
        )
    
    def test_snapshot_serialization(self, browser_context):
        """Test that snapshots can be serialized to dict."""
        page = browser_context.new_page()
        page.set_content("<button>Test</button>")
        
        recorder = SnapshotRecorder()
        snapshot = recorder.capture_page_snapshot(page)
        
        snapshot_dict = snapshot.to_dict()
        
        assert "url" in snapshot_dict
        assert "title" in snapshot_dict
        assert "timestamp" in snapshot_dict
        assert "elements" in snapshot_dict
        assert "element_count" in snapshot_dict
        assert snapshot_dict["element_count"] > 0
    
    def test_snapshot_file_save(self, browser_context):
        """Test saving snapshot to JSON file."""
        page = browser_context.new_page()
        page.set_content("<html><head><title>Test Page</title></head><body><button>Save Test</button></body></html>")
        
        recorder = SnapshotRecorder(storage_dir="./test_snapshots")
        snapshot = recorder.capture_page_snapshot(page)
        
        filepath = recorder.save_snapshot(snapshot, filename="test_snapshot")
        
        assert filepath.exists()
        assert filepath.suffix == ".json"
        
        # Verify content
        import json
        with open(filepath) as f:
            data = json.load(f)
            assert "url" in data
            assert "elements" in data
            assert data["element_count"] > 0
        
        # Cleanup
        filepath.unlink()
    
    def test_snapshot_jsonl_append(self, browser_context):
        """Test appending snapshots to JSONL file."""
        page = browser_context.new_page()
        
        recorder = SnapshotRecorder(storage_dir="./test_snapshots")
        
        # Capture multiple snapshots
        page.set_content("<html><body><button>Snap 1</button></body></html>")
        snap1 = recorder.capture_page_snapshot(page)
        recorder.save_snapshot_jsonl(snap1, filename="test_jsonl")
        
        page.set_content("<html><body><button>Snap 2</button></body></html>")
        snap2 = recorder.capture_page_snapshot(page)
        recorder.save_snapshot_jsonl(snap2, filename="test_jsonl")
        
        filepath = Path("./test_snapshots/test_jsonl.jsonl")
        assert filepath.exists()
        
        # Verify JSONL format (one JSON per line)
        with open(filepath) as f:
            lines = [line.strip() for line in f.readlines() if line.strip()]
            assert len(lines) == 2
            
            import json
            for line in lines:
                data = json.loads(line)
                assert "url" in data
                assert "elements" in data
        
        # Cleanup
        filepath.unlink()
    
    def test_session_management(self, browser_context):
        """Test session capture and save."""
        page = browser_context.new_page()
        
        recorder = SnapshotRecorder(storage_dir="./test_snapshots")
        
        # Add multiple snapshots to session
        page.set_content("<button>Session 1</button>")
        snap1 = recorder.capture_page_snapshot(page)
        recorder.add_to_session(snap1)
        
        page.set_content("<button>Session 2</button>")
        snap2 = recorder.capture_page_snapshot(page)
        recorder.add_to_session(snap2)
        
        # Get stats
        stats = recorder.get_session_stats()
        assert stats["snapshot_count"] == 2
        assert stats["total_elements"] > 0
        
        # Save session
        session_path = recorder.save_session(session_name="test_session")
        assert session_path.exists()
        
        # Verify session file
        import json
        with open(session_path) as f:
            data = json.load(f)
            assert data["snapshot_count"] == 2
            assert len(data["snapshots"]) == 2
        
        # Cleanup
        session_path.unlink()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
