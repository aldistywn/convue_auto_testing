# End-to-End Flow: Web UI to Generated Test Cases

## Quick Summary

1. **User enters URL** → 2. **Starts recording** → 3. **Interacts with page** → 4. **Recording captures snapshots** → 5. **Clicks "Generate"** → 6. **AI analyzes & generates** → 7. **User gets test cases**

---

## Visual Flow Diagram

```
┌──────────────────────────────────────────────────────────────────┐
│                       WEB USER INTERFACE                          │
│  [Start Recording] [Stop Recording] [Generate Tests] [Export]     │
└────────────────────────────┬─────────────────────────────────────┘
                             │
                    HTTP Request/Response
                             │
┌────────────────────────────▼─────────────────────────────────────┐
│                      ui_server.py (BACKEND)                      │
│  • Receives HTTP requests                                         │
│  • Orchestrates all phases                                       │
│  • Returns JSON responses                                         │
└──┬──────────────────┬──────────────────┬────────────────────────┘
   │                  │                  │
   │ start            │ capture          │ generate
   │ recording        │ snapshot         │ tests
   │                  │                  │
   ▼                  ▼                  ▼
┌──────────────────────────────────────────────────────────────────┐
│  PHASE 1: Snapshot Recorder                                      │
│  └─ Captures Playwright elements                                 │
│     • Forms, buttons, inputs                                    │
│     • Metadata (selectors, roles, text)                         │
│     • Bounding boxes, attributes                                │
└──────────────────────────────────────────────────────────────────┘
                             │
                    save_snapshot()
                             │
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│  PHASE 2: Snapshot Storage                                       │
│  └─ Stores snapshots persistently                                │
│     • Create session                                             │
│     • Save snapshots to files                                   │
│     • Maintain index                                             │
│                                                                  │
│  Filesystem: snapshots/sessions/{session_id}/*.json             │
└──────────────────────────────────────────────────────────────────┘
                             │
              (When user clicks "Generate Tests")
                             │
                    load_snapshot()
                             │
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│  PHASE 3A: Snapshot Analyzer                                    │
│  └─ Analyzes snapshots                                          │
│     • extract_forms()                                           │
│     • extract_buttons()                                         │
│     • extract_inputs()                                          │
│     • extract_links()                                           │
│     • analyze_page_structure()                                  │
└──────────────────────────────────────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│  PHASE 3B: Test Case Generator                                  │
│  └─ Generates test cases                                        │
│     • Detects test scenarios                                   │
│     • Creates test steps                                        │
│     • Generates ConVue templates                               │
│                                                                 │
│  Outputs:                                                        │
│  • TestCase objects (JSON)                                      │
│  • JavaScript templates                                         │
│  • GeneratedTestSuite                                           │
└──────────────────────────────────────────────────────────────────┘
                             │
                      return as JSON
                             │
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│                 WEB USER INTERFACE (Updated)                     │
│  • Shows generated test cases                                    │
│  • Test preview                                                  │
│  • Template preview                                              │
│  [Download] [Copy] [Save]                                        │
└──────────────────────────────────────────────────────────────────┘
```

---

## Detailed Stage Breakdown

### STAGE 1: Start Recording

**User Action:**
```
Web UI Form:
  URL: [https://example.com/login    ]
  Name: [Login Test Recording       ]
  [START RECORDING]
```

**Backend Processing:**
```
POST /api/recording/start
{
  "url": "https://example.com/login",
  "name": "Login Test Recording"
}
    ↓
ui_server.py:
  session_id = storage.create_session(name)
    ↓
SnapshotStorage (Phase 2):
  Creates: snapshots/sessions/{session_id}/
  Creates: index entry
    ↓
Response:
{
  "session_id": "sess_abc123",
  "status": "recording"
}
```

**Web UI Result:**
- Session ID stored locally
- Target page loaded in iframe
- Snapshot capture ready
- Status: "Recording..."

---

### STAGE 2: Capture Snapshots

**User Interaction:**
```
1. Enters email: john@example.com
   → Snapshot captured (snap_001)

2. Enters password: pass123
   → Snapshot captured (snap_002)

3. Clicks submit button
   → Snapshot captured (snap_003)

4. Sees success message
   → Snapshot captured (snap_004)
```

**For Each Snapshot:**

```
Browser Event:
  Clicks input field
    ↓
Web UI JavaScript:
  Calls Playwright: page.snapshot()
    ↓
PHASE 1 - Snapshot Recorder:
  SnapshotRecorder.capture_page_snapshot()
  
  Extracts:
  • All form elements
    {
      selector: "input[type='email']",
      role: "textbox",
      accessible_name: "Email",
      text_content: "john@example.com",
      attributes: {type: "email", required: true},
      is_visible: true,
      is_enabled: true,
      bounding_box: {x: 100, y: 200, ...}
    }
  • All buttons
  • All links
  • Page hierarchy
  • Metadata
    ↓
POST /api/recording/capture
{
  "session_id": "sess_abc123",
  "url": "https://example.com/login",
  "snapshot": {
    "elements": [...],
    "page_title": "Login",
    "timestamp": 1234567890
  }
}
    ↓
ui_server.py:
  storage.save_snapshot(snapshot, session_id)
    ↓
PHASE 2 - Snapshot Storage:
  Saves: snapshots/sessions/sess_abc123/snap_001.json
  Updates: snapshots/index/sessions_index.json
    ↓
Response:
{
  "snapshot_id": "snap_001",
  "status": "saved"
}
```

**Result:**
- Multiple snapshots stored (snap_001, snap_002, snap_003, snap_004)
- Session index updated
- Files on disk: `snapshots/sessions/sess_abc123/snap_00X.json`

---

### STAGE 3: Stop Recording

**User Action:**
```
[STOP RECORDING]
```

**Backend:**
```
POST /api/recording/stop
{
  "session_id": "sess_abc123"
}
    ↓
ui_server.py:
  storage.mark_session_complete(session_id)
    ↓
Response:
{
  "session_id": "sess_abc123",
  "snapshot_count": 4,
  "status": "stopped"
}
```

**Web UI:**
- Shows summary: "Captured 4 snapshots"
- Lists all snapshots
- Enables "Generate Tests" button

---

### STAGE 4: Generate Test Cases

**User Action:**
```
Select Snapshots:
  ☑ snap_001 (Email entry)
  ☑ snap_002 (Password entry)
  ☑ snap_003 (Submit)
  ☑ snap_004 (Success)

Options:
  Test Type: [Functional ▼]
  Priority: [High ▼]
  
[GENERATE TEST CASES]
```

**Backend Processing:**

```
POST /api/generate/test-cases
{
  "session_id": "sess_abc123",
  "snapshot_ids": ["snap_001", "snap_002", "snap_003", "snap_004"],
  "options": {"test_type": "functional", "priority": "high"}
}
    ↓
ui_server.py:
  for each snapshot_id:
    snapshot = storage.load_snapshot(snapshot_id, session_id)
    
    Each snapshot loaded from:
    snapshots/sessions/sess_abc123/snap_00X.json
    ↓
PHASE 3A - Snapshot Analyzer:
  analyzer = SnapshotAnalyzer(snapshot)
  
  Extracts:
  • forms = analyzer.extract_forms()
    → Finds 1 form with 2 inputs, 1 button
  
  • buttons = analyzer.extract_buttons()
    → Finds 1 submit button
  
  • inputs = analyzer.extract_inputs()
    → Finds email input, password input
  
  • links = analyzer.extract_links()
    → Finds "Forgot password" link
  
  • page_structure = analyzer.analyze_page_structure()
    → Returns {forms: 1, buttons: 1, inputs: 2, links: 1}
  
  • scenarios = analyzer.generate_scenarios()
    → Returns list of test scenarios
    ↓
PHASE 3B - Test Case Generator:
  generator = TestCaseGenerator()
  suite = generator.generate_from_snapshot(snapshot)
  
  Generates 3 Test Cases:
  
  TestCase 1: Form Submission
  ├─ name: "User Login"
  ├─ description: "Test user login functionality"
  ├─ priority: "high"
  ├─ steps: [
  │   {action: "verify", target: "form", expected: "visible"},
  │   {action: "fill", target: "input[email]", value: "test@ex.com"},
  │   {action: "fill", target: "input[password]", value: "pass123"},
  │   {action: "click", target: "button[submit]", expected: "form_submitted"},
  │   {action: "verify", target: ".success-message", expected: "visible"}
  │ ]
  
  TestCase 2: Navigation
  ├─ name: "Forgot Password Link"
  ├─ description: "Navigate via forgot password link"
  ├─ priority: "medium"
  ├─ steps: [
  │   {action: "click", target: "a[href*=forgot]"},
  │   {action: "verify", target: "current_url", expected: "*forgot*"}
  │ ]
  
  TestCase 3: Smoke Test
  ├─ name: "Page Elements Visible"
  ├─ description: "Smoke test - verify all elements visible"
  ├─ priority: "high"
  ├─ steps: [
  │   {action: "verify", target: "form", expected: "visible"},
  │   {action: "verify", target: "input[email]", expected: "visible"},
  │   {action: "verify", target: "button[submit]", expected: "visible"}
  │ ]
    ↓
  For each TestCase:
    template = generator.generate_convue_template(test_case)
    
    Returns JavaScript:
    ```javascript
    describe('Login Test Suite', () => {
      it('should test user login functionality', async () => {
        const page = await browser.newPage();
        await page.goto('https://example.com/login');
        const form = page.locator('form[data-testid="login"]');
        await expect(form).toBeVisible();
        await page.fill('input[type="email"]', 'test@example.com');
        await page.fill('input[type="password"]', 'pass123');
        await page.click('button[type="submit"]');
        await expect(page.locator('.success-message')).toBeVisible();
        await page.close();
      });
    });
    ```
    ↓
  suite = GeneratedTestSuite(
    suite_id="suite_abc123",
    name="Login Test Suite",
    test_cases=[TestCase1, TestCase2, TestCase3],
    url="https://example.com/login"
  )
    ↓
Response as JSON:
{
  "status": "success",
  "suite_id": "suite_abc123",
  "test_cases": [
    {
      "id": "test_001",
      "name": "User Login",
      "priority": "high",
      "steps": [...]
    },
    ...
  ],
  "templates": {
    "test_001": "javascript code...",
    "test_002": "javascript code...",
    "test_003": "javascript code..."
  }
}
```

---

### STAGE 5: Display Results

**Web UI Shows:**

```
┌────────────────────────────────────────┐
│ Generated Test Suite: Login Test Suite │
│ Suite ID: suite_abc123                 │
│ Total Tests: 3                         │
└────────────────────────────────────────┘

Test Case 1: User Login
├─ Type: Functional
├─ Priority: HIGH
├─ Steps: 5
├─ [Preview] [Copy] [Edit]

Test Case 2: Forgot Password Link
├─ Type: Functional
├─ Priority: MEDIUM
├─ Steps: 2
├─ [Preview] [Copy] [Edit]

Test Case 3: Page Elements Visible
├─ Type: Smoke
├─ Priority: HIGH
├─ Steps: 3
├─ [Preview] [Copy] [Edit]

[Download as ZIP] [Download JSON] [Copy All]
```

---

### STAGE 6: Export/Use Tests

**Export Options:**

```
Option 1: Download as JavaScript Files
  test_001_user_login.spec.js
  test_002_forgot_password.spec.js
  test_003_smoke_test.spec.js
  manifest.json
  → Zip file ready to import

Option 2: Download as JSON
  suite_abc123.json (all test metadata)
  → Parse and convert to any format

Option 3: Copy to Clipboard
  Copy single test JavaScript template
  → Paste into IDE

Option 4: Save to Project
  UI integrates with project structure
  → Save directly to test folder
```

---

## Data Flow Summary

```
INPUT:
  URL + User Interactions

↓ Phase 1 (Recorder)

SNAPSHOTS:
  Captured page elements with metadata
  
↓ Phase 2 (Storage)

STORED DATA:
  Persisted in filesystem
  Indexed for quick access
  
↓ Phase 3 (Generator)

TEST CASES:
  Analyzed snapshots
  Generated scenarios
  Created templates
  
↓ Phase 4 (UI - To be implemented)

OUTPUT:
  JavaScript test files
  JSON metadata
  Ready for project use
```

---

## HTTP Endpoints (Phase 4 to Implement)

### Recording Endpoints
```
POST /api/recording/start
  Input: {url, name, description}
  Output: {session_id, status}
  
POST /api/recording/capture
  Input: {session_id, url, snapshot}
  Output: {snapshot_id, status}
  
POST /api/recording/stop
  Input: {session_id}
  Output: {session_id, snapshot_count, status}
```

### Generation Endpoints
```
POST /api/generate/test-cases
  Input: {session_id, snapshot_ids, options}
  Output: {suite_id, test_cases, templates}
  
GET /api/generated-tests/{suite_id}
  Output: {suite, test_cases, templates}
  
POST /api/generated-tests/export
  Input: {suite_id, format}
  Output: File download (ZIP, JSON, JS)
```

---

## Performance Expectations

| Operation | Time |
|-----------|------|
| Capture page (Phase 1) | ~100ms |
| Save snapshot (Phase 2) | ~10ms |
| Analyze snapshot (Phase 3) | <10ms |
| Generate test (Phase 3) | <5ms |
| Generate template (Phase 3) | <2ms |
| **Total for 4 snapshots** | **~600ms** |
| **Generate tests (4 snapshots → 3 tests)** | **~50ms** |

---

## Error Handling

```
Possible Errors:

1. URL not accessible
   → User sees: "Cannot load page"
   → Backend retries, shows error

2. No elements captured
   → User sees: "Page not properly loaded"
   → Suggest trying again

3. Generation fails
   → User sees: "Could not generate tests"
   → Shows error log for debugging

4. Export fails
   → User sees: "Download failed"
   → Retry option available

All errors logged for debugging
```

---

## Key Design Decisions

1. **Stateless API**: Each request is independent (session_id tracks state)
2. **Streaming Capture**: Snapshots captured incrementally (not all at once)
3. **Batch Generation**: All snapshots analyzed together for better test creation
4. **Template Generation**: ConVue format chosen for universal compatibility
5. **File-based Storage**: Simple, fast, easy to manage (vs database)

---

## Ready for Phase 4

This architecture is production-ready. Phase 4 will:
1. Implement HTTP endpoints
2. Create web UI components
3. Add real-time feedback
4. Handle user interactions
5. Manage sessions and exports

All underlying phases (1-3) are complete and tested! ✅
