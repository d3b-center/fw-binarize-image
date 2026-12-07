import builtins
import json
import os
from types import SimpleNamespace as NS

import flywheel
import nibabel as nib
import numpy as np

CONFIG_PATH = "/flywheel/v0/config.json"


class FakeAcquisition:
    """Records uploads; upload_file is as strict as the SDK's (no `name` kwarg)."""

    id = "out-acq-id"

    def __init__(self):
        self.uploads = []

    def reload(self):
        return self

    def upload_file(self, file):
        img = nib.load(file)  # the file must exist and be valid at upload time
        self.uploads.append((os.path.basename(file), np.asanyarray(img.dataobj)))


def test_uploads_binarized_image_under_output_filename(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "output").mkdir()

    in_path = tmp_path / "in.nii.gz"
    nib.save(nib.Nifti1Image(np.array([[[-1.0, 0.0, 2.0]]], dtype=np.float32), np.eye(4)), in_path)
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "inputs": {"input-file": {"location": {"path": str(in_path)}}},
                "config": {"output-filename": "mask.nii.gz"},
            }
        )
    )

    acq = FakeAcquisition()
    containers = {
        "acq-id": NS(
            container_type="acquisition",
            parents={"group": "grp", "project": "p-id", "subject": "s-id", "session": "ses-id"},
        ),
        "p-id": NS(label="proj"),
        "s-id": NS(label="sub"),
        "ses-id": NS(label="ses"),
        "analysis-id": NS(label="T1w"),
    }
    client = NS(get=containers.__getitem__, lookup=lambda path: acq)

    # the modules build flywheel.GearContext() at import time
    monkeypatch.setattr(
        flywheel,
        "GearContext",
        lambda: NS(client=client, destination={"id": "analysis-id"}),
        raising=False,
    )
    from fw_binarize_image.main import run

    real_open = builtins.open
    monkeypatch.setattr(
        builtins,
        "open",
        lambda path, *a, **k: real_open(config_path if path == CONFIG_PATH else path, *a, **k),
    )

    run(None, NS(client=client, destination={"id": "acq-id"}))

    [(name, data)] = acq.uploads
    assert name == "mask.nii.gz"
    np.testing.assert_array_equal(data, [[[0, 0, 1]]])
