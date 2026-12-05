import runpy
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(("override", "expected"), [(None, "L4"), ("A10G", "A10G"), ("L40S", "L40S")])
def test_modal_gpu_setting_reaches_healthz(monkeypatch, override, expected):
    modal = Mock()
    modal.App.return_value.cls.return_value = lambda cls: cls
    modal.concurrent.return_value = lambda cls: cls
    modal.enter.return_value = lambda method: method
    modal.asgi_app.return_value = lambda method: method
    monkeypatch.setitem(sys.modules, "modal", modal)
    if override is None:
        monkeypatch.delenv("ASSISTANT_GPU", raising=False)
    else:
        monkeypatch.setenv("ASSISTANT_GPU", override)
    module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "modal_app.py"))
    assert modal.App.return_value.cls.call_args.kwargs["gpu"] == expected
    container_gpu = modal.Secret.from_dict.call_args.args[0].get("ASSISTANT_GPU")
    assert container_gpu == override

    monkeypatch.delenv("ASSISTANT_GPU", raising=False)
    if container_gpu:
        monkeypatch.setenv("ASSISTANT_GPU", container_gpu)
    worker = module["Assistant"]()
    worker.model_id = "test-model"
    worker.adapter = None
    assert TestClient(worker.web()).get("/healthz").json()["gpu"] == expected
