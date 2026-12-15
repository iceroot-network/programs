import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate import validate


def blank_live(root):
    """The live programs and configuration without the live reward records. Tests add their own
    records, so the ids and caps they check do not depend on what has been recorded."""
    data, config = validate(root)
    for folder, records in data.items():
        if folder != "programs":
            records.clear()
    return data, config
