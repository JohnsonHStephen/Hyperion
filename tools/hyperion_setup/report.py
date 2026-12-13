from dataclasses import dataclass
from typing import List, Optional


class SetupError(Exception):
    """A step failed in a way the user has to act on."""


@dataclass(frozen=True)
class Entry:
    label: str
    status: str
    detail: str


class Report:
    def __init__(self) -> None:
        self.entries: List[Entry] = []

    def ok(self, label: str, detail: str = "") -> None:
        if any(entry.label == label and entry.status == "changed" for entry in self.entries):
            return
        self._record(Entry(label, "ok", detail))

    def changed(self, label: str, detail: str = "") -> None:
        self._record(Entry(label, "changed", detail))

    def warn(self, label: str, detail: str = "") -> None:
        self._record(Entry(label, "warning", detail))

    def _record(self, entry: Entry) -> None:
        self.entries = [existing for existing in self.entries if existing.label != entry.label]
        self.entries.append(entry)

    def satisfied(self) -> List[Entry]:
        return [entry for entry in self.entries if entry.status == "ok"]

    def print_summary(self, headline: Optional[str], next_step: str) -> None:
        rule = "=" * 64
        print(f"\n{rule}\nSummary\n{rule}")
        for entry in self.entries:
            detail = f" - {entry.detail}" if entry.detail else ""
            print(f"  [{entry.status:^8}] {entry.label}{detail}")
        print(f"\n{headline}" if headline else f"\nSuccess. {next_step}")


report = Report()
