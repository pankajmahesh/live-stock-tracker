"""Atomic checkpoint for pipeline state. Enables crash recovery and resume."""
import json
import os
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Set
from dataclasses import dataclass, asdict
from datetime import datetime


@dataclass
class TierState:
    """State for a single tier cycle."""
    tier_name: str
    cycle_id: str
    completed_symbols: List[str]
    failed_symbols: List[str]
    last_run: str  # ISO timestamp
    status: str  # "running" | "completed" | "failed"

    def to_dict(self) -> Dict:
        """Convert to dict for JSON serialization."""
        return asdict(self)

    @staticmethod
    def from_dict(data: Dict) -> "TierState":
        """Load from dict."""
        return TierState(**data)


class PipelineStateManager:
    """Manages atomic state checkpointing. Survives process crashes."""

    def __init__(self, state_dir: Optional[Path] = None):
        """Initialize state manager.

        Args:
            state_dir: Directory for state files. Defaults to assets/data/
        """
        if state_dir is None:
            state_dir = Path(__file__).parent / "data"
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)

    def _get_state_path(self, tier_name: str) -> Path:
        """Get path for tier state file."""
        return self.state_dir / f"pipeline_state_{tier_name}.json"

    def load_state(self, tier_name: str) -> Optional[TierState]:
        """Load state from file. Returns None if file doesn't exist or is corrupt."""
        path = self._get_state_path(tier_name)
        if not path.exists():
            return None

        try:
            with open(path, "r") as f:
                data = json.load(f)
            return TierState.from_dict(data)
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            # Corrupt file - log and return None
            print(f"WARNING: Corrupt state file {path}: {e}")
            return None

    def save_state(self, state: TierState) -> None:
        """Atomically save state to file."""
        path = self._get_state_path(state.tier_name)

        # Write to temp file in same directory, then atomic rename
        temp_fd, temp_path = tempfile.mkstemp(dir=self.state_dir, suffix=".tmp")
        try:
            with os.fdopen(temp_fd, "w") as f:
                json.dump(state.to_dict(), f, indent=2)
            # Atomic replace
            os.replace(temp_path, path)
        except Exception:
            # Clean up temp file on error
            try:
                os.unlink(temp_path)
            except OSError:
                pass
            raise

    def init_cycle(self, tier_name: str, cycle_id: str, symbols: List[str]) -> TierState:
        """Initialize a new cycle. Returns new state or loaded state if cycle already exists."""
        state = self.load_state(tier_name)

        # If state exists and is for same cycle, return it (resume)
        if state and state.cycle_id == cycle_id:
            print(f"Resuming {tier_name} cycle {cycle_id}: {len(state.completed_symbols)} done, {len(state.failed_symbols)} failed")
            return state

        # New cycle
        state = TierState(
            tier_name=tier_name,
            cycle_id=cycle_id,
            completed_symbols=[],
            failed_symbols=[],
            last_run=datetime.utcnow().isoformat(),
            status="running"
        )
        self.save_state(state)
        return state

    def mark_completed(self, tier_name: str, symbol: str) -> None:
        """Mark a symbol as successfully completed."""
        state = self.load_state(tier_name)
        if state is None:
            raise ValueError(f"No state for {tier_name}")

        if symbol not in state.completed_symbols:
            state.completed_symbols.append(symbol)
        # Remove from failed if it was there
        if symbol in state.failed_symbols:
            state.failed_symbols.remove(symbol)

        state.last_run = datetime.utcnow().isoformat()
        self.save_state(state)

    def mark_failed(self, tier_name: str, symbol: str) -> None:
        """Mark a symbol as failed."""
        state = self.load_state(tier_name)
        if state is None:
            raise ValueError(f"No state for {tier_name}")

        if symbol not in state.failed_symbols:
            state.failed_symbols.append(symbol)
        # Remove from completed if it was there
        if symbol in state.completed_symbols:
            state.completed_symbols.remove(symbol)

        state.last_run = datetime.utcnow().isoformat()
        self.save_state(state)

    def complete_cycle(self, tier_name: str) -> None:
        """Mark cycle as completed."""
        state = self.load_state(tier_name)
        if state is None:
            raise ValueError(f"No state for {tier_name}")

        state.status = "completed"
        state.last_run = datetime.utcnow().isoformat()
        self.save_state(state)

    def get_pending_symbols(self, tier_name: str, all_symbols: List[str]) -> List[str]:
        """Get symbols that still need processing in current cycle."""
        state = self.load_state(tier_name)
        if state is None:
            return all_symbols

        completed_set = set(state.completed_symbols)
        return [s for s in all_symbols if s not in completed_set]

    def get_summary(self, tier_name: str) -> Optional[Dict]:
        """Get summary of cycle state."""
        state = self.load_state(tier_name)
        if state is None:
            return None

        return {
            "tier": state.tier_name,
            "cycle_id": state.cycle_id,
            "completed": len(state.completed_symbols),
            "failed": len(state.failed_symbols),
            "last_run": state.last_run,
            "status": state.status,
        }


# Global instance
_manager: Optional[PipelineStateManager] = None


def get_state_manager(state_dir: Optional[Path] = None) -> PipelineStateManager:
    """Get or create the global state manager."""
    global _manager
    if _manager is None:
        _manager = PipelineStateManager(state_dir)
    return _manager
