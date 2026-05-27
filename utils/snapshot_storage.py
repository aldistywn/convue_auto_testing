"""
Snapshot Storage Management System

Provides persistent storage, querying, and management of page snapshots.
Supports JSON, JSONL, and compressed formats with metadata tracking.
"""

import json
import gzip
import os
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field, asdict
import hashlib
import shutil


@dataclass
class SnapshotMetadata:
    """Metadata for a single snapshot"""
    snapshot_id: str
    url: str
    timestamp: str
    page_number: int
    element_count: int
    page_hash: str
    browser_type: str = "chromium"
    viewport_size: Dict[str, int] = field(default_factory=lambda: {"width": 1280, "height": 720})
    session_id: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    notes: str = ""
    captured_endpoints: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return asdict(self)


@dataclass
class SessionMetadata:
    """Metadata for a snapshot session"""
    session_id: str
    name: str
    created_at: str
    updated_at: str
    snapshot_ids: List[str] = field(default_factory=list)
    total_snapshots: int = 0
    browser_type: str = "chromium"
    user_agent: str = ""
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return asdict(self)


class SnapshotStorage:
    """Manages snapshot storage, indexing, and retrieval"""

    def __init__(self, storage_dir: str = "snapshots"):
        """Initialize snapshot storage
        
        Args:
            storage_dir: Root directory for snapshot storage
        """
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        
        # Create subdirectories
        self.sessions_dir = self.storage_dir / "sessions"
        self.index_dir = self.storage_dir / "index"
        self.archived_dir = self.storage_dir / "archived"
        
        for dir_path in [self.sessions_dir, self.index_dir, self.archived_dir]:
            dir_path.mkdir(parents=True, exist_ok=True)
        
        # Session metadata index
        self.index_file = self.index_dir / "sessions_index.json"
        self._load_index()

    def _load_index(self) -> None:
        """Load session index from file"""
        if self.index_file.exists():
            with open(self.index_file, 'r') as f:
                self.session_index = json.load(f)
        else:
            self.session_index = {}

    def _save_index(self) -> None:
        """Save session index to file"""
        with open(self.index_file, 'w') as f:
            json.dump(self.session_index, f, indent=2)

    def _save_session_metadata_file(self, session_id: str) -> None:
        """Persist a session's metadata.json file from the current index."""
        if session_id not in self.session_index:
            return

        session_dir = self.sessions_dir / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        metadata_file = session_dir / "metadata.json"
        with open(metadata_file, 'w') as f:
            json.dump(self.session_index[session_id], f, indent=2)

    def create_session(self, session_id: str, name: str, 
                      browser_type: str = "chromium", 
                      user_agent: str = "") -> SessionMetadata:
        """Create a new snapshot session
        
        Args:
            session_id: Unique session identifier
            name: Human-readable session name
            browser_type: Type of browser (chromium, firefox, webkit)
            user_agent: Browser user agent string
            
        Returns:
            SessionMetadata object for the new session
        """
        now = datetime.now().isoformat()
        
        metadata = SessionMetadata(
            session_id=session_id,
            name=name,
            created_at=now,
            updated_at=now,
            browser_type=browser_type,
            user_agent=user_agent
        )
        
        self.session_index[session_id] = metadata.to_dict()
        self._save_index()
        
        # Create session directory
        session_dir = self.sessions_dir / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        
        # Save metadata file
        metadata_file = session_dir / "metadata.json"
        with open(metadata_file, 'w') as f:
            json.dump(metadata.to_dict(), f, indent=2)
        
        return metadata

    def get_session(self, session_id: str) -> Optional[SessionMetadata]:
        """Retrieve session metadata
        
        Args:
            session_id: Session identifier
            
        Returns:
            SessionMetadata or None if not found
        """
        if session_id not in self.session_index:
            return None
        
        data = self.session_index[session_id]
        return SessionMetadata(**data)

    def save_snapshot(self, snapshot_data: Dict[str, Any], 
                     metadata: SnapshotMetadata,
                     session_id: Optional[str] = None,
                     format: str = "json") -> Path:
        """Save a snapshot to storage
        
        Args:
            snapshot_data: The snapshot data to save
            metadata: Snapshot metadata
            session_id: Optional session ID to group snapshots
            format: Storage format ('json', 'jsonl', or 'gz')
            
        Returns:
            Path to saved snapshot
        """
        # Determine storage path
        if session_id:
            storage_path = self.sessions_dir / session_id
        else:
            storage_path = self.storage_dir / "unsorted"
        
        storage_path.mkdir(parents=True, exist_ok=True)
        
        # Save with format
        filename = f"{metadata.snapshot_id}.{format}"
        if format == "gz":
            filename = f"{metadata.snapshot_id}.json.gz"
        
        filepath = storage_path / filename
        
        # Prepare snapshot with metadata
        snapshot_with_metadata = {
            "metadata": metadata.to_dict(),
            "snapshot": snapshot_data
        }
        
        if format == "gz":
            with gzip.open(filepath, 'wt', encoding='utf-8') as f:
                json.dump(snapshot_with_metadata, f, indent=2)
        else:
            with open(filepath, 'w') as f:
                json.dump(snapshot_with_metadata, f, indent=2)
        
        # Update session index if applicable
        if session_id:
            if session_id in self.session_index:
                session_data = self.session_index[session_id]
                if metadata.snapshot_id not in session_data["snapshot_ids"]:
                    session_data["snapshot_ids"].append(metadata.snapshot_id)
                    session_data["total_snapshots"] = len(session_data["snapshot_ids"])
                    session_data["updated_at"] = datetime.now().isoformat()
                    self._save_index()
                    self._save_session_metadata_file(session_id)
        
        return filepath

    def load_snapshot(self, snapshot_id: str, 
                     session_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Load a snapshot from storage
        
        Args:
            snapshot_id: Snapshot identifier
            session_id: Optional session ID
            
        Returns:
            Snapshot data with metadata or None if not found
        """
        if session_id:
            storage_path = self.sessions_dir / session_id
        else:
            storage_path = self.storage_dir / "unsorted"
        
        # Try all formats
        for ext in [".json", ".json.gz", ".jsonl"]:
            filepath = storage_path / f"{snapshot_id}{ext}"
            if filepath.exists():
                try:
                    if ext == ".json.gz":
                        with gzip.open(filepath, 'rt', encoding='utf-8') as f:
                            return json.load(f)
                    else:
                        with open(filepath, 'r') as f:
                            return json.load(f)
                except Exception as e:
                    print(f"Error loading snapshot: {e}")
                    return None
        
        return None

    def append_to_jsonl(self, snapshot_id: str, snapshot_data: Dict[str, Any],
                       metadata: SnapshotMetadata, 
                       session_id: str) -> Path:
        """Append snapshot to JSONL file for streaming storage
        
        Args:
            snapshot_id: Snapshot identifier
            snapshot_data: The snapshot data
            metadata: Snapshot metadata
            session_id: Session ID
            
        Returns:
            Path to JSONL file
        """
        storage_path = self.sessions_dir / session_id
        storage_path.mkdir(parents=True, exist_ok=True)
        
        jsonl_file = storage_path / f"{session_id}_snapshots.jsonl"
        
        # Prepare snapshot with metadata
        snapshot_entry = {
            "metadata": metadata.to_dict(),
            "snapshot": snapshot_data
        }
        
        # Append as new line
        with open(jsonl_file, 'a') as f:
            f.write(json.dumps(snapshot_entry) + '\n')
        
        # Update session index
        if session_id in self.session_index:
            session_data = self.session_index[session_id]
            if snapshot_id not in session_data["snapshot_ids"]:
                session_data["snapshot_ids"].append(snapshot_id)
                session_data["total_snapshots"] = len(session_data["snapshot_ids"])
                session_data["updated_at"] = datetime.now().isoformat()
                self._save_index()
                self._save_session_metadata_file(session_id)
        
        return jsonl_file

    def list_sessions(self, filter_tags: Optional[List[str]] = None) -> List[SessionMetadata]:
        """List all stored sessions
        
        Args:
            filter_tags: Optional list of tags to filter sessions
            
        Returns:
            List of SessionMetadata objects
        """
        sessions = []
        for session_id, session_data in self.session_index.items():
            sessions.append(SessionMetadata(**session_data))
        
        return sessions

    def list_snapshots(self, session_id: str) -> List[Dict[str, Any]]:
        """List all snapshots in a session
        
        Args:
            session_id: Session ID
            
        Returns:
            List of snapshot metadata dicts
        """
        if session_id not in self.session_index:
            return []
        
        session_data = self.session_index[session_id]
        snapshots = []
        
        for snapshot_id in session_data["snapshot_ids"]:
            snapshot = self.load_snapshot(snapshot_id, session_id)
            if snapshot and "metadata" in snapshot:
                snapshots.append(snapshot["metadata"])
        
        return snapshots

    def filter_snapshots(self, session_id: str, 
                        url_pattern: Optional[str] = None,
                        min_elements: int = 0) -> List[Dict[str, Any]]:
        """Filter snapshots by criteria
        
        Args:
            session_id: Session ID
            url_pattern: Optional URL pattern to match
            min_elements: Minimum element count filter
            
        Returns:
            List of matching snapshot metadata
        """
        snapshots = self.list_snapshots(session_id)
        filtered = []
        
        for snapshot_meta in snapshots:
            # URL filter
            if url_pattern and url_pattern not in snapshot_meta.get("url", ""):
                continue
            
            # Element count filter
            if snapshot_meta.get("element_count", 0) < min_elements:
                continue
            
            filtered.append(snapshot_meta)
        
        return filtered

    def get_session_stats(self, session_id: str) -> Dict[str, Any]:
        """Get statistics for a session
        
        Args:
            session_id: Session ID
            
        Returns:
            Dictionary with session statistics
        """
        if session_id not in self.session_index:
            return {}
        
        session = SessionMetadata(**self.session_index[session_id])
        snapshots = self.list_snapshots(session_id)
        
        total_elements = sum(s.get("element_count", 0) for s in snapshots)
        urls = list(set(s.get("url", "") for s in snapshots))
        
        return {
            "session_id": session_id,
            "name": session.name,
            "total_snapshots": len(snapshots),
            "total_elements": total_elements,
            "unique_urls": len(urls),
            "urls": urls,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "browser_type": session.browser_type
        }

    def delete_session(self, session_id: str, archive: bool = True) -> bool:
        """Delete a session (optionally archive it first)
        
        Args:
            session_id: Session ID
            archive: If True, move to archived directory instead of deleting
            
        Returns:
            True if successful
        """
        if session_id not in self.session_index:
            return False
        
        session_path = self.sessions_dir / session_id
        
        if archive and session_path.exists():
            archive_path = self.archived_dir / f"{session_id}_{datetime.now().timestamp()}"
            shutil.move(str(session_path), str(archive_path))
        elif session_path.exists():
            shutil.rmtree(session_path)
        
        del self.session_index[session_id]
        self._save_index()
        
        return True

    def export_session(self, session_id: str, output_file: str, 
                      format: str = "jsonl") -> Optional[Path]:
        """Export a session to file
        
        Args:
            session_id: Session ID
            output_file: Output file path
            format: Export format ('json', 'jsonl', 'gz')
            
        Returns:
            Path to exported file or None if failed
        """
        snapshots = self.list_snapshots(session_id)
        if not snapshots:
            return None
        
        output_path = Path(output_file)
        
        try:
            if format == "jsonl":
                # Export as JSONL
                with open(output_path, 'w') as f:
                    for snapshot_id in self.session_index[session_id]["snapshot_ids"]:
                        snapshot = self.load_snapshot(snapshot_id, session_id)
                        if snapshot:
                            f.write(json.dumps(snapshot) + '\n')
            elif format == "gz":
                # Export as compressed JSON
                with gzip.open(output_path, 'wt', encoding='utf-8') as f:
                    export_data = {
                        "session": self.session_index[session_id],
                        "snapshots": [
                            self.load_snapshot(snapshot_id, session_id)
                            for snapshot_id in self.session_index[session_id]["snapshot_ids"]
                        ]
                    }
                    json.dump(export_data, f, indent=2)
            else:  # JSON
                export_data = {
                    "session": self.session_index[session_id],
                    "snapshots": [
                        self.load_snapshot(snapshot_id, session_id)
                        for snapshot_id in self.session_index[session_id]["snapshot_ids"]
                    ]
                }
                with open(output_path, 'w') as f:
                    json.dump(export_data, f, indent=2)
            
            return output_path
        except Exception as e:
            print(f"Error exporting session: {e}")
            return None

    def import_session(self, import_file: str) -> Optional[str]:
        """Import a session from file
        
        Args:
            import_file: Path to import file (JSON or JSONL)
            
        Returns:
            Session ID if successful, None otherwise
        """
        try:
            import_path = Path(import_file)
            
            if import_path.suffix == ".jsonl":
                # Import from JSONL
                session_id = import_path.stem
                self.create_session(session_id, f"Imported from {import_path.name}")
                
                with open(import_path, 'r') as f:
                    for line in f:
                        entry = json.loads(line)
                        if "metadata" in entry and "snapshot" in entry:
                            meta_dict = entry["metadata"]
                            metadata = SnapshotMetadata(**meta_dict)
                            self.save_snapshot(
                                entry["snapshot"],
                                metadata,
                                session_id=session_id,
                                format="json"
                            )
                
                return session_id
            else:
                # Import from JSON
                with open(import_path, 'r') as f:
                    data = json.load(f)
                
                if "session" in data:
                    session_data = data["session"]
                    session_id = session_data["session_id"]
                    
                    # Create session
                    session = self.create_session(
                        session_id,
                        session_data.get("name", f"Imported session"),
                        session_data.get("browser_type", "chromium"),
                        session_data.get("user_agent", "")
                    )
                    
                    # Import snapshots
                    if "snapshots" in data:
                        for snapshot_entry in data["snapshots"]:
                            if "metadata" in snapshot_entry:
                                meta_dict = snapshot_entry["metadata"]
                                metadata = SnapshotMetadata(**meta_dict)
                                self.save_snapshot(
                                    snapshot_entry.get("snapshot", {}),
                                    metadata,
                                    session_id=session_id,
                                    format="json"
                                )
                    
                    return session_id
        except Exception as e:
            print(f"Error importing session: {e}")
            return None

    def get_storage_info(self) -> Dict[str, Any]:
        """Get storage statistics and information
        
        Returns:
            Dictionary with storage info
        """
        total_sessions = len(self.session_index)
        total_snapshots = sum(
            s.get("total_snapshots", 0) 
            for s in self.session_index.values()
        )
        
        storage_size = 0
        if self.storage_dir.exists():
            for item in self.storage_dir.rglob('*'):
                if item.is_file():
                    storage_size += item.stat().st_size
        
        return {
            "storage_dir": str(self.storage_dir),
            "total_sessions": total_sessions,
            "total_snapshots": total_snapshots,
            "storage_size_mb": round(storage_size / (1024 * 1024), 2),
            "storage_size_kb": round(storage_size / 1024, 2)
        }

    def save_enrichment(self, session_id: str, enrichment_data: dict) -> Optional[Path]:
        """Save enrichment data (roles + flow graph) for a session

        Args:
            session_id: Session identifier
            enrichment_data: Dict with element roles and/or flow analysis

        Returns:
            Path to enrichment file or None if failed
        """
        session_dir = self.sessions_dir / session_id
        if not session_dir.exists():
            return None
        enrichment_file = session_dir / "enrichment.json"
        try:
            with open(enrichment_file, 'w') as f:
                json.dump(enrichment_data, f, indent=2)
            return enrichment_file
        except Exception as e:
            print(f"Error saving enrichment: {e}")
            return None

    def load_enrichment(self, session_id: str) -> Optional[dict]:
        """Load enrichment data for a session

        Args:
            session_id: Session identifier

        Returns:
            Enrichment dict or None if not found
        """
        session_dir = self.sessions_dir / session_id
        enrichment_file = session_dir / "enrichment.json"
        if not enrichment_file.exists():
            return None
        try:
            with open(enrichment_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading enrichment: {e}")
            return None
