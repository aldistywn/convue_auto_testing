"""
Tests for Snapshot to Test Case Generator

Tests snapshot analysis, test case generation, and ConVue template creation.
"""

import pytest
import json
import tempfile
import os
from pathlib import Path
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from utils.snapshot_to_testcase_generator import (
    TestStep, TestCase, GeneratedTestSuite,
    SnapshotAnalyzer, TestCaseGenerator,
    SnapshotToTestCaseConverter
)


@pytest.fixture
def sample_snapshot():
    """Sample snapshot data for testing"""
    return {
        "elements": [
            {
                "selector": "input[type='email']",
                "tag_name": "INPUT",
                "role": "textbox",
                "text_content": "",
                "accessible_name": "Email",
                "attributes": {"type": "email", "placeholder": "Enter email"}
            },
            {
                "selector": "input[type='password']",
                "tag_name": "INPUT",
                "role": "textbox",
                "text_content": "",
                "accessible_name": "Password",
                "attributes": {"type": "password", "placeholder": "Enter password"}
            },
            {
                "selector": "button[type='submit']",
                "tag_name": "BUTTON",
                "role": "button",
                "text_content": "Login",
                "attributes": {"type": "submit"}
            },
            {
                "selector": "a[href='/signup']",
                "tag_name": "A",
                "role": "link",
                "text_content": "Sign Up",
                "attributes": {"href": "/signup", "target": "_self"}
            }
        ],
        "page_structure": {
            "headings": 1,
            "forms": 1,
            "inputs": 2,
            "buttons": 1,
            "links": 1,
            "images": 0,
            "tables": 0
        }
    }


class TestTestStep:
    """Test TestStep dataclass"""

    def test_teststep_creation(self):
        """Test creating a test step"""
        step = TestStep(
            action="click",
            target="button.submit",
            expected="form_submitted",
            description="Click submit button"
        )
        
        assert step.action == "click"
        assert step.target == "button.submit"
        assert step.expected == "form_submitted"

    def test_teststep_to_dict(self):
        """Test converting step to dict"""
        step = TestStep(
            action="fill",
            target="input[name='email']",
            value="test@example.com",
            description="Fill email field"
        )
        
        step_dict = step.to_dict()
        
        assert step_dict["action"] == "fill"
        assert step_dict["value"] == "test@example.com"
        assert "description" in step_dict


class TestTestCase:
    """Test TestCase dataclass"""

    def test_testcase_creation(self):
        """Test creating a test case"""
        test_case = TestCase(
            name="Login Test",
            description="Test user login functionality",
            priority="high"
        )
        
        assert test_case.name == "Login Test"
        assert test_case.priority == "high"
        assert len(test_case.steps) == 0

    def test_testcase_with_steps(self):
        """Test test case with steps"""
        steps = [
            TestStep(action="fill", target="email", value="test@example.com"),
            TestStep(action="fill", target="password", value="password123"),
            TestStep(action="click", target="button", expected="logged_in")
        ]
        
        test_case = TestCase(
            name="Login",
            description="Login test",
            steps=steps
        )
        
        assert len(test_case.steps) == 3

    def test_testcase_to_dict(self):
        """Test converting test case to dict"""
        test_case = TestCase(
            name="Test",
            description="Description",
            tags=["smoke", "critical"],
            priority="high"
        )
        
        tc_dict = test_case.to_dict()
        
        assert tc_dict["name"] == "Test"
        assert "smoke" in tc_dict["tags"]
        assert tc_dict["priority"] == "high"


class TestGeneratedTestSuite:
    """Test GeneratedTestSuite dataclass"""

    def test_suite_creation(self):
        """Test creating a test suite"""
        suite = GeneratedTestSuite(
            suite_id="suite_001",
            name="Login Suite",
            url="https://example.com/login"
        )
        
        assert suite.suite_id == "suite_001"
        assert suite.name == "Login Suite"
        assert len(suite.test_cases) == 0

    def test_suite_with_test_cases(self):
        """Test suite with multiple test cases"""
        test_cases = [
            TestCase(name="Test 1", description="Desc 1"),
            TestCase(name="Test 2", description="Desc 2")
        ]
        
        suite = GeneratedTestSuite(
            suite_id="suite_001",
            name="Suite",
            test_cases=test_cases
        )
        
        assert len(suite.test_cases) == 2

    def test_suite_to_dict(self):
        """Test converting suite to dict"""
        suite = GeneratedTestSuite(
            suite_id="suite_001",
            name="Suite",
            url="https://example.com"
        )
        
        suite_dict = suite.to_dict()
        
        assert suite_dict["suite_id"] == "suite_001"
        assert "created_at" in suite_dict
        assert suite_dict["total_test_cases"] == 0


class TestSnapshotAnalyzer:
    """Test snapshot analysis"""

    def test_analyzer_initialization(self, sample_snapshot):
        """Test initializing analyzer"""
        analyzer = SnapshotAnalyzer(sample_snapshot)
        
        assert len(analyzer.elements) == 4
        assert analyzer.page_structure["inputs"] == 2

    def test_extract_forms(self, sample_snapshot):
        """Test extracting form elements"""
        analyzer = SnapshotAnalyzer(sample_snapshot)
        forms = analyzer.extract_forms()
        
        assert len(forms) > 0
        assert any(f.get("type") == "email" for f in forms)

    def test_extract_buttons(self, sample_snapshot):
        """Test extracting button elements"""
        analyzer = SnapshotAnalyzer(sample_snapshot)
        buttons = analyzer.extract_buttons()
        
        assert len(buttons) > 0
        assert len(buttons) > 0  # Has extracted buttons

    def test_extract_inputs(self, sample_snapshot):
        """Test extracting input fields"""
        analyzer = SnapshotAnalyzer(sample_snapshot)
        inputs = analyzer.extract_inputs()
        
        assert len(inputs) == 2
        assert any(i.get("type") == "email" for i in inputs)

    def test_extract_links(self, sample_snapshot):
        """Test extracting links"""
        analyzer = SnapshotAnalyzer(sample_snapshot)
        links = analyzer.extract_links()
        
        assert len(links) > 0
        assert any("signup" in l.get("href", "").lower() for l in links)

    def test_analyze_page_structure(self, sample_snapshot):
        """Test analyzing page structure"""
        analyzer = SnapshotAnalyzer(sample_snapshot)
        structure = analyzer.analyze_page_structure()
        
        assert structure["forms"] == 1
        assert structure["inputs"] == 2
        assert structure["total_elements"] == 4

    def test_generate_scenarios(self, sample_snapshot):
        """Test generating scenarios from snapshot"""
        analyzer = SnapshotAnalyzer(sample_snapshot)
        scenarios = analyzer.generate_scenarios()
        
        assert len(scenarios) > 0
        scenario_names = [s["name"] for s in scenarios]
        assert "Form Submission" in scenario_names


class TestTestCaseGenerator:
    """Test test case generation"""

    def test_generator_initialization(self):
        """Test initializing generator"""
        generator = TestCaseGenerator()
        
        assert generator.gemma_api_key is None

    def test_generate_from_snapshot(self, sample_snapshot):
        """Test generating test cases from snapshot"""
        generator = TestCaseGenerator()
        suite = generator.generate_from_snapshot(
            sample_snapshot,
            url="https://example.com/login",
            use_mock=True
        )
        
        assert suite.url == "https://example.com/login"
        assert len(suite.test_cases) > 0

    def test_generated_test_cases_have_steps(self, sample_snapshot):
        """Test that generated test cases have steps"""
        generator = TestCaseGenerator()
        suite = generator.generate_from_snapshot(sample_snapshot, use_mock=True)
        
        # Check each test case has steps
        for test_case in suite.test_cases:
            assert len(test_case.steps) > 0
            # Each step should have action and target
            for step in test_case.steps:
                assert step.action in ["fill", "click", "verify", "navigate"]
                assert step.target

    def test_generate_form_submission_steps(self, sample_snapshot):
        """Test generating form submission steps"""
        generator = TestCaseGenerator()
        analyzer = SnapshotAnalyzer(sample_snapshot)
        
        steps = generator._generate_form_submission_steps(analyzer)
        
        assert len(steps) > 0
        # Should have fill, click, and/or verify steps
        actions = [s.action for s in steps]
        assert "fill" in actions or "click" in actions

    def test_generate_navigation_steps(self, sample_snapshot):
        """Test generating navigation steps"""
        generator = TestCaseGenerator()
        analyzer = SnapshotAnalyzer(sample_snapshot)
        
        steps = generator._generate_navigation_steps(analyzer)
        
        assert len(steps) > 0
        assert any(s.action == "click" for s in steps)

    def test_generate_visibility_steps(self, sample_snapshot):
        """Test generating visibility steps"""
        generator = TestCaseGenerator()
        analyzer = SnapshotAnalyzer(sample_snapshot)
        
        steps = generator._generate_visibility_steps(analyzer)
        
        assert len(steps) > 0
        assert all(s.action == "verify" for s in steps)
        assert all(s.expected == "visible" for s in steps)

    def test_save_test_suite(self, sample_snapshot):
        """Test saving test suite to file"""
        generator = TestCaseGenerator()
        suite = generator.generate_from_snapshot(sample_snapshot)
        
        with tempfile.TemporaryDirectory() as tmpdir:
            output_file = os.path.join(tmpdir, "suite.json")
            saved_path = generator.save_test_suite(suite, output_file)
            
            assert Path(saved_path).exists()
            
            # Verify file contents
            with open(saved_path, 'r') as f:
                saved_data = json.load(f)
            
            assert saved_data["suite_id"] == suite.suite_id

    def test_generate_convue_template(self, sample_snapshot):
        """Test generating ConVue template"""
        generator = TestCaseGenerator()
        suite = generator.generate_from_snapshot(sample_snapshot)
        
        if suite.test_cases:
            test_case = suite.test_cases[0]
            template = generator.generate_convue_template(test_case)
            
            assert "describe" in template
            assert "it(" in template
            assert test_case.name in template


class TestSnapshotToTestCaseConverter:
    """Test main converter"""

    def test_converter_initialization(self):
        """Test initializing converter"""
        converter = SnapshotToTestCaseConverter()
        
        assert converter.generator is not None

    def test_convert_snapshot(self, sample_snapshot):
        """Test converting a single snapshot"""
        converter = SnapshotToTestCaseConverter()
        suite = converter.convert_snapshot(
            sample_snapshot,
            url="https://example.com/login"
        )
        
        assert suite.url == "https://example.com/login"
        assert len(suite.test_cases) > 0

    def test_convert_snapshot_with_output(self, sample_snapshot):
        """Test converting snapshot and saving output"""
        converter = SnapshotToTestCaseConverter()
        
        with tempfile.TemporaryDirectory() as tmpdir:
            suite = converter.convert_snapshot(
                sample_snapshot,
                url="https://example.com/login",
                output_dir=tmpdir
            )
            
            # Check files were created
            suite_file = os.path.join(tmpdir, f"{suite.suite_id}_suite.json")
            assert Path(suite_file).exists()

    def test_batch_convert_snapshots(self, sample_snapshot):
        """Test batch converting multiple snapshots"""
        converter = SnapshotToTestCaseConverter()
        
        snapshots = [sample_snapshot, sample_snapshot]
        urls = [
            "https://example.com/page1",
            "https://example.com/page2"
        ]
        
        suites = converter.batch_convert_snapshots(snapshots, urls)
        
        assert len(suites) == 2


class TestIntegration:
    """Integration tests"""

    def test_end_to_end_conversion(self, sample_snapshot):
        """Test complete conversion pipeline"""
        converter = SnapshotToTestCaseConverter()
        
        suite = converter.convert_snapshot(
            sample_snapshot,
            url="https://example.com/test"
        )
        
        # Verify suite structure
        assert suite.suite_id is not None
        assert suite.name is not None
        assert suite.created_at is not None
        
        # Verify test cases
        assert len(suite.test_cases) > 0
        for test_case in suite.test_cases:
            assert test_case.name
            assert test_case.description
            assert len(test_case.steps) > 0

    def test_full_pipeline_with_save(self, sample_snapshot):
        """Test full pipeline with file saving"""
        converter = SnapshotToTestCaseConverter()
        
        with tempfile.TemporaryDirectory() as tmpdir:
            suite = converter.convert_snapshot(
                sample_snapshot,
                url="https://example.com",
                output_dir=tmpdir
            )
            
            # Verify files exist
            files = os.listdir(tmpdir)
            assert len(files) > 0
            
            # Verify JSON is valid
            json_files = [f for f in files if f.endswith('.json')]
            assert len(json_files) > 0
            
            for json_file in json_files:
                with open(os.path.join(tmpdir, json_file), 'r') as f:
                    data = json.load(f)
                    assert "suite_id" in data or "test_cases" in data


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
