"""Tests for pipeline state. Ensures crash recovery works."""
import json
import tempfile
from pathlib import Path

from pipeline_state import PipelineStateManager, TierState


class TestPipelineStateManager:
    """Test suite for PipelineStateManager."""

    def test_init_new_cycle(self):
        """Should initialize a new cycle."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = PipelineStateManager(Path(tmpdir))

            symbols = ["RELIANCE", "HCLTECH", "INFY"]
            state = manager.init_cycle("tier_1", "cycle_001", symbols)

            assert state.cycle_id == "cycle_001"
            assert len(state.completed_symbols) == 0
            assert len(state.failed_symbols) == 0
            assert state.status == "running"

    def test_resume_existing_cycle(self):
        """Should resume an existing cycle from checkpoint."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = PipelineStateManager(Path(tmpdir))

            symbols = ["RELIANCE", "HCLTECH", "INFY"]

            # Create first time
            state1 = manager.init_cycle("tier_1", "cycle_001", symbols)
            manager.mark_completed("tier_1", "RELIANCE")
            manager.mark_completed("tier_1", "HCLTECH")

            # "Crash" and resume
            state2 = manager.init_cycle("tier_1", "cycle_001", symbols)

            # Should have same cycle_id and completed symbols preserved
            assert state2.cycle_id == state1.cycle_id
            assert "RELIANCE" in state2.completed_symbols
            assert "HCLTECH" in state2.completed_symbols
            assert "INFY" not in state2.completed_symbols

    def test_mark_completed(self):
        """Should mark a symbol as completed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = PipelineStateManager(Path(tmpdir))

            symbols = ["RELIANCE", "HCLTECH"]
            state = manager.init_cycle("tier_1", "cycle_001", symbols)

            manager.mark_completed("tier_1", "RELIANCE")

            # Reload from disk
            state = manager.load_state("tier_1")
            assert "RELIANCE" in state.completed_symbols
            assert "HCLTECH" not in state.completed_symbols

    def test_mark_failed(self):
        """Should mark a symbol as failed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = PipelineStateManager(Path(tmpdir))

            symbols = ["RELIANCE", "HCLTECH"]
            state = manager.init_cycle("tier_1", "cycle_001", symbols)

            manager.mark_failed("tier_1", "RELIANCE")

            # Reload from disk
            state = manager.load_state("tier_1")
            assert "RELIANCE" in state.failed_symbols
            assert "HCLTECH" not in state.failed_symbols

    def test_move_from_completed_to_failed(self):
        """Should move symbol from completed to failed if marked failed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = PipelineStateManager(Path(tmpdir))

            symbols = ["RELIANCE"]
            manager.init_cycle("tier_1", "cycle_001", symbols)

            manager.mark_completed("tier_1", "RELIANCE")
            state = manager.load_state("tier_1")
            assert "RELIANCE" in state.completed_symbols
            assert "RELIANCE" not in state.failed_symbols

            # Now mark as failed
            manager.mark_failed("tier_1", "RELIANCE")
            state = manager.load_state("tier_1")
            assert "RELIANCE" not in state.completed_symbols
            assert "RELIANCE" in state.failed_symbols

    def test_atomic_write(self):
        """Writes should be atomic (temp file + replace)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            state_dir = Path(tmpdir)
            manager = PipelineStateManager(state_dir)

            symbols = ["RELIANCE", "HCLTECH"]
            manager.init_cycle("tier_1", "cycle_001", symbols)
            manager.mark_completed("tier_1", "RELIANCE")

            # File should exist and be valid JSON
            state_file = state_dir / "pipeline_state_tier_1.json"
            assert state_file.exists()

            # Should be valid JSON
            with open(state_file, "r") as f:
                data = json.load(f)
            assert data["cycle_id"] == "cycle_001"

    def test_corrupt_file_handling(self):
        """Should handle corrupt state files gracefully."""
        with tempfile.TemporaryDirectory() as tmpdir:
            state_dir = Path(tmpdir)
            manager = PipelineStateManager(state_dir)

            # Create a corrupt file
            state_file = state_dir / "pipeline_state_tier_1.json"
            with open(state_file, "w") as f:
                f.write("{ invalid json")

            # Should return None for corrupt file
            state = manager.load_state("tier_1")
            assert state is None

    def test_get_pending_symbols(self):
        """Should return only pending (not completed) symbols."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = PipelineStateManager(Path(tmpdir))

            symbols = ["RELIANCE", "HCLTECH", "INFY", "WIPRO"]
            manager.init_cycle("tier_1", "cycle_001", symbols)
            manager.mark_completed("tier_1", "RELIANCE")
            manager.mark_completed("tier_1", "HCLTECH")

            pending = manager.get_pending_symbols("tier_1", symbols)

            assert "RELIANCE" not in pending
            assert "HCLTECH" not in pending
            assert "INFY" in pending
            assert "WIPRO" in pending
            assert len(pending) == 2

    def test_pending_includes_failed(self):
        """Pending symbols should include failed ones (for retry)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = PipelineStateManager(Path(tmpdir))

            symbols = ["RELIANCE", "HCLTECH"]
            manager.init_cycle("tier_1", "cycle_001", symbols)
            manager.mark_failed("tier_1", "RELIANCE")

            pending = manager.get_pending_symbols("tier_1", symbols)

            # Failed symbol is still pending (for retry)
            assert "RELIANCE" in pending

    def test_complete_cycle(self):
        """Should mark cycle as completed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = PipelineStateManager(Path(tmpdir))

            symbols = ["RELIANCE", "HCLTECH"]
            manager.init_cycle("tier_1", "cycle_001", symbols)
            manager.mark_completed("tier_1", "RELIANCE")
            manager.mark_completed("tier_1", "HCLTECH")
            manager.complete_cycle("tier_1")

            state = manager.load_state("tier_1")
            assert state.status == "completed"

    def test_get_summary(self):
        """Should return cycle summary."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = PipelineStateManager(Path(tmpdir))

            symbols = ["RELIANCE", "HCLTECH", "INFY"]
            manager.init_cycle("tier_1", "cycle_001", symbols)
            manager.mark_completed("tier_1", "RELIANCE")
            manager.mark_failed("tier_1", "HCLTECH")

            summary = manager.get_summary("tier_1")

            assert summary["tier"] == "tier_1"
            assert summary["cycle_id"] == "cycle_001"
            assert summary["completed"] == 1
            assert summary["failed"] == 1
            assert summary["status"] == "running"

    def test_state_isolation_per_tier(self):
        """Each tier should have its own isolated state."""
        with tempfile.TemporaryDirectory() as tmpdir:
            manager = PipelineStateManager(Path(tmpdir))

            symbols_t1 = ["RELIANCE", "HCLTECH"]
            symbols_t2 = ["NAUKRI", "AXIS"]

            manager.init_cycle("tier_1", "cycle_001_t1", symbols_t1)
            manager.init_cycle("tier_2", "cycle_001_t2", symbols_t2)

            manager.mark_completed("tier_1", "RELIANCE")
            manager.mark_completed("tier_2", "NAUKRI")

            state_t1 = manager.load_state("tier_1")
            state_t2 = manager.load_state("tier_2")

            # Tier 1 should have only RELIANCE completed
            assert "RELIANCE" in state_t1.completed_symbols
            assert "NAUKRI" not in state_t1.completed_symbols

            # Tier 2 should have only NAUKRI completed
            assert "NAUKRI" in state_t2.completed_symbols
            assert "RELIANCE" not in state_t2.completed_symbols
